"""Frame limit, refresh rate and VRR are Steam settings that a profile remembers.

The backend only stores them; the frontend writes them into Steam.
"""
from __future__ import annotations

import unittest
from unittest import mock

import tests.conftest  # noqa: F401

from powerdeck import plugin as plugin_module
from powerdeck.plugin import Plugin
from powerdeck.state import PowerProfile

UNSET = {
    "frameLimit": None, "frameLimitOff": None, "refreshRate": None, "vrr": None,
    "frameLimitExternal": None, "frameLimitOffExternal": None, "vrrExternal": None,
}


class DisplaySettingsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        patcher = mock.patch.object(Plugin, "_apply_profile_full", return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.plugin = Plugin()
        for name in ("00000000_ac", "00000000_battery", "42_ac"):
            self.plugin.profile_store.save(name, PowerProfile())
        self.plugin.current_profile_id = "00000000_ac"
        self.plugin.current_profile = PowerProfile()

    def stored(self, profile_id):
        profile = self.plugin.profile_store.load(profile_id)
        return {key: getattr(profile, key) for key in UNSET}

    async def context(self, ac=True):
        with mock.patch.object(plugin_module.ac_mod, "get_ac_power_status", return_value=ac):
            return await self.plugin.get_display_context()

    async def test_a_new_profile_leaves_steam_alone(self):
        self.assertEqual(await self.context(), {
            "profile_id": "00000000_ac", "ac_power": True, "source_view": None, "per_game": True,
            "settings": UNSET,
        })

    async def test_the_values_are_saved_with_the_active_profile(self):
        ok = await self.plugin.apply_settings(
            {"frameLimit": 60, "frameLimitOff": False, "refreshRate": 90, "vrr": True})
        self.assertTrue(ok)
        wanted = {**UNSET, "frameLimit": 60, "frameLimitOff": False, "refreshRate": 90, "vrr": True}
        self.assertEqual(self.stored("00000000_ac"), wanted)
        self.assertEqual((await self.context())["settings"], wanted)
        self.assertEqual(self.stored("00000000_battery"), UNSET)

    async def test_the_external_screen_is_kept_apart(self):
        await self.plugin.apply_settings({"frameLimit": 60, "vrr": False})
        await self.plugin.apply_settings({"frameLimitExternal": 30, "frameLimitOffExternal": False})
        self.assertTrue(await self.plugin.record_display_settings("00000000_ac", {"vrrExternal": True}))
        self.assertEqual(self.stored("00000000_ac"), {
            **UNSET, "frameLimit": 60, "vrr": False,
            "frameLimitExternal": 30, "frameLimitOffExternal": False, "vrrExternal": True,
        })

    async def test_each_game_and_power_source_keeps_its_own(self):
        await self.plugin.apply_settings({"frameLimit": 40})
        await self.plugin.apply_settings({"target_profile_id": "42_ac", "frameLimit": 90})
        self.assertEqual((await self.context())["settings"]["frameLimit"], 90)
        await self.plugin.apply_settings({"target_profile_id": "00000000_ac"})
        self.assertEqual((await self.context())["settings"]["frameLimit"], 40)

    async def test_a_value_read_from_steam_goes_to_the_profile_it_was_read_for(self):
        self.assertTrue(await self.plugin.record_display_settings("00000000_ac", {"frameLimit": 45}))
        self.assertEqual(self.stored("00000000_ac")["frameLimit"], 45)

    async def test_it_is_dropped_when_the_profile_has_changed_meanwhile(self):
        await self.plugin.apply_settings({"target_profile_id": "42_ac"})
        self.assertFalse(await self.plugin.record_display_settings("00000000_ac", {"frameLimit": 45}))
        self.assertEqual(self.plugin.current_profile_id, "42_ac")
        self.assertEqual(self.stored("00000000_ac"), UNSET)
        self.assertEqual(self.stored("42_ac"), UNSET)

    async def test_only_display_values_can_be_recorded(self):
        self.assertTrue(await self.plugin.record_display_settings(
            "00000000_ac", {"tdp": 4, "vrr": True}))
        self.assertIsNone(self.plugin.current_profile.tdp)
        self.assertTrue(self.stored("00000000_ac")["vrr"])

    async def test_what_the_screen_reported_goes_to_the_log(self):
        with mock.patch.object(plugin_module.decky_plugin.logger, "info") as info:
            await self.plugin.log_display_info({"current": 118, "gamescope": None})
        info.assert_called_once_with('display info: {"current": 118, "gamescope": null}')

    async def test_per_game_off_is_reported(self):
        self.plugin.persistent.set("per_game_profiles_enabled", False)
        self.addCleanup(self.plugin.persistent.set, "per_game_profiles_enabled", True)
        self.assertFalse((await self.context())["per_game"])


if __name__ == "__main__":
    unittest.main()
