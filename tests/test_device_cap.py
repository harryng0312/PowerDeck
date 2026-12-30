"""No power limit may exceed what the device's maker rates it for.

The Win 5's own BIOS takes STAPM up to 80W and PPT up to 85W, well under the
120W the chip allows.
"""
from __future__ import annotations

import subprocess
import unittest
from unittest import mock

import tests.conftest  # noqa: F401

from powerdeck import capabilities
from powerdeck.hardware import tdp as tdp_mod
from tests.test_ppt_and_tdp_range import _ryzenadj_command
from tests.test_power_source_tdp import _setup
from tests.test_ppt_and_tdp_range import _run, _smu, _writes


def _amd(yes):
    return mock.patch.object(tdp_mod, "cpu_is_amd", return_value=yes)


def _limits():
    cap = tdp_mod.device_power_cap()
    return cap and (cap.stapm, cap.ppt, cap.slow_limit)


def _dmi(vendor, product, board=""):
    values = {"/sys/class/dmi/id/sys_vendor": vendor,
              "/sys/class/dmi/id/product_name": product,
              "/sys/class/dmi/id/board_name": board}
    return mock.patch.object(tdp_mod, "read_sysfs",
                             side_effect=lambda path, default="": values.get(path, default))


def _on_win5():
    return mock.patch.object(tdp_mod, "device_power_cap",
                             return_value=tdp_mod.PowerCap(stapm=80, ppt=85))


def _ryzenadj_args(fn):
    """Run `fn` and return the wattage arguments ryzenadj was given."""
    args = dict(a.lstrip("-").split("=") for a in _ryzenadj_command(fn).split())
    return {k: int(v) // 1000 for k, v in args.items() if k.endswith("-limit")}


def _capped_setup(*args, **kwargs):
    p = _setup(*args, **kwargs)
    c = p.capabilities
    c.tdp_max, c.tdp_fast_max, c.tdp_slow_max = 80, 85, 85
    return p


class DeviceCapTests(unittest.TestCase):
    def test_the_gpd_win_5_keeps_its_limits(self):
        with _dmi("GPD", "G1618-05"):
            self.assertEqual(_limits(), (80, 85, 85))

    def test_unlisted_machines_are_not_capped(self):
        for vendor, product, board in (("GPD", "G1618-04", ""),
                                       ("ASUSTeK COMPUTER INC.", "G1618-05", ""),
                                       ("ASUSTeK COMPUTER INC.", "ROG Ally RC71L", "RC71L"),
                                       ("LENOVO", "83L3", ""),
                                       # Intel Claws are not supported
                                       ("Micro-Star International Co., Ltd.", "Claw 7 AI+ A2VM", "MS-1T42"),
                                       ("ONE-NETBOOK", "ONEXPLAYER APEX", ""),
                                       ("ONE-NETBOOK", "ONEXPLAYER X2Mini PRO", "")):
            with _dmi(vendor, product, board):
                self.assertIsNone(tdp_mod.device_power_cap(), (vendor, product))

    def test_friends_handhelds_have_their_own_limits(self):
        asus, msi = "ASUSTeK COMPUTER INC.", "Micro-Star International Co., Ltd."
        for vendor, product, board, limits in (
                (asus, "ROG Ally X RC72LA_RC72LA", "RC72LA", (30, 35, 35)),
                ("LENOVO", "83E1", "", (30, 41, 32)),
                ("LENOVO", "83N0", "", (35, 45, 37)),
                ("LENOVO", "83N1", "", (35, 45, 37)),
                (msi, "Claw A8 BZ2EM", "MS-1T8K", (35, 48, 40))):
            with _dmi(vendor, product, board):
                self.assertEqual(_limits(), limits, (vendor, product))

    def test_amd_onexplayers_are_capped_and_intel_ones_are_not(self):
        for product in ("ONEXPLAYER F1Pro", "ONEXPLAYER F1 EVA-02", "ONEXPLAYER 2 PRO ARP23",
                        "ONEXPLAYER X1 A", "ONEXPLAYER X1 mini", "ONEXPLAYER G1 A"):
            with _dmi("ONE-NETBOOK", product), _amd(True):
                self.assertEqual(_limits(), (30, 41, 32), product)
            with _dmi("ONE-NETBOOK", product), _amd(False):
                self.assertIsNone(tdp_mod.device_power_cap(), product)

    def test_the_slow_limit_may_be_below_the_fast_one(self):
        with mock.patch.object(tdp_mod, "device_power_cap",
                               return_value=tdp_mod.PowerCap(stapm=30, ppt=41, slow=32)):
            args = _ryzenadj_args(lambda: tdp_mod.set_tdp_native(
                54, stapm_limit=54_000, fast_limit=54_000,
                sustained_limit=54_000, apu_slow_limit=54_000))
            with mock.patch.object(capabilities, "_tdp_limits_from_processor_db",
                                   return_value=(4, 54, 30)), \
                 mock.patch.object(capabilities, "_tdp_burst_ceilings",
                                   return_value=(54, 54, 25)):
                c = capabilities.detect()
        self.assertEqual(args, {"stapm-limit": 30, "fast-limit": 41,
                                "slow-limit": 32, "apu-slow-limit": 32})
        self.assertEqual((c.tdp_max, c.tdp_fast_max, c.tdp_slow_max), (30, 41, 32))

    def test_every_ryzenadj_limit_is_clamped(self):
        with _on_win5():
            args = _ryzenadj_args(lambda: tdp_mod.set_tdp_native(
                120, stapm_limit=120_000, fast_limit=120_000,
                sustained_limit=100_000, apu_slow_limit=120_000))
        self.assertEqual(args, {"stapm-limit": 80, "fast-limit": 85,
                                "slow-limit": 85, "apu-slow-limit": 85})

    def test_other_devices_are_not_clamped(self):
        with mock.patch.object(tdp_mod, "device_power_cap", return_value=None):
            args = _ryzenadj_args(lambda: tdp_mod.set_tdp_native(120))
        self.assertEqual(args["stapm-limit"], 120)

    def test_thermal_limit_is_88_when_the_bios_one_is_not_known(self):
        with _on_win5(), mock.patch.dict(tdp_mod.os.environ, clear=False) as env:
            env.pop("POWERDECK_TCTL_TEMP", None)
            self.assertIn("--tctl-temp=88", _ryzenadj_command(lambda: tdp_mod.set_tdp_native(45)))

    def test_thermal_limit_is_written_only_when_asked_for(self):
        with _on_win5(), mock.patch.dict(tdp_mod.os.environ, {"POWERDECK_TCTL_TEMP": "92"}):
            self.assertIn("--tctl-temp=92", _ryzenadj_command(lambda: tdp_mod.set_tdp_native(45)))

    def test_rapl_fallback_is_clamped(self):
        with _on_win5(), mock.patch.object(tdp_mod, "file_exists", return_value=True), \
             mock.patch.object(tdp_mod, "write_sysfs", return_value=True) as write:
            tdp_mod.set_tdp_sysfs(120)
        self.assertEqual(write.call_args[0][1], "80000000")

    def test_slider_limits_stop_at_the_cap(self):
        with _on_win5(), \
             mock.patch.object(capabilities, "_tdp_limits_from_processor_db",
                               return_value=(4, 120, 90)), \
             mock.patch.object(capabilities, "_tdp_burst_ceilings",
                               return_value=(120, 100, 25)):
            c = capabilities.detect()
        self.assertEqual((c.tdp_max, c.tdp_fast_max, c.tdp_slow_max, c.default_tdp),
                         (80, 85, 85, 80))


class SavedValueTests(unittest.TestCase):
    def test_a_higher_saved_tdp_is_applied_at_the_cap(self):
        p = _capped_setup("ac", tdp=90)
        calls, patch = _writes()
        with _on_win5(), patch:
            self.assertEqual(p._effective_tdp(p.current_profile), (80, "set"))
            p._apply_power(p.current_profile)
        self.assertEqual(calls, [(80, 85, 85, 85)])
        self.assertEqual(p.current_profile.tdp, 90, "the saved value is kept")

    def test_higher_bios_limits_are_recorded_at_the_cap(self):
        p = _capped_setup("ac", bios=None)
        with _on_win5(), _smu(90.0, 95.0, 90.0), \
             mock.patch.object(p, "_boot_id", return_value="b2"):
            p._capture_firmware_limits()
        saved = p.persistent.get("firmware_limits")
        self.assertEqual((saved["stapm"], saved["fast"], saved["slow"], saved["apu_slow"]),
                         (80, 85, 85, 85))

    def test_ppt_may_sit_above_the_stapm_cap(self):
        p = _capped_setup("ac", tdp=75)
        calls, patch = _writes()
        with _on_win5(), patch:
            p._apply_power(p.current_profile)
        self.assertEqual(calls, [(75, 85, 83, 85)])


class UnsetProfileTests(unittest.TestCase):
    """Nothing set: the computed value is enforced, so limits raised by
    something else come back under the cap."""

    def _verify(self, live_fast):
        p = _capped_setup("ac")
        calls, patch = _writes()
        with _on_win5(), patch, _smu(30.0, live_fast, 33.0):
            for _ in range(20):
                p._verify_tdp_limit()
        return p, calls

    def test_limits_that_match_are_left_alone(self):
        _, calls = self._verify(39.0)
        self.assertEqual(calls, [])

    def test_limits_above_the_cap_are_pulled_back_without_looping(self):
        p, calls = self._verify(95.0)
        self.assertEqual(calls[0], (30, 39, 33, 39))
        self.assertEqual(len(calls), p.DRIFT_MAX_FAILED_ASSERTS)


if __name__ == "__main__":
    unittest.main()
