"""Fan levels for machines with the gpd-fan driver.

"auto" leaves the fan to the device, which is also what happens when the
plugin stops. Every other level is a curve file in data/fan_curves, and
profiles start on "default": speed rises as soon as the temperature does and falls only
after the lower reading has lasted `fall_delay_s`.

While a curve runs, the fan stays wherever it was last set if this process
stops writing. A small shell helper hands it back to the device when the
plugin dies or stops beating.
"""

from __future__ import annotations

import glob
import json
import math
import os
import signal
import subprocess
import threading
import time
from typing import Any, Callable, Deque, Dict, List, NamedTuple, Optional, Tuple
from collections import deque

import decky_plugin

from ._env import clean_env
from .hardware import gpd_fan

CURVE_DIR = os.path.join(os.path.dirname(__file__), "data", "fan_curves")
AUTO = "auto"
CUSTOM = "custom"
# The order of the slider: the device, the user's own curve, then ours.
LEVELS = (AUTO, CUSTOM, "default", "quiet", "balanced", "cooling", "max")
# The curve the user draws: 2 to 10 points, the last one fixed at TEMP_MAX.
TEMP_MIN, TEMP_MAX = 40, 90
MIN_POINTS, MAX_POINTS = 2, 10
# Lowest percent allowed by temperature. It must stay convex: then a straight
# segment between two points above it is above it too.
CUSTOM_FLOOR = ((40, 20), (60, 20), (70, 30), (80, 50), (90, 80))
# A curve saved by an earlier version is one percent at each of these.
LEGACY_TEMPS = (45, 60, 70, 80, 90)
# Full speed from here up, whatever a curve file says.
SAFETY_TEMP_C = 88
TICK_S = 2

_WATCHDOG = r'''
owner=$1; enable=$2; beat=$3; pause=$4; limit=$5
release() { echo 2 > "$enable"; }
trap 'release; exit 0' TERM INT HUP
last=; still=0
while kill -0 "$owner" 2>/dev/null; do
  now=$(cat "$beat" 2>/dev/null)
  if [ "$now" = "$last" ]; then still=$((still + 1)); else still=0; last=$now; fi
  if [ "$still" -ge "$limit" ]; then release; still=0; fi
  sleep "$pause"
done
release
'''


class Curve(NamedTuple):
    points: Tuple[Tuple[int, int], ...]  # (degrees C, percent), rising
    fall_delay_s: int


def load_curves() -> Dict[str, Curve]:
    curves = {}
    for path in glob.glob(os.path.join(CURVE_DIR, "*.json")):
        name = os.path.splitext(os.path.basename(path))[0]
        try:
            with open(path) as f:
                raw = json.load(f)
            points = tuple(sorted((int(t), int(p)) for t, p in raw["points"]))
            if not points:
                raise ValueError("no points")
            curves[name] = Curve(points, int(raw.get("fall_delay_s", 10)))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            decky_plugin.logger.warning(f"Fan curve {path} ignored: {exc}")
    return curves


def interpolate(points: Tuple[Tuple[int, int], ...], temp: int) -> int:
    if temp <= points[0][0]:
        return points[0][1]
    for (low_t, low_p), (high_t, high_p) in zip(points, points[1:]):
        if temp <= high_t:
            return round(low_p + (high_p - low_p) * (temp - low_t) / (high_t - low_t))
    return points[-1][1]


def start_watchdog(owner: int, enable: str, beat: str, pause: float = TICK_S,
                   limit: int = 8) -> Optional[subprocess.Popen]:
    """Run the helper that releases the fan when `owner` dies or goes quiet."""
    try:
        return subprocess.Popen(
            ["/bin/sh", "-c", _WATCHDOG, "powerdeck-fan-watchdog",
             str(owner), enable, beat, str(pause), str(limit)],
            env=clean_env(), start_new_session=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as exc:
        decky_plugin.logger.warning(f"Fan watchdog did not start: {exc}")
        return None


def stop_watchdog(proc: subprocess.Popen) -> None:
    # The whole group, so the shell's sleep ends too and its trap runs now.
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except OSError:
        pass
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


def _number(value) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def clean_custom(points) -> Optional[List[List[int]]]:
    """A usable custom curve out of `points`, or None if it is not one.

    A wrong shape is refused. A percent that is too low is raised to the floor
    and to the point before it: a fan must not slow down as the chip gets
    hotter.
    """
    if not isinstance(points, (list, tuple)):
        return None
    if len(points) == len(LEGACY_TEMPS) and all(_number(v) for v in points):
        points = list(zip(LEGACY_TEMPS, points))
    if not MIN_POINTS <= len(points) <= MAX_POINTS:
        return None
    cleaned: List[List[int]] = []
    for pair in points:
        if (not isinstance(pair, (list, tuple)) or len(pair) != 2
                or not all(_number(v) for v in pair)):
            return None
        temp, percent = (int(math.floor(v + 0.5)) for v in pair)
        if not TEMP_MIN <= temp <= TEMP_MAX or (cleaned and temp <= cleaned[-1][0]):
            return None
        previous = cleaned[-1][1] if cleaned else 0
        floor = interpolate(CUSTOM_FLOOR, temp)
        cleaned.append([temp, max(previous, floor, min(100, percent))])
    if cleaned[-1][0] != TEMP_MAX:
        return None
    return cleaned


class FanController:
    def __init__(self, clock: Callable[[], float] = time.monotonic,
                 watchdog: bool = True, beat_path: Optional[str] = None) -> None:
        self._clock = clock
        self._use_watchdog = watchdog
        self._beat_path = beat_path or "/run/powerdeck-fan.beat"
        self._beats = 0
        self._watchdog: Optional[subprocess.Popen] = None
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._curves = load_curves()
        # Until the user draws one, custom is a copy of default.
        if "default" in self._curves:
            self._curves[CUSTOM] = self._curves["default"]
        self._recent: Deque[Tuple[float, int]] = deque()
        self._controlling = False
        self.level = AUTO
        self.percent: Optional[int] = None
        self.error: Optional[str] = None

    def set_level(self, level: str) -> bool:
        """Choose the level. False when this machine cannot run it.

        The choice is kept through a passing error or a driver that is not
        loaded yet; tick() keeps trying.
        """
        with self._lock:
            if level != AUTO and level not in self._curves:
                return False
            if level != self.level:
                self.level = level
                self._recent.clear()
            self.tick()
            return level == AUTO or gpd_fan.is_available()

    def set_custom(self, points) -> Optional[List[List[int]]]:
        """Replace the custom curve. Returns the curve as it will be used."""
        cleaned = clean_custom(points)
        with self._lock:
            if cleaned is None or CUSTOM not in self._curves:
                return None
            self._curves[CUSTOM] = self._curves[CUSTOM]._replace(
                points=tuple((t, p) for t, p in cleaned))
            if self.level == CUSTOM:
                # An edit shows at once; the fall delay is for temperature.
                self._recent.clear()
                self.tick()
            return cleaned

    def tick(self) -> None:
        """Bring the fan to what the level asks for right now."""
        with self._lock:
            if self.level == AUTO or not gpd_fan.is_available():
                if self._controlling:
                    self._release()
                self.error = None
                return
            temp = gpd_fan.read_temp()
            if temp is None:
                self._fail("Temperature unreadable; the device controls the fan")
                return
            curve = self._curves[self.level]
            target = 100 if temp >= SAFETY_TEMP_C else interpolate(curve.points, temp)
            now = self._clock()
            self._recent.append((now, target))
            while now - self._recent[0][0] > curve.fall_delay_s:
                self._recent.popleft()
            percent = max(value for _, value in self._recent)
            self._beat()
            if not self._controlling and self._use_watchdog:
                self._watchdog = start_watchdog(
                    os.getpid(), gpd_fan.enable_path() or "", self._beat_path)
            self._controlling = True
            if not gpd_fan.set_percent(percent):
                self._fail("Fan write failed; the device controls the fan")
                return
            self.percent = percent
            self.error = None

    def _beat(self) -> None:
        if not self._use_watchdog:
            return
        self._beats += 1
        try:
            with open(self._beat_path, "w") as f:
                f.write(str(self._beats))
        except OSError:
            pass

    def _fail(self, message: str) -> None:
        if self.error != message:
            decky_plugin.logger.warning(f"Fan control: {message}")
        if self._controlling:
            self._release()
        self.error = message

    def _release(self) -> None:
        if not gpd_fan.set_auto():
            decky_plugin.logger.warning("Fan control: could not hand the fan back")
        if self._watchdog:
            stop_watchdog(self._watchdog)
            self._watchdog = None
        self._controlling = False
        self._recent.clear()
        self.percent = None

    def recover(self) -> None:
        """Free a fan that an earlier run left on manual."""
        with self._lock:
            if gpd_fan.is_manual():
                decky_plugin.logger.info("Fan was left on manual; handing it back")
                gpd_fan.set_auto()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="FanControl")
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop.wait(TICK_S):
            try:
                self.tick()
            except Exception as exc:
                with self._lock:
                    self._fail(f"{exc}; the device controls the fan")

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
            self._thread = None
        with self._lock:
            if self._controlling:
                self._release()

    def status(self) -> Dict[str, Any]:
        available = gpd_fan.is_available()
        return {
            "available": available,
            "levels": [name for name in LEVELS if name == AUTO or name in self._curves],
            "curves": {name: list(map(list, c.points)) for name, c in self._curves.items()},
            "custom_floor": [list(point) for point in CUSTOM_FLOOR],
            "level": self.level,
            "percent": self.percent,
            "temp": gpd_fan.read_temp() if available else None,
            "rpm": gpd_fan.read_rpm() if available else None,
            "error": self.error,
        }
