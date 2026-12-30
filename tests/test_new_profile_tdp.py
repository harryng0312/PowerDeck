"""TDP of a profile nobody has set.

It takes, in order: the game's other power source, the Default profile, and a
share of the BIOS limit. No test touches real hardware.
"""
from __future__ import annotations

import unittest
from unittest import mock

import tests.conftest  # noqa: F401

from powerdeck.hardware import tdp as tdp_mod
from powerdeck.state import PowerProfile
from tests.test_power_source_tdp import BIOS, _apply, _setup
from tests.test_ppt_and_tdp_range import _run, _writes


def _game(source="ac", bios=BIOS, default_ac=None, default_battery=None, **kwargs):
    """A plugin inside game 570, with the Default profile saved to disk."""
    p = _setup(source, bios=bios, **kwargs)
    p.current_profile_id = f"570_{source}"
    for side, watts in (("ac", default_ac), ("battery", default_battery)):
        if watts is not None:
            p.profile_store.save(f"00000000_{side}", PowerProfile(tdp=watts))
    return p


def _tdp(p):
    return p._effective_tdp(p.current_profile)


class ShareOfBiosTests(unittest.TestCase):
    def test_two_thirds_up_to_54_w_then_a_quarter_of_the_rest(self):
        # BIOS limit, plugged in, on battery
        for bios, ac, battery in ((30, 20, 13), (45, 30, 20), (54, 36, 24),
                                  (55, 36, 24), (56, 37, 25), (65, 39, 26),
                                  (80, 43, 29)):
            limits = dict(BIOS, stapm=bios)
            self.assertEqual(_tdp(_setup("ac", bios=limits)), (ac, "reduced"), bios)
            self.assertEqual(_tdp(_setup("battery", bios=limits)), (battery, "reduced"), bios)

    def test_writes_it_with_the_default_ppt_formula(self):
        self.assertEqual(_apply(_setup("ac")), [(30, 39, 33, 39)])
        self.assertEqual(_apply(_setup("battery")), [(20, 26, 22, 26)])

    def test_stops_at_the_chips_lowest(self):
        self.assertEqual(_tdp(_setup("ac", bios=dict(BIOS, stapm=5)))[0], 4)

    def test_watchdog_enforces_it(self):
        p = _setup("ac")
        calls, patch = _writes()
        with patch, mock.patch.object(tdp_mod, "get_tdp_native", return_value=45):
            p._verify_tdp_limit()
        self.assertEqual(calls[0][0], 30)


class DefaultProfileTests(unittest.TestCase):
    def test_a_game_takes_the_default_profiles_value(self):
        self.assertEqual(_tdp(_game("ac", default_ac=25)), (25, "inherited"))
        self.assertEqual(_tdp(_game("battery", default_battery=18)), (18, "inherited"))

    def test_the_default_profiles_other_source_is_converted(self):
        self.assertEqual(_tdp(_game("ac", default_battery=20)), (30, "inherited"))
        self.assertEqual(_tdp(_game("battery", default_ac=45)), (30, "inherited"))

    def test_the_same_source_comes_first(self):
        p = _game("battery", default_ac=60, default_battery=18)
        self.assertEqual(_tdp(p), (18, "inherited"))

    def test_the_games_own_other_source_comes_first(self):
        p = _game("battery", default_battery=18)
        p.profile_store.save("570_ac", PowerProfile(tdp=60))
        self.assertEqual(_tdp(p), (40, "derived"))

    def test_the_games_own_value_comes_first(self):
        self.assertEqual(_tdp(_game("ac", default_ac=25, tdp=50)), (50, "set"))

    def test_only_the_watts_are_taken_not_the_custom_ppt(self):
        p = _game("ac")
        p.profile_store.save("00000000_ac", PowerProfile(
            tdp=30, pptCustom=True, fastPptOffset=7, slowPptOffset=5))
        self.assertEqual(_apply(p), [(30, 39, 33, 39)])

    def test_is_capped_at_the_makers_rating(self):
        p = _game("ac", default_ac=100)
        with mock.patch.object(tdp_mod, "device_power_cap",
                               return_value=tdp_mod.PowerCap(stapm=80, ppt=85)):
            self.assertEqual(_tdp(p), (80, "inherited"))

    def test_works_without_a_bios_reading(self):
        self.assertEqual(_tdp(_game("ac", bios=None, default_ac=25)), (25, "inherited"))

    def test_the_default_profile_itself_uses_the_share_of_bios(self):
        self.assertEqual(_tdp(_setup("ac")), (30, "reduced"))

    def test_a_new_game_follows_later_changes_and_saves_nothing(self):
        p = _setup("ac", tdp=25)
        calls, patch = _writes()
        with patch:
            p.switch_active_profile("570_ac")
        self.assertEqual(calls[-1][0], 25)
        self.assertIsNone(p.profile_store.load("570_ac").tdp)
        p.profile_store.save("00000000_ac", PowerProfile(tdp=35))
        self.assertEqual(_tdp(p), (35, "inherited"))

    def test_platform_profile_change_writes_the_value_again(self):
        p = _game("ac", default_ac=25)
        calls, patch = _writes()
        with patch, mock.patch.object(p, "_apply_platform_profile", return_value=True):
            _run(p.apply_settings({"platformProfile": "balanced"}))
        self.assertEqual([c[0] for c in calls], [25])


if __name__ == "__main__":
    unittest.main()
