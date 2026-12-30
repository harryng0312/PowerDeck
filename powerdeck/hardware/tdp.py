"""TDP control.

Two paths:
  - Native via ryzenadj: writes STAPM/fast/slow directly to AMD SMU
    through /dev/mem. Used when Secure Boot is off and /dev/mem is
    readable, OR when platform_profile is unavailable.
  - Sysfs-backed: emulates TDP via governor/EPP swaps when no native
    path exists. Returns False so the UI falls back to a soft control
    banner.

On Strix Halo (and other Zen 5 parts without skin-temp sensors),
ryzenadj's --apu-skin-temp flag exits 255; we omit it.
"""

from __future__ import annotations

import glob
import os
import re
import shutil
import subprocess
from typing import Dict, List, NamedTuple, Optional, Tuple

from .._env import clean_env
from ._sysfs import file_exists, read_sysfs, write_sysfs


RYZENADJ_LOCATIONS = [
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "RyzenAdj", "build", "ryzenadj"),
    "/usr/bin/ryzenadj",
    "/usr/local/bin/ryzenadj",
    os.path.expanduser("~/homebrew/plugins/PowerDeck/RyzenAdj/build/ryzenadj"),
]


def _find_ryzenadj() -> Optional[str]:
    cached = getattr(_find_ryzenadj, "_cached", None)
    if cached:
        return cached
    for path in RYZENADJ_LOCATIONS:
        if os.path.exists(path) and os.access(path, os.X_OK):
            _find_ryzenadj._cached = path
            return path
    found = shutil.which("ryzenadj")
    _find_ryzenadj._cached = found
    return found


def is_strix_halo() -> bool:
    """Heuristic: AMD Strix Halo (Ryzen AI MAX) lacks a skin-temp sensor.

    Passing ``--apu-skin-temp`` to ryzenadj on these parts exits 255 with
    "set_apu_skin_temp_limit is not supported on this family" and aborts
    the whole run, so every other limit in the same invocation is lost.

    /proc/cpuinfo reports the marketing name ("AMD RYZEN AI MAX+ 395"),
    never the codename, so matching on "Strix Halo" alone silently fails
    and re-introduces the 255. Match the product family too.
    """
    try:
        with open("/proc/cpuinfo", "r") as f:
            cpuinfo = f.read().upper()
        if "STRIX HALO" in cpuinfo:
            return True
        if "AI MAX" in cpuinfo or "GORGON HALO" in cpuinfo:
            return True
    except OSError:
        pass
    return False


class PowerCap(NamedTuple):
    stapm: int  # sustained limit (SPL, PL1)
    ppt: int    # fast limit (FPPT), and the package limit
    slow: Optional[int] = None  # slow limit (SPPT, PL2) when lower than ppt

    @property
    def slow_limit(self) -> int:
        return self.slow or self.ppt


# Highest wattage a machine is run at, by DMI (vendor, name). No limit PowerDeck
# writes may exceed it, whatever the chip itself allows. The Win 5 row is from
# its BIOS; the others are what community tools use (hhd's adjustor), not a
# maker's specification.
DEVICE_POWER_CAPS = {
    ("GPD", "G1618-05"): PowerCap(stapm=80, ppt=85),  # GPD Win 5
    ("LENOVO", "83E1"): PowerCap(stapm=30, ppt=41, slow=32),  # Legion Go
    ("LENOVO", "83N0"): PowerCap(stapm=35, ppt=45, slow=37),  # Legion Go 2
    ("LENOVO", "83N1"): PowerCap(stapm=35, ppt=45, slow=37),
}

# Machines whose product name is not a stable model code, by DMI board name.
ASUS_VENDOR = "ASUSTeK COMPUTER INC."
MSI_VENDOR = "Micro-Star"
BOARD_POWER_CAPS = {
    (ASUS_VENDOR, "RC72LA"): PowerCap(stapm=30, ppt=35),  # ROG Ally X
    (MSI_VENDOR, "MS-1T8K"): PowerCap(stapm=35, ppt=48, slow=40),  # Claw A8 (the AMD Claw)
}

# OneXPlayer has many models; these families with an AMD chip share a limit.
# The APEX and X2Mini run far higher and are left out.
ONEXPLAYER_VENDOR = "ONE-NETBOOK"
ONEXPLAYER_FAMILIES = ("ONEXPLAYER F1", "ONEXPLAYER 2", "ONEXPLAYER X1", "ONEXPLAYER G1 A")
ONEXPLAYER_CAP = PowerCap(stapm=30, ppt=41, slow=32)


def cpu_is_amd() -> bool:
    return "AuthenticAMD" in read_sysfs("/proc/cpuinfo")


def device_power_cap() -> Optional[PowerCap]:
    """The ceilings for this machine, or None when none are listed."""
    vendor = read_sysfs("/sys/class/dmi/id/sys_vendor")
    product = read_sysfs("/sys/class/dmi/id/product_name")
    cap = DEVICE_POWER_CAPS.get((vendor, product))
    if cap:
        return cap
    if vendor.startswith(MSI_VENDOR):
        vendor = MSI_VENDOR
    cap = BOARD_POWER_CAPS.get((vendor, read_sysfs("/sys/class/dmi/id/board_name")))
    if cap:
        return cap
    if (vendor.startswith(ONEXPLAYER_VENDOR) and product.startswith(ONEXPLAYER_FAMILIES)
            and cpu_is_amd()):
        return ONEXPLAYER_CAP
    return None


# What these handheld chips start at when the BIOS limit cannot be read: the
# Z1/Z2 Extreme, Ryzen AI HX 370/375 and the 7840U/8840U.
FALLBACK_TDP_W = 25
FALLBACK_TDP_CHIPS = re.compile(r"Z[12] Extreme|HX (PRO )?37[05]\b|\b[78]840U\b")


def fallback_tdp(cpu_name: str) -> Optional[int]:
    """Watts to start at for `cpu_name`, or None to leave the BIOS alone."""
    if not FALLBACK_TDP_CHIPS.search(cpu_name or ""):
        return None
    # The Win 5 keeps its BIOS in charge.
    if (read_sysfs("/sys/class/dmi/id/sys_vendor"),
            read_sysfs("/sys/class/dmi/id/product_name")) == ("GPD", "G1618-05"):
        return None
    cap = device_power_cap()
    return min(FALLBACK_TDP_W, cap.stapm) if cap else FALLBACK_TDP_W


# Highest the fast/slow PPT windows may sit above STAPM.
PPT_HEADROOM_PERCENT = 30


def ppt_ceiling(watts: int, chip_max: Optional[int] = None) -> int:
    """Highest fast or slow PPT allowed at a sustained ``watts``.

    Rounds down, and never exceeds the part's measured ceiling.
    """
    ceiling = int(watts) * (100 + PPT_HEADROOM_PERCENT) // 100
    return min(ceiling, chip_max) if chip_max else ceiling


def tiered_limits(
    watts: int,
    *,
    fast_max: Optional[int] = None,
    slow_max: Optional[int] = None,
    burst_delta: Optional[int] = None,
) -> Tuple[int, int, int]:
    """Split a sustained wattage into (stapm, fast, slow) in watts.

    STAPM is what the chip is allowed to hold indefinitely. Fast and slow
    are the short and medium PPT windows, which are allowed to burst
    above STAPM so a brief load does not get pre-emptively throttled to
    the sustained figure.

      fast = min(stapm + burst_delta, ppt_ceiling(stapm, fast_max))
      slow = min(stapm * 1.1,           slow_max), halves rounded up

    Without measured ceilings for the part, all three collapse to the
    sustained value - guessing headroom would mean writing watts the
    silicon may reject.

    ``slow`` may come out below ``stapm`` when the part's measured slow
    ceiling is lower than the requested sustained figure - the 395 tops
    out at 120W cTDP but measures a 100W slow ceiling, so a 120W request
    is 120W burst and 100W sustained. Do not floor it to ``stapm``; that
    would silently promise sustained watts the part cannot hold.
    """
    stapm = max(1, int(watts))
    if not burst_delta and not fast_max and not slow_max:
        return stapm, stapm, stapm

    delta = burst_delta if burst_delta and burst_delta > 0 else 25
    fast = max(min(stapm + delta, ppt_ceiling(stapm, fast_max)), stapm)

    # 1.1 x STAPM rounded half up, in integers: int() would drop the fraction
    # and round() sends halves to the even number.
    slow = (stapm * 11 + 5) // 10
    if slow_max:
        slow = min(slow, slow_max)

    return stapm, fast, slow


def custom_limits(
    watts: int,
    *,
    fast_offset: Optional[int],
    slow_offset: Optional[int],
    fast_max: Optional[int] = None,
    slow_max: Optional[int] = None,
    burst_delta: Optional[int] = None,
) -> Tuple[int, int, int]:
    """Return (stapm, fast, slow) for user-chosen offsets above ``watts``.

    Each limit is capped by ppt_ceiling() and ``fast`` is never
    below ``slow``. A ``None`` offset keeps the tiered_limits() value.
    """
    stapm, fast, slow = tiered_limits(
        watts, fast_max=fast_max, slow_max=slow_max, burst_delta=burst_delta
    )
    if slow_offset is not None:
        slow = min(stapm + max(0, int(slow_offset)), ppt_ceiling(stapm, slow_max))
    if fast_offset is not None:
        fast = min(stapm + max(0, int(fast_offset)), ppt_ceiling(stapm, fast_max))
    return stapm, max(fast, slow), slow


# Used only when the BIOS's own thermal limit could not be read.
FALLBACK_TCTL_TEMP = 88


def set_tdp_native(
    watts: int,
    *,
    omit_skin_temp: Optional[bool] = None,
    fast_limit: Optional[int] = None,
    sustained_limit: Optional[int] = None,
    stapm_limit: Optional[int] = None,
    apu_slow_limit: Optional[int] = None,
    tctl_temp: Optional[int] = None,
) -> bool:
    """Write STAPM/fast/slow via ryzenadj. Returns True on success.

    `watts` is the value passed to STAPM, fast, and slow (in mW).
    `omit_skin_temp` defaults to True on Strix Halo (no skin sensor).
    """
    path = _find_ryzenadj()
    if not path:
        return False
    if omit_skin_temp is None:
        omit_skin_temp = is_strix_halo()

    mw = int(watts * 1000)
    if fast_limit is None:
        fast_limit = mw
    if sustained_limit is None:
        sustained_limit = mw
    if stapm_limit is None:
        stapm_limit = mw

    # Every ryzenadj write passes through here, so this is where the maker's
    # ceiling holds for saved profiles, BIOS values and bursts alike.
    cap = device_power_cap()
    if cap:
        ppt_mw = cap.ppt * 1000
        stapm_limit = min(stapm_limit, cap.stapm * 1000)
        fast_limit = min(fast_limit, ppt_mw)
        sustained_limit = min(sustained_limit, cap.slow_limit * 1000)
        if apu_slow_limit is not None:
            apu_slow_limit = min(apu_slow_limit, cap.slow_limit * 1000)

    cmd = [
        path,
        f"--stapm-limit={stapm_limit}",
        f"--fast-limit={fast_limit}",
        f"--slow-limit={sustained_limit}",
    ]
    # Written every time so that another tool's value does not outlive this
    # write. The caller passes the BIOS's own limit, which wins over the
    # fallback: a fixed number would undo what the user chose in the BIOS.
    thermal = os.environ.get("POWERDECK_TCTL_TEMP") or tctl_temp or FALLBACK_TCTL_TEMP
    cmd.append(f"--tctl-temp={int(thermal)}")
    # PPT LIMIT APU is the package-wide window. Leave it alone unless the
    # caller asks, because it also gates the iGPU on an APU.
    if apu_slow_limit is not None:
        cmd.append(f"--apu-slow-limit={apu_slow_limit}")
    if not omit_skin_temp:
        # ryzenadj's flag is --apu-skin-temp and takes degrees C (not mW).
        # Older PowerDeck revisions passed a milliwatt-scaled value to a
        # --apu-skin-temp-limit flag that the binary doesn't accept; the
        # result was a non-zero return code and the rest of the limits
        # silently failed to apply.
        cmd.append(f"--apu-skin-temp={int(os.environ.get('POWERDECK_SKIN_TEMP', 95))}")

    def _run(args: List[str]) -> subprocess.CompletedProcess:
        return subprocess.run(
            args,
            capture_output=True,
            timeout=5,
            env=clean_env(),
            text=True,
            check=False,
        )

    try:
        result = _run(cmd)
        if result.returncode == 0:
            return True
        # A family that rejects --apu-skin-temp aborts the entire run, so
        # the STAPM/PPT writes in the same invocation are lost. Detection
        # is name-based and new silicon ships faster than this file is
        # updated, so retry once without the flag before giving up.
        output = f"{result.stdout or ''}{result.stderr or ''}"
        # ryzenadj spells the failure "set_apu_skin_temp_limit" (underscores)
        # while the flag is --apu-skin-temp (hyphens). Match either.
        if "skin_temp" in output or "skin-temp" in output:
            retry = [arg for arg in cmd if not arg.startswith("--apu-skin-temp")]
            return _run(retry).returncode == 0
        return False
    except (subprocess.SubprocessError, FileNotFoundError):
        return False


def set_tdp_sysfs(watts: int) -> bool:
    """Emulate TDP via powercap/RAPL on Intel. Returns True on success."""
    path = "/sys/class/powercap/intel-rapl:0/constraint_0_power_limit_uw"
    if not file_exists(path):
        return False
    cap = device_power_cap()
    uw = int((min(watts, cap.stapm) if cap else watts) * 1_000_000)
    return write_sysfs(path, str(uw))


def set_tdp(
    watts: int,
    *,
    prefer_native: bool = True,
    fast_max: Optional[int] = None,
    slow_max: Optional[int] = None,
    burst_delta: Optional[int] = None,
    fast_offset: Optional[int] = None,
    slow_offset: Optional[int] = None,
    tctl_temp: Optional[int] = None,
) -> Tuple[bool, str]:
    """Single TDP set. Returns (ok, method).

    method is one of: "ryzenadj", "sysfs", "soft_fallback".

    ``watts`` is the sustained limit; fast/slow burst above it using the
    part's measured ceilings when the spec table has them.
    """
    if prefer_native:
        stapm, fast, slow = custom_limits(
            watts, fast_offset=fast_offset, slow_offset=slow_offset,
            fast_max=fast_max, slow_max=slow_max, burst_delta=burst_delta,
        )
        ok = set_tdp_native(
            watts,
            stapm_limit=stapm * 1000,
            fast_limit=fast * 1000,
            sustained_limit=slow * 1000,
            # PPT LIMIT APU gates the whole package including the iGPU, so
            # it has to be high enough that the burst ceiling is reachable.
            apu_slow_limit=fast * 1000,
            tctl_temp=tctl_temp,
        )
        if ok:
            return True, "ryzenadj"
    if set_tdp_sysfs(watts):
        return True, "sysfs"
    return False, "soft_fallback"


def parse_smu_info(stdout: str) -> Dict[str, float]:
    """Parse ``ryzenadj -i`` output into ``{name: watts}``.

    Two output shapes are in the wild. Current ryzenadj prints a
    pipe-delimited table (``| STAPM LIMIT | 132.000 | stapm-limit |``) in
    watts; older builds printed bare ``name: value`` lines in milliwatts.
    Splitting on whitespace and taking the token after the name yields "|"
    for the table format, so the pipes have to come out first.

    Values are normalised to watts. A parsed number >= 1000 is treated as
    milliwatts: no part is rated at 1000 W, and no real limit is below 1 W,
    so the two scales cannot collide.
    """
    info: Dict[str, float] = {}
    for line in (stdout or "").splitlines():
        if "|" in line:
            match = re.match(r"^\|\s*([A-Za-z][A-Za-z0-9 ]+?)\s*\|\s*([0-9]+(?:\.[0-9]+)?)\s*\|", line)
        else:
            match = re.match(r"^\s*([A-Za-z][A-Za-z0-9_ ]+?)\s*[:=]\s*([0-9]+(?:\.[0-9]+)?)", line)
        if not match:
            continue
        try:
            value = float(match.group(2))
        except ValueError:
            continue
        if value >= 1000:
            value /= 1000.0
        info[match.group(1).strip().upper()] = value
    return info


def get_smu_info() -> Optional[Dict[str, float]]:
    """Read the live SMU power table. None when ryzenadj cannot run.

    Uncached on purpose: callers use this to watch for the firmware moving
    limits underneath PowerDeck.
    """
    path = _find_ryzenadj()
    if not path:
        return None
    try:
        result = subprocess.run([path, "-i"], capture_output=True, timeout=5,
                                text=True, env=clean_env())
    except (subprocess.SubprocessError, FileNotFoundError):
        return None
    if result.returncode != 0:
        return None
    info = parse_smu_info(result.stdout)
    return info or None


def get_tdp_native() -> Optional[int]:
    """Return the live STAPM limit in watts, or None if unreadable."""
    info = get_smu_info()
    if not info:
        return None
    stapm = info.get("STAPM LIMIT")
    if stapm is None or stapm <= 0:
        return None
    return int(round(stapm))
