"""Tests for the custom fPPT/sPPT limits and the global TDP slider range.

Ryzen AI MAX+ 395 limits are used throughout: fPPT 120 W, sPPT 100 W and a
4-120 W range (detection keeps a 4 W floor, below AMD's 45 W cTDP). No test touches real hardware.
"""
from __future__ import annotations

import asyncio
import subprocess
import unittest
from unittest import mock

import tests.conftest  # noqa: F401

from powerdeck import capabilities
from powerdeck import plugin as plugin_module
from powerdeck.hardware import tdp as tdp_mod
from powerdeck.state import PersistentSettings, PowerProfile

CEIL = {"fast_max": 120, "slow_max": 100, "burst_delta": 25}


def _run(coro):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


def _plugin(tdp=45, measured=True, native=True, **profile):
    p = plugin_module.Plugin()
    c = capabilities.Capabilities()
    c.power_control.native_tdp_available = native
    c.tdp_min, c.tdp_max, c.default_tdp = 4, 120, 55
    if measured:
        c.tdp_fast_max, c.tdp_slow_max, c.tdp_burst_delta = 120, 100, 25
    p.capabilities = c
    p.current_profile = PowerProfile(tdp=tdp, **profile)
    for key in ("tdp_range_enabled", "tdp_range_min", "tdp_range_max",
                "firmware_limits"):
        p.persistent.set(key, PersistentSettings.DEFAULTS.get(key))
    return p


def _smu(stapm, fast, slow):
    info = {"STAPM LIMIT": stapm, "PPT LIMIT FAST": fast, "PPT LIMIT SLOW": slow}
    return mock.patch.object(tdp_mod, "get_smu_info", return_value=info)


def _ryzenadj_command(fn):
    """Run `fn` and return the flags ryzenadj was given."""
    done = subprocess.CompletedProcess([], 0, "", "")
    with mock.patch.object(tdp_mod, "_find_ryzenadj", return_value="/x/ryzenadj"), \
         mock.patch.object(tdp_mod.subprocess, "run", return_value=done) as run:
        fn()
    return " ".join(run.call_args[0][0][1:])


def _writes(ok=True):
    """Capture ryzenadj writes as (stapm, fast, slow, apu_slow) in watts."""
    calls = []

    def fake(watts, **kw):
        calls.append(tuple(
            kw[k] // 1000 for k in
            ("stapm_limit", "fast_limit", "sustained_limit", "apu_slow_limit")
        ))
        return ok

    return calls, mock.patch.object(tdp_mod, "set_tdp_native", side_effect=fake)


class CustomLimitsTests(unittest.TestCase):
    def _limits(self, watts, fast, slow):
        return tdp_mod.custom_limits(watts, fast_offset=fast, slow_offset=slow, **CEIL)

    def test_offsets_follow_the_tdp(self):
        self.assertEqual(self._limits(45, 10, 5), (45, 55, 50))
        self.assertEqual(self._limits(60, 10, 5), (60, 70, 65))

    def test_capped_at_chip_ceilings(self):
        self.assertEqual(self._limits(110, 40, 40), (110, 120, 100))

    def test_fast_never_below_slow(self):
        self.assertEqual(self._limits(45, 0, 10), (45, 55, 55))

    def test_negative_offset_is_floored_at_tdp(self):
        self.assertEqual(self._limits(60, -10, -10), (60, 60, 60))

    def test_missing_offsets_use_the_default_formula(self):
        self.assertEqual(self._limits(45, None, None), (45, 58, 50))


class SlowPptRoundingTests(unittest.TestCase):
    def test_default_sppt_rounds_half_up(self):
        # watts: 1.1 x watts -> expected sPPT
        cases = {5: 6, 15: 17, 35: 39, 44: 48, 45: 50, 46: 51, 55: 61, 75: 83}
        got = {w: tdp_mod.tiered_limits(w, **CEIL)[2] for w in cases}
        self.assertEqual(got, cases)


class PptHeadroomTests(unittest.TestCase):
    """Neither PPT window may exceed STAPM by more than 30%."""

    def test_custom_offsets_stop_at_30_percent(self):
        limits = tdp_mod.custom_limits(45, fast_offset=80, slow_offset=80, **CEIL)
        self.assertEqual(limits, (45, 58, 58))  # 58.5 rounds down

    def test_default_formula_stops_at_30_percent(self):
        self.assertEqual(tdp_mod.tiered_limits(30, **CEIL), (30, 39, 33))
        self.assertEqual(tdp_mod.tiered_limits(15, **CEIL), (15, 19, 17))

    def test_chip_ceiling_still_wins_when_lower(self):
        limits = tdp_mod.custom_limits(110, fast_offset=80, slow_offset=80, **CEIL)
        self.assertEqual(limits, (110, 120, 100))

    def test_offset_above_the_cap_returns_when_tdp_rises(self):
        offsets = {"fast_offset": 20, "slow_offset": 5}
        self.assertEqual(tdp_mod.custom_limits(30, **offsets, **CEIL), (30, 39, 35))
        self.assertEqual(tdp_mod.custom_limits(90, **offsets, **CEIL), (90, 110, 95))


class ApplyPptTests(unittest.TestCase):
    def test_switch_off_writes_default_formula(self):
        p = _plugin(pptCustom=False, fastPptOffset=10, slowPptOffset=5)
        calls, patch = _writes()
        with patch:
            p._apply_field("tdp", 45)
        self.assertEqual(calls, [(45, 58, 50, 58)])

    def test_switch_on_writes_offsets(self):
        p = _plugin(pptCustom=True, fastPptOffset=10, slowPptOffset=5)
        calls, patch = _writes()
        with patch:
            p._apply_field("tdp", 45)
        self.assertEqual(calls, [(45, 55, 50, 55)])

    def test_enabling_seeds_from_the_firmware_and_takes_over_tdp(self):
        p = _plugin(tdp=None)
        calls, patch = _writes()
        with patch, _smu(45.0, 55.0, 50.0):
            ok = _run(p.apply_settings({"pptCustom": True}))
        self.assertTrue(ok)
        prof = p.current_profile
        self.assertEqual((prof.tdp, prof.fastPptOffset, prof.slowPptOffset), (45, 10, 5))
        self.assertEqual(calls, [(45, 55, 50, 55)])

    def test_reenabling_keeps_stored_offsets(self):
        p = _plugin(fastPptOffset=10, slowPptOffset=5)
        calls, patch = _writes()
        with patch, _smu(45.0, 70.0, 56.0):
            _run(p.apply_settings({"pptCustom": True}))
        self.assertEqual(calls, [(45, 55, 50, 55)])

    def test_moving_both_sliders_writes_once(self):
        p = _plugin(pptCustom=True, fastPptOffset=10, slowPptOffset=5)
        calls, patch = _writes()
        with patch:
            _run(p.apply_settings({"slowPptOffset": 12, "fastPptOffset": 12}))
        self.assertEqual(calls, [(45, 57, 57, 57)])

    def test_rejected_write_is_not_persisted(self):
        p = _plugin(pptCustom=True, fastPptOffset=10, slowPptOffset=5)
        _, patch = _writes(ok=False)
        with patch, mock.patch.object(tdp_mod, "set_tdp_sysfs", return_value=False):
            ok = _run(p.apply_settings({"fastPptOffset": 30}))
        self.assertFalse(ok)
        self.assertEqual(p.current_profile.fastPptOffset, 10)

    def test_refused_on_a_chip_without_measured_ceilings(self):
        p = _plugin(measured=False)
        calls, patch = _writes()
        with patch:
            ok = _run(p.apply_settings({"pptCustom": True}))
        self.assertFalse(ok)
        self.assertFalse(p.current_profile.pptCustom)
        self.assertEqual(calls, [])


class PptWatchdogTests(unittest.TestCase):
    def test_reasserts_when_firmware_moves_only_fast_and_slow(self):
        p = _plugin(pptCustom=True, fastPptOffset=10, slowPptOffset=5)
        calls, patch = _writes()
        with patch, _smu(45.0, 81.0, 70.0):
            p._verify_tdp_limit()
        self.assertEqual(calls, [(45, 55, 50, 55)])

    def test_quiet_when_all_three_match(self):
        p = _plugin(pptCustom=True, fastPptOffset=10, slowPptOffset=5)
        calls, patch = _writes()
        with patch, _smu(45.0, 55.0, 50.0):
            p._verify_tdp_limit()
        self.assertEqual(calls, [])

    def test_checks_fast_and_slow_with_the_switch_off(self):
        # TDP set to the BIOS STAPM: after sleep only fast and slow give away
        # that the firmware put its own limits back.
        p = _plugin(tdp=45)
        calls, patch = _writes()
        with patch, _smu(45.0, 55.0, 50.0):
            p._verify_tdp_limit()
        self.assertEqual(calls, [(45, 58, 50, 58)])

    def test_checks_all_three_on_a_chip_without_measured_ceilings(self):
        p = _plugin(tdp=45, measured=False)
        calls, patch = _writes()
        with patch, _smu(45.0, 55.0, 50.0):
            p._verify_tdp_limit()
        self.assertEqual(calls, [(45, 45, 45, 45)])

    def test_resume_re_arms_a_watchdog_that_gave_up(self):
        p = _plugin(tdp=90)
        p._tdp_last_assert, p._tdp_disagree_count = 90, p.DRIFT_MAX_FAILED_ASSERTS
        calls, patch = _writes()
        with patch, _smu(45.0, 55.0, 50.0):
            p._verify_tdp_limit()
            self.assertEqual(calls, [], "stays stood down on an ordinary tick")
            p._verify_tdp_limit(resume=True)
        self.assertEqual(calls, [(90, 115, 99, 115)])

    def test_clamped_ppt_does_not_stop_stapm_enforcement(self):
        p = _plugin(tdp=45)
        calls, patch = _writes()
        with patch, _smu(45.0, 55.0, 50.0):       # fast/slow never accepted
            for _ in range(20):
                p._verify_tdp_limit()
        self.assertEqual(len(calls), p.DRIFT_MAX_FAILED_ASSERTS, "no endless loop")
        calls.clear()
        with patch, _smu(28.0, 55.0, 50.0):       # STAPM moves later
            p._verify_tdp_limit()
        self.assertEqual(len(calls), 1)


class TdpRangeTests(unittest.TestCase):
    def _range(self, p):
        return _run(p.get_state())["capabilities"]["tdp_range"]

    def test_saved_range_survives_a_new_plugin_instance(self):
        p = _plugin()
        self.assertTrue(_run(p.set_tdp_range(True, 50, 60)))
        reloaded = PersistentSettings(p.settings_dir)
        self.assertEqual(
            (reloaded.get("tdp_range_enabled"), reloaded.get("tdp_range_min"),
             reloaded.get("tdp_range_max")),
            (True, 50, 60),
        )

    def test_range_stays_within_the_chip(self):
        p = _plugin()
        _run(p.set_tdp_range(True, 1, 500))
        r = self._range(p)
        self.assertEqual((r["min"], r["max"]), (4, 120))

    def test_min_above_max_is_reconciled(self):
        p = _plugin()
        _run(p.set_tdp_range(True, 90, 60))
        r = self._range(p)
        self.assertEqual((r["min"], r["max"]), (90, 90))

    def test_slider_widens_for_a_profile_outside_the_range(self):
        p = _plugin(tdp=80)
        _run(p.set_tdp_range(True, 50, 60))
        r = self._range(p)
        self.assertEqual((r["slider_min"], r["slider_max"]), (50, 80))
        self.assertEqual((r["min"], r["max"]), (50, 60))

    def test_disabled_range_uses_chip_limits_and_keeps_values(self):
        p = _plugin()
        _run(p.set_tdp_range(False, 50, 60))
        r = self._range(p)
        self.assertEqual((r["slider_min"], r["slider_max"]), (4, 120))
        self.assertEqual((r["min"], r["max"]), (50, 60))

    def test_saving_a_range_does_not_change_tdp(self):
        p = _plugin(tdp=80)
        calls, patch = _writes()
        with patch:
            _run(p.set_tdp_range(True, 50, 60))
        self.assertEqual(p.current_profile.tdp, 80)
        self.assertEqual(calls, [])


class PptStateTests(unittest.TestCase):
    def test_state_reports_effective_limits(self):
        p = _plugin(tdp=45, pptCustom=True, fastPptOffset=10, slowPptOffset=5)
        ppt = _run(p.get_state())["capabilities"]["ppt"]
        self.assertEqual(
            ppt,
            {"available": True, "fast": 55, "slow": 50, "fast_max": 58, "slow_max": 58},
        )

    def test_state_hides_ppt_without_measured_ceilings(self):
        p = _plugin(measured=False)
        self.assertFalse(_run(p.get_state())["capabilities"]["ppt"]["available"])


if __name__ == "__main__":
    unittest.main()
