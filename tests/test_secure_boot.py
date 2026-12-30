"""PowerDeck locks itself, and says why, where it cannot or must not work:
an AMD chip with Secure Boot on (ryzenadj is blocked), and any Intel chip."""
from __future__ import annotations

import unittest
from unittest import mock

import tests.conftest  # noqa: F401

from powerdeck import capabilities, fan_control
from powerdeck import plugin as plugin_module
from tests.test_ppt_and_tdp_range import _plugin, _run, _writes


def _detect(secure_boot, amd):
    power = capabilities.PowerControlCapabilities(secure_boot_enabled=secure_boot)
    with mock.patch.object(capabilities, "_detect_power_control_method", return_value=power), \
         mock.patch.object(capabilities, "_detect_amd", return_value=amd), \
         mock.patch.object(capabilities, "_detect_intel", return_value=not amd):
        return capabilities.detect()


def _locked_plugin(**profile):
    p = _plugin(**profile)
    p.capabilities.locked = "secure_boot"
    return p


class DetectionTests(unittest.TestCase):
    def test_why_a_machine_is_locked(self):
        for secure_boot, amd, reason in ((True, True, "secure_boot"), (False, True, None),
                                         (True, False, "intel"), (False, False, "intel")):
            caps = _detect(secure_boot, amd)
            self.assertEqual(caps.locked, reason, (secure_boot, amd))
            self.assertEqual(caps.to_dict()["locked"], reason)

    def test_an_unreadable_processor_is_not_locked(self):
        power = capabilities.PowerControlCapabilities()
        with mock.patch.object(capabilities, "_detect_power_control_method", return_value=power), \
             mock.patch("builtins.open", side_effect=OSError):
            self.assertIsNone(capabilities.detect().locked)


class LockedPluginTests(unittest.TestCase):
    def test_nothing_is_written_to_hardware(self):
        p = _locked_plugin(tdp=45)
        calls, patch = _writes()
        with patch, mock.patch.object(plugin_module.cpu_mod, "set_governor") as governor, \
             mock.patch.object(plugin_module.cpu_mod, "set_smt") as smt:
            p._apply_profile_full(p.current_profile)
            p._apply_power(p.current_profile)
        self.assertEqual((calls, governor.call_count, smt.call_count), ([], 0, 0))

    def test_requests_that_change_things_are_refused(self):
        p = _locked_plugin(tdp=45)
        with mock.patch.object(p.fan, "set_level") as level, \
             mock.patch.object(p.fan, "set_custom") as curve, \
             mock.patch.object(plugin_module.controller_emulation, "set_mode") as controller:
            for call in (p.apply_settings({"tdp": 30, "smt": False}),
                         p.set_fan_level("max"),
                         p.set_tdp_range(True, 10, 20),
                         p.set_per_game_profiles_enabled(False),
                         p.set_controller_mode("x"),
                         p.set_rog_ally_fan_mode(0, 1),
                         p.set_rog_ally_mcu_powersave(True)):
                self.assertFalse(_run(call))
            self.assertIsNone(_run(p.set_fan_curve([[45, 30], [90, 100]])))
        self.assertEqual((level.call_count, curve.call_count, controller.call_count), (0, 0, 0))
        self.assertEqual(p.current_profile.tdp, 45, "the saved profile is kept")

    def test_steam_display_settings_are_left_alone(self):
        p = _locked_plugin(tdp=45, frameLimit=40, refreshRate=90)
        context = _run(p.get_display_context())
        self.assertEqual(set(context["settings"].values()), {None})
        self.assertFalse(_run(p.record_display_settings(p.current_profile_id, {"frameLimit": 30})))

    def test_starting_up_leaves_the_fan_to_the_device_and_the_saved_level(self):
        p = plugin_module.Plugin()
        p.persistent.set("fan_level", "max")
        caps = capabilities.Capabilities()
        caps.locked = "intel"
        calls, patch = _writes()
        with patch, mock.patch.object(capabilities, "detect", return_value=caps), \
             mock.patch.object(plugin_module.cpu_mod, "set_governor") as governor:
            p.initialize()
        self.assertEqual(p.fan.level, fan_control.AUTO)
        self.assertEqual(p.persistent.get("fan_level"), "max")
        self.assertEqual((calls, governor.call_count), ([], 0))

    def test_the_plugin_starts_and_unloads_cleanly(self):
        p = _locked_plugin()

        async def cycle():
            with mock.patch.object(p, "initialize"), \
                 mock.patch.object(p, "_open_desktop_socket"), \
                 mock.patch.object(p.fan, "start") as start:
                await p._main()
                await p._unload()
            return start.call_count

        self.assertEqual(_run(cycle()), 0)


if __name__ == "__main__":
    unittest.main()
