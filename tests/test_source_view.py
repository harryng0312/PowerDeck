"""Using the other power source's profile without plugging or unplugging."""
from __future__ import annotations

import unittest
from unittest import mock

import tests.conftest  # noqa: F401

from powerdeck import plugin as plugin_module
from powerdeck.state import PowerProfile
from tests.test_power_source_tdp import _setup
from tests.test_ppt_and_tdp_range import _run, _writes

GAME = "111"


class _Base(unittest.TestCase):
    def setUp(self):
        self.p = _setup("ac", tdp=45)
        self.p.current_profile_id = f"{GAME}_ac"
        self.p.profile_store.save(f"{GAME}_battery", PowerProfile(tdp=20))
        self.ac = True
        self.writes, ryzenadj = _writes()
        for patch in (ryzenadj,
                      mock.patch.object(plugin_module.ac_mod, "get_ac_power_status",
                                        side_effect=lambda: self.ac)):
            patch.start()
            self.addCleanup(patch.stop)

    def view(self, source):
        return _run(self.p.set_power_source_view(source))

    def state(self):
        return _run(self.p.get_state())


class ViewTests(_Base):
    def test_choosing_battery_on_ac_applies_the_battery_profile(self):
        self.assertTrue(self.view("battery"))
        self.assertEqual(self.p.current_profile_id, f"{GAME}_battery")
        self.assertEqual(self.writes[-1][0], 20)
        state = self.state()
        self.assertEqual((state["ac_power"], state["source_view"]), (True, "battery"))

    def test_edits_go_to_the_profile_in_view(self):
        self.view("battery")
        _run(self.p.apply_settings({"tdp": 15}))
        self.assertEqual(self.p.profile_store.load(f"{GAME}_battery").tdp, 15)
        self.assertEqual(self.p.profile_store.load(f"{GAME}_ac").tdp, 45)

    def test_choosing_the_real_source_ends_the_override(self):
        self.view("battery")
        self.view("ac")
        self.assertEqual(self.p.current_profile_id, f"{GAME}_ac")
        self.assertIsNone(self.state()["source_view"])

    def test_the_frontend_asking_for_the_real_source_does_not_undo_it(self):
        self.view("battery")
        _run(self.p.apply_settings({"target_profile_id": f"{GAME}_ac"}))
        self.assertEqual(self.p.current_profile_id, f"{GAME}_battery")

    def test_the_display_context_names_the_view(self):
        self.view("battery")
        context = _run(self.p.get_display_context())
        self.assertEqual((context["ac_power"], context["source_view"]), (True, "battery"))

    def test_an_unknown_source_is_refused(self):
        self.assertFalse(self.view("usb"))
        self.assertEqual(self.p.current_profile_id, f"{GAME}_ac")

    def test_a_locked_machine_refuses(self):
        self.p.capabilities.locked = "intel"
        self.assertFalse(self.view("battery"))
        self.assertEqual(self.p.current_profile_id, f"{GAME}_ac")


class ReturnTests(_Base):
    def test_unplugging_ends_the_override_for_good(self):
        self.view("battery")
        self.ac = False
        self.assertIsNone(self.state()["source_view"])
        self.ac = True
        _run(self.p.apply_settings({"target_profile_id": f"{GAME}_ac"}))
        self.assertEqual(self.p.current_profile_id, f"{GAME}_ac")

    def test_another_game_starts_on_the_real_source(self):
        self.view("battery")
        _run(self.p.apply_settings({"target_profile_id": "222_battery"}))
        self.assertEqual(self.p.current_profile_id, "222_ac")
        self.assertIsNone(self.state()["source_view"])

    def test_turning_per_game_profiles_off_ends_it(self):
        self.view("battery")
        _run(self.p.set_per_game_profiles_enabled(False))
        self.assertEqual(self.p.current_profile_id, "00000000_ac")
        self.assertIsNone(self.state()["source_view"])

    def _monitor_tick(self, game, last_game, last_ac):
        self.p._last_detected_game_id, self.p._last_ac_power_state = last_game, last_ac
        waits = iter((False, True))
        with mock.patch.object(self.p, "_detect_running_game_appid", return_value=game), \
             mock.patch.object(self.p._game_monitor_stop, "wait",
                               side_effect=lambda timeout: next(waits)):
            self.p._game_monitor()

    def test_the_monitor_keeps_the_view_while_nothing_changes(self):
        self.view("battery")
        # The monitor may notice the game only after the user chose the view.
        self._monitor_tick(GAME, "00000000", True)
        self.assertEqual(self.p.current_profile_id, f"{GAME}_battery")

    def test_the_monitor_returns_to_the_real_source_on_a_new_game(self):
        self.view("battery")
        self._monitor_tick("222", GAME, True)
        self.assertEqual(self.p.current_profile_id, "222_ac")


if __name__ == "__main__":
    unittest.main()
