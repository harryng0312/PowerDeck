"""Tests for deriving TDP across the AC and battery profiles.

Battery defaults to 2/3 of the plugged-in TDP and the other way round, only
for the side the user has not set. With neither set, the value comes from the
BIOS limit (see test_new_profile_tdp). No test touches real hardware.
"""
from __future__ import annotations

import os
import shutil
import unittest
from unittest import mock

import tests.conftest  # noqa: F401

from powerdeck.hardware import ac as ac_mod, tdp as tdp_mod
from powerdeck.state import PowerProfile
from tests.test_ppt_and_tdp_range import CEIL, _plugin, _run, _ryzenadj_command, _smu, _writes

BIOS = {"boot_id": "b1", "stapm": 45, "fast": 55, "slow": 50, "apu_slow": 55}


def _setup(source="ac", tdp=None, sibling=None, bios=BIOS, **profile):
    """A plugin on `source`, with the other side's profile saved to disk."""
    p = _plugin(tdp=tdp, **profile)
    shutil.rmtree(p.profile_store.profile_dir, ignore_errors=True)
    other = "battery" if source == "ac" else "ac"
    p.current_profile_id = f"00000000_{source}"
    if sibling is not None:
        p.profile_store.save(f"00000000_{other}", PowerProfile(tdp=sibling))
    p.persistent.set("firmware_limits", dict(bios) if bios else None)
    return p


def _apply(p):
    calls, patch = _writes()
    with patch:
        p._apply_power(p.current_profile)
    return calls


class DerivedTdpTests(unittest.TestCase):
    def test_battery_is_two_thirds_of_the_ac_setting(self):
        self.assertEqual(_apply(_setup("battery", sibling=90)), [(60, 78, 66, 78)])

    def test_ac_is_three_halves_of_the_battery_setting(self):
        self.assertEqual(_apply(_setup("ac", sibling=40)), [(60, 78, 66, 78)])

    def test_derived_value_rounds_half_up(self):
        # 3/2 x 27 = 40.5 and 3/2 x 25 = 37.5
        for battery, ac in ((27, 41), (25, 38), (31, 47)):
            p = _setup("ac", sibling=battery)
            self.assertEqual(p._effective_tdp(p.current_profile)[0], ac)

    def test_own_setting_is_never_replaced(self):
        calls = _apply(_setup("battery", tdp=50, sibling=90))
        self.assertEqual(calls[0][0], 50)

    def test_battery_goes_below_the_published_ctdp(self):
        calls = _apply(_setup("battery", sibling=45))
        self.assertEqual(calls, [(30, 39, 33, 39)])

    def test_derived_ac_may_be_below_the_published_ctdp(self):
        self.assertEqual(_apply(_setup("ac", sibling=20))[0][0], 30)

    def test_derived_value_stops_at_4w(self):
        self.assertEqual(_apply(_setup("battery", sibling=5))[0][0], 4)

    def test_battery_derives_from_bios_when_neither_is_set(self):
        self.assertEqual(_apply(_setup("battery"))[0][0], 20)

    def test_replugging_writes_the_value_for_the_bios_again(self):
        self.assertEqual(_apply(_setup("ac")), [(30, 39, 33, 39)])

    def test_nothing_written_without_a_setting_or_bios_reading(self):
        self.assertEqual(_apply(_setup("battery", bios=None)), [])

    def test_not_derived_without_ryzenadj(self):
        p = _setup("battery", sibling=90)
        p.capabilities.power_control.native_tdp_available = False
        self.assertEqual(p._effective_tdp(p.current_profile), (None, "firmware"))

    def test_switching_to_battery_applies_the_derived_value(self):
        p = _setup("ac", tdp=90)
        calls, patch = _writes()
        with patch:
            p.switch_active_profile("00000000_battery")
        self.assertEqual(calls[-1][0], 60)
        self.assertIsNone(p.current_profile.tdp, "derived value must not be saved")

    def test_watchdog_enforces_the_derived_value(self):
        p = _setup("battery", sibling=90)
        calls, patch = _writes()
        with patch, mock.patch.object(tdp_mod, "get_tdp_native", return_value=45):
            p._verify_tdp_limit()
        self.assertEqual(calls[0][0], 60)

    def test_watchdog_writes_nothing_without_a_bios_reading(self):
        p = _setup("ac", bios=None)
        calls, patch = _writes()
        with patch, mock.patch.object(tdp_mod, "get_tdp_native", return_value=30):
            p._verify_tdp_limit()
        self.assertEqual(calls, [])

    def test_custom_ppt_on_a_derived_profile_keeps_it_derived(self):
        p = _setup("battery", sibling=90)
        calls, patch = _writes()
        with patch, _smu(60.0, 70.0, 65.0):
            self.assertTrue(_run(p.apply_settings({"pptCustom": True})))
        self.assertIsNone(p.current_profile.tdp)
        self.assertEqual(calls, [(60, 70, 65, 70)])

    def test_moving_a_ppt_slider_stops_the_computed_default(self):
        p = _setup("battery", sibling=45)
        calls, patch = _writes()
        with patch, _smu(30.0, 39.0, 33.0):
            _run(p.apply_settings({"pptCustom": True}))
            _run(p.apply_settings({"slowPptOffset": 6, "fastPptOffset": 9}))
        self.assertEqual(p.current_profile.tdp, 30)
        self.assertEqual(p.profile_store.load("00000000_battery").tdp, 30)
        p.profile_store.save("00000000_ac", PowerProfile(tdp=70))
        self.assertEqual(_apply(p), [(30, 39, 36, 39)])

    def test_moving_a_ppt_slider_on_an_unset_profile_keeps_its_tdp(self):
        p = _setup("ac", pptCustom=True, fastPptOffset=10, slowPptOffset=5)
        _, patch = _writes()
        with patch:
            _run(p.apply_settings({"fastPptOffset": 12}))
        self.assertEqual(p.current_profile.tdp, 30)

    def test_a_rejected_ppt_move_leaves_the_profile_derived(self):
        p = _setup("battery", sibling=45, pptCustom=True,
                   fastPptOffset=9, slowPptOffset=3)
        _, patch = _writes(ok=False)
        with patch:
            self.assertFalse(_run(p.apply_settings({"fastPptOffset": 6})))
        self.assertIsNone(p.current_profile.tdp)


class BiosCaptureTests(unittest.TestCase):
    def _capture(self, p, boot):
        live = _smu(45.0, 55.0, 50.0)
        with live, mock.patch.object(p, "_boot_id", return_value=boot):
            p._capture_firmware_limits()
        return p.persistent.get("firmware_limits")

    def test_captured_once_per_boot(self):
        p = _setup(bios=dict(BIOS, boot_id="b1", stapm=80))
        self.assertEqual(self._capture(p, "b1")["stapm"], 80)
        self.assertEqual(self._capture(p, "b2")["stapm"], 45)

    def _captured_tctl(self, reading):
        p = _setup(bios=None)
        info = {"STAPM LIMIT": 45.0}
        if reading is not None:
            info["THM LIMIT CORE"] = reading
        with mock.patch.object(tdp_mod, "get_smu_info", return_value=info), \
             mock.patch.object(p, "_boot_id", return_value="b2"):
            p._capture_firmware_limits()
        return p.persistent.get("firmware_limits")["tctl"]

    def test_remembers_the_bios_thermal_limit(self):
        self.assertEqual(self._captured_tctl(85.0), 85)

    def test_ignores_a_missing_or_implausible_thermal_limit(self):
        for reading in (None, 0.0, 255.0):
            self.assertIsNone(self._captured_tctl(reading), reading)

    def _command(self, tdp, bios):
        p = _setup("ac", tdp=tdp, bios=bios)
        return _ryzenadj_command(lambda: p._apply_power(p.current_profile))

    def test_writes_the_bios_thermal_limit_back(self):
        # The user's own TDP and the restore of the BIOS limits alike.
        for tdp in (40, None):
            self.assertIn("--tctl-temp=85", self._command(tdp, dict(BIOS, tctl=85)), tdp)

    def test_writes_88_when_the_bios_thermal_limit_is_unknown(self):
        for tdp in (40, None):
            self.assertIn("--tctl-temp=88", self._command(tdp, BIOS), tdp)


class PerGameToggleTests(unittest.TestCase):
    def test_turning_it_off_mid_game_loads_the_default_profile(self):
        p = _setup("ac")
        self.addCleanup(p.persistent.set, "per_game_profiles_enabled", True)
        p.profile_store.save("00000000_ac", PowerProfile())
        p.current_profile_id = "570_ac"
        p.current_profile = PowerProfile(tdp=110)
        _, patch = _writes()
        with patch, mock.patch.object(ac_mod, "get_ac_power_status", return_value=True):
            _run(p.set_per_game_profiles_enabled(False))
        self.assertEqual(p.current_profile_id, "00000000_ac")
        self.assertIsNone(p.current_profile.tdp, "the game's TDP must not stay active")
        self.assertEqual(p.profile_store.load("570_ac").tdp, 110, "game profile is saved")
        self.assertIsNone(p.profile_store.load("00000000_ac").tdp)


class DerivedStateTests(unittest.TestCase):
    def _caps(self, p):
        return _run(p.get_state())["capabilities"]

    def test_state_reports_value_and_origin(self):
        self.assertEqual(self._caps(_setup("battery", sibling=90))["tdp"],
                         {"watts": 60, "source": "derived"})
        self.assertEqual(self._caps(_setup("ac"))["tdp"],
                         {"watts": 30, "source": "reduced"})

    def test_slider_reaches_4w_on_both_power_sources(self):
        for source in ("battery", "ac"):
            self.assertEqual(self._caps(_setup(source))["tdp_range"]["slider_min"], 4)

    def test_state_shows_the_default_ppt_of_an_unset_profile(self):
        ppt = self._caps(_setup("ac"))["ppt"]
        self.assertEqual((ppt["fast"], ppt["slow"]), (39, 33))


if __name__ == "__main__":
    unittest.main()
