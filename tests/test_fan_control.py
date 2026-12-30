"""Fan levels for machines with the kernel's gpd-fan driver.

A fake hwmon tree stands in for sysfs, so no test touches real hardware.
"""
from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import tests.conftest  # noqa: F401

from powerdeck import fan_control
from powerdeck.hardware import gpd_fan
from powerdeck.plugin import Plugin
from powerdeck.state import PowerProfile


class FakeHwmon:
    def __init__(self, test, *, fan=True, cpu=50, gpu=45):
        self.root = Path(tempfile.mkdtemp(prefix="hwmon-"))
        if fan:
            self._add("gpdfan", pwm1_enable="2", pwm1="0", fan1_input="1700")
        if cpu is not None:
            self._add("k10temp", temp1_input=str(cpu * 1000))
        if gpu is not None:
            self._add("amdgpu", temp1_input=str(gpu * 1000))
        patcher = mock.patch.object(gpd_fan, "HWMON_ROOT", str(self.root))
        patcher.start()
        test.addCleanup(patcher.stop)

    def _add(self, name, **files):
        d = self.root / f"hwmon{len(list(self.root.iterdir()))}"
        d.mkdir()
        (d / "name").write_text(name + "\n")
        for key, value in files.items():
            (d / key).write_text(value + "\n")

    def _find(self, name):
        for d in self.root.iterdir():
            if (d / "name").read_text().strip() == name:
                return d

    def read(self, attr):
        return (self._find("gpdfan") / attr).read_text().strip()

    def write(self, attr, value):
        (self._find("gpdfan") / attr).write_text(f"{value}\n")

    def temp(self, cpu, gpu=45):
        (self._find("k10temp") / "temp1_input").write_text(f"{cpu * 1000}\n")
        (self._find("amdgpu") / "temp1_input").write_text(f"{gpu * 1000}\n")

    def percent(self):
        return round(int(self.read("pwm1")) * 100 / 255)


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


def controller(test, clock=None):
    c = fan_control.FanController(clock=clock or Clock(), watchdog=False)
    test.addCleanup(c.stop)
    return c


class CurveTests(unittest.TestCase):
    def test_the_curve_files(self):
        curves = fan_control.load_curves()
        expected = {
            "default": [25, 40, 60, 80, 100],
            "quiet": [20, 30, 40, 80, 100],
            "balanced": [30, 50, 70, 90, 100],
            "cooling": [40, 60, 80, 100, 100],
            "max": [50, 70, 90, 100, 100],
        }
        self.assertEqual(set(curves), set(expected))
        for name, percents in expected.items():
            self.assertEqual(curves[name].points,
                             tuple(zip((45, 60, 70, 80, 90), percents)), name)
            self.assertEqual(curves[name].fall_delay_s, 10, name)

    def test_interpolates_between_points_and_holds_the_ends(self):
        points = ((45, 30), (60, 50))
        self.assertEqual(
            [fan_control.interpolate(points, t) for t in (20, 45, 51, 60, 80)],
            [30, 30, 38, 50, 50])


class DriverTests(unittest.TestCase):
    def test_uses_the_hotter_of_cpu_and_gpu(self):
        FakeHwmon(self, cpu=55, gpu=71)
        self.assertEqual(gpd_fan.read_temp(), 71)

    def test_auto_is_2_and_never_0_which_means_full_speed(self):
        hw = FakeHwmon(self)
        gpd_fan.set_percent(40)
        self.assertEqual((hw.read("pwm1_enable"), hw.percent()), ("1", 40))
        gpd_fan.set_auto()
        self.assertEqual(hw.read("pwm1_enable"), "2")


class LevelTests(unittest.TestCase):
    def test_device_level_writes_nothing(self):
        hw = FakeHwmon(self)
        hw.write("pwm1_enable", "1")  # another program owns the fan
        c = controller(self)
        self.assertTrue(c.set_level("auto"))
        c.tick()
        self.assertEqual(hw.read("pwm1_enable"), "1")

    def test_a_level_applies_at_once(self):
        hw = FakeHwmon(self, cpu=70)
        c = controller(self)
        self.assertTrue(c.set_level("balanced"))
        self.assertEqual((hw.read("pwm1_enable"), hw.percent()), ("1", 70))

    def test_rises_at_once_and_falls_only_after_ten_seconds(self):
        hw, clock = FakeHwmon(self, cpu=70), Clock()
        c = controller(self, clock)
        c.set_level("balanced")

        def at(seconds, temp):
            clock.now = 1000.0 + seconds
            hw.temp(temp)
            c.tick()
            return hw.percent()

        self.assertEqual(at(2, 80), 90, "up immediately")
        self.assertEqual(at(4, 60), 90)
        self.assertEqual(at(12, 60), 90, "10 s after the last hot reading")
        self.assertEqual(at(14, 60), 50)

    def test_heating_up_again_restarts_the_wait(self):
        hw, clock = FakeHwmon(self, cpu=80), Clock()
        c = controller(self, clock)
        c.set_level("balanced")
        for seconds, temp in ((2, 60), (8, 80), (10, 60), (18, 60)):
            clock.now = 1000.0 + seconds
            hw.temp(temp)
            c.tick()
        self.assertEqual(hw.percent(), 90)

    def test_changing_level_does_not_wait(self):
        hw = FakeHwmon(self, cpu=70)
        c = controller(self)
        c.set_level("max")
        c.set_level("quiet")
        self.assertEqual(hw.percent(), 40)

    def test_88_degrees_forces_full_speed_whatever_the_file_says(self):
        hw = FakeHwmon(self, cpu=88)
        weak = fan_control.Curve(((45, 20), (100, 30)), 10)
        with mock.patch.object(fan_control, "load_curves", return_value={"quiet": weak}):
            c = controller(self)
            c.set_level("quiet")
        self.assertEqual(hw.percent(), 100)

    def test_lost_temperature_hands_the_fan_back(self):
        hw = FakeHwmon(self, cpu=70)
        c = controller(self)
        c.set_level("balanced")
        with mock.patch.object(gpd_fan, "read_temp", return_value=None):
            c.tick()
        self.assertEqual(hw.read("pwm1_enable"), "2")
        self.assertIsNotNone(c.status()["error"])
        c.tick()
        self.assertEqual(hw.read("pwm1_enable"), "1", "resumes when readings return")

    def test_takes_the_fan_again_if_something_put_it_back_on_auto(self):
        hw = FakeHwmon(self, cpu=70)
        c = controller(self)
        c.set_level("balanced")
        hw.write("pwm1_enable", "2")
        c.tick()
        self.assertEqual((hw.read("pwm1_enable"), hw.percent()), ("1", 70))

    def test_stop_hands_the_fan_back(self):
        hw = FakeHwmon(self, cpu=70)
        c = controller(self)
        c.set_level("balanced")
        c.stop()
        self.assertEqual(hw.read("pwm1_enable"), "2")

    def test_a_passing_error_does_not_drop_the_chosen_level(self):
        hw = FakeHwmon(self, cpu=70)
        c = controller(self)
        with mock.patch.object(gpd_fan, "read_temp", return_value=None):
            self.assertTrue(c.set_level("default"))
        c.tick()
        self.assertEqual((hw.read("pwm1_enable"), hw.percent()), ("1", 60))

    def test_a_driver_that_loads_late_is_picked_up(self):
        hw = FakeHwmon(self, cpu=70)
        c = controller(self)
        with mock.patch.object(gpd_fan, "is_available", return_value=False):
            self.assertFalse(c.set_level("default"))
            c.tick()
        self.assertEqual(hw.read("pwm1_enable"), "2")
        c.tick()
        self.assertEqual(hw.percent(), 60)

    def test_levels_are_listed_in_slider_order(self):
        # Device, then the user's own curve, default, and quietest to loudest.
        FakeHwmon(self)
        self.assertEqual(controller(self).status()["levels"],
                         ["auto", "custom", "default", "quiet", "balanced", "cooling", "max"])

    def test_recover_releases_a_fan_left_on_manual(self):
        hw = FakeHwmon(self)
        hw.write("pwm1_enable", "1")
        controller(self).recover()
        self.assertEqual(hw.read("pwm1_enable"), "2")

    def test_unsupported_machine(self):
        FakeHwmon(self, fan=False)
        c = controller(self)
        self.assertFalse(c.set_level("balanced"))
        self.assertTrue(c.set_level("auto"))
        self.assertFalse(c.status()["available"])


@unittest.skipIf(sys.platform == "win32", "needs /bin/sh")
class WatchdogTests(unittest.TestCase):
    """The helper that frees the fan if the plugin dies or hangs."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="fanwd-"))
        self.enable = self.dir / "pwm1_enable"
        self.enable.write_text("1\n")
        self.beat = self.dir / "beat"
        self.beat.write_text("1")
        self.owner = subprocess.Popen(["sleep", "30"])
        self.addCleanup(self._kill, self.owner)

    def _kill(self, proc):
        if proc.poll() is None:
            proc.kill()
        proc.wait()

    def _watch(self, limit=100):
        proc = fan_control.start_watchdog(
            self.owner.pid, str(self.enable), str(self.beat), pause=0.05, limit=limit)
        self.addCleanup(fan_control.stop_watchdog, proc)
        return proc

    def _becomes_auto(self, seconds=3):
        end = time.time() + seconds
        while time.time() < end:
            if self.enable.read_text().strip() == "2":
                return True
            time.sleep(0.05)
        return False

    def test_releases_when_the_owner_dies(self):
        proc = self._watch()
        time.sleep(0.2)
        self.assertEqual(self.enable.read_text().strip(), "1")
        self._kill(self.owner)
        self.assertTrue(self._becomes_auto())
        proc.wait(timeout=3)

    def test_releases_when_the_owner_stops_beating(self):
        self._watch(limit=4)
        self.assertTrue(self._becomes_auto())

    def test_stays_put_while_the_owner_beats(self):
        self._watch(limit=10)
        for n in range(20):
            self.beat.write_text(str(n))
            time.sleep(0.05)
        self.assertEqual(self.enable.read_text().strip(), "1")

    def test_releases_when_told_to_stop(self):
        proc = self._watch()
        time.sleep(0.2)
        fan_control.stop_watchdog(proc)
        self.assertEqual(self.enable.read_text().strip(), "2")


def _run(coro):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


FLOOR_CURVE = [[45, 20], [60, 20], [70, 30], [80, 50], [90, 80]]


class CustomCurveTests(unittest.TestCase):
    def test_starts_as_a_copy_of_default(self):
        FakeHwmon(self)
        curves = controller(self).status()["curves"]
        self.assertEqual(curves["custom"], curves["default"])

    def test_an_edit_takes_effect_at_once_even_downwards(self):
        hw = FakeHwmon(self, cpu=70)
        c = controller(self)
        c.set_level("custom")
        self.assertEqual(hw.percent(), 60)
        c.set_custom(FLOOR_CURVE)
        self.assertEqual(hw.percent(), 30, "no 10 s hold after an edit")

    def test_takes_from_two_to_ten_points(self):
        FakeHwmon(self)
        c = controller(self)
        self.assertEqual(c.set_custom([[40, 20], [90, 80]]), [[40, 20], [90, 80]])
        ten = [[40 + 5 * i, 80] for i in range(9)] + [[90, 80]]
        self.assertEqual(c.set_custom(ten), ten)
        self.assertEqual(c.status()["curves"]["custom"], ten)

    def test_raises_percent_to_the_floor_and_the_point_before(self):
        FakeHwmon(self)
        c = controller(self)
        self.assertEqual(c.set_custom([[50, 0], [75, 0], [90, 0]]),
                         [[50, 20], [75, 40], [90, 80]])
        self.assertEqual(c.set_custom([[50, 90], [75, 30], [90, 250]]),
                         [[50, 90], [75, 90], [90, 100]])
        self.assertEqual(c.status()["custom_floor"],
                         [[40, 20], [60, 20], [70, 30], [80, 50], [90, 80]])

    def test_rejects_a_broken_curve(self):
        FakeHwmon(self)
        c = controller(self)
        before = c.status()["curves"]["custom"]
        bad_curves = (
            None, [], "55555", [[90, 80]],
            [[40 + i, 80] for i in range(10)] + [[90, 80]],  # eleven points
            [[50, 30], [50, 40], [90, 80]],  # same temperature twice
            [[60, 30], [50, 40], [90, 80]],  # temperature falls
            [[39, 30], [90, 80]],            # below the range
            [[50, 30], [89, 80]],            # does not end at 90
            [[50, None], [90, 80]], [["a", 30], [90, 80]], [[50], [90, 80]],
            [[50, float("nan")], [90, 80]], [None] * 5,
        )
        for bad in bad_curves:
            self.assertIsNone(c.set_custom(bad), bad)
        self.assertEqual(c.status()["curves"]["custom"], before)

    def test_reads_a_curve_saved_as_five_percents(self):
        FakeHwmon(self)
        c = controller(self)
        self.assertEqual(c.set_custom([25, 45, 65, 85, 100]),
                         [[45, 25], [60, 45], [70, 65], [80, 85], [90, 100]])

    def test_editing_it_leaves_other_levels_alone(self):
        hw = FakeHwmon(self, cpu=70)
        c = controller(self)
        c.set_level("default")
        c.set_custom([[40, 100], [90, 100]])
        self.assertEqual(hw.percent(), 60)


class PluginTests(unittest.TestCase):
    def _plugin(self):
        p = Plugin()
        p.fan = controller(self)
        self.addCleanup(p.persistent.set, "fan_level", None)
        p.current_profile_id = "00000000_ac"
        p.current_profile = PowerProfile()
        return p

    def test_the_custom_curve_survives_a_restart(self):
        hw = FakeHwmon(self, cpu=70)
        first = self._plugin()
        self.addCleanup(first.persistent.set, "fan_custom_curve", None)
        points = [[50, 40], [70, 70], [90, 100]]
        self.assertEqual(_run(first.set_fan_curve(points)), points)
        self.assertIsNone(_run(first.set_fan_curve([[90, 80]])))
        second = self._plugin()
        second.initialize()
        _run(second.set_fan_level("custom"))
        self.assertEqual(hw.percent(), 70)

    def test_a_fresh_install_starts_on_the_default_curve(self):
        hw = FakeHwmon(self, cpu=60)
        p = self._plugin()
        p.initialize()
        self.assertEqual((hw.read("pwm1_enable"), hw.percent()), ("1", 40))

    def test_the_level_is_not_part_of_a_profile(self):
        p = self._plugin()
        self.assertNotIn("fanLevel", PowerProfile().to_dict())
        # A file written by an earlier test build still loads.
        path = Path(p.profile_store._path("old_ac"))
        path.write_text('{"tdp": 20, "fanLevel": "max"}')
        self.assertEqual(p.profile_store.load("old_ac").tdp, 20)

    def test_the_level_stays_across_games_and_power_sources(self):
        hw = FakeHwmon(self, cpu=60)
        p = self._plugin()
        self.assertTrue(_run(p.set_fan_level("cooling")))
        for profile_id in ("00000000_battery", "1234_battery", "1234_ac", "00000000_ac"):
            p.switch_active_profile(profile_id)
            self.assertEqual((p.fan.level, hw.percent()), ("cooling", 60), profile_id)

    def test_a_level_chosen_in_a_game_holds_after_it_closes(self):
        hw = FakeHwmon(self, cpu=60)
        p = self._plugin()
        p.switch_active_profile("1234_ac")
        self.assertTrue(_run(p.set_fan_level("auto")))
        p.switch_active_profile("00000000_ac")
        self.assertEqual(hw.read("pwm1_enable"), "2")

    def test_the_level_survives_a_restart(self):
        hw = FakeHwmon(self, cpu=60)
        first = self._plugin()
        self.assertTrue(_run(first.set_fan_level("cooling")))
        _run(first._unload())
        self.assertEqual(hw.read("pwm1_enable"), "2")
        second = self._plugin()
        second.initialize()
        self.assertEqual(hw.percent(), 60)

    def test_a_stored_level_that_does_not_exist_falls_back_to_default(self):
        hw = FakeHwmon(self, cpu=60)
        p = self._plugin()
        p.persistent.set("fan_level", "turbo")
        p.initialize()
        self.assertEqual((p.fan.level, hw.percent()), ("default", 40))

    def test_unload_releases_the_fan(self):
        hw = FakeHwmon(self, cpu=60)
        p = self._plugin()
        _run(p.set_fan_level("max"))
        _run(p._unload())
        self.assertEqual(hw.read("pwm1_enable"), "2")

    def test_rejected_on_a_machine_without_the_driver(self):
        FakeHwmon(self, fan=False)
        p = self._plugin()
        self.assertFalse(_run(p.set_fan_level("quiet")))
        self.assertIsNone(p.persistent.get("fan_level"))

    def test_state_reports_the_fan(self):
        FakeHwmon(self, cpu=60)
        p = self._plugin()
        status = _run(p.get_fan_status())
        self.assertEqual((status["available"], status["temp"], status["rpm"]), (True, 60, 1700))
        self.assertEqual(_run(p.get_state())["capabilities"]["fan_control"]["level"], "auto")


if __name__ == "__main__":
    unittest.main()
