"""No BIOS limit to read: handheld chips of the Z1E/Z2E class start at 25 W."""
from __future__ import annotations

import unittest
from unittest import mock

import tests.conftest  # noqa: F401

from powerdeck.hardware import tdp as tdp_mod
from tests.test_power_source_tdp import BIOS, _apply, _setup


def _on(cpu, bios=None, source="ac", **kwargs):
    p = _setup(source, bios=bios, **kwargs)
    p.capabilities.cpu_name = cpu
    return p


class ChipTests(unittest.TestCase):
    def test_which_chips_have_a_fallback(self):
        for cpu in ("AMD Ryzen Z1 Extreme", "AMD Ryzen Z2 Extreme",
                    "AMD Ryzen AI Z2 Extreme",
                    "AMD Ryzen AI 9 HX 370 w/ Radeon 890M",
                    "AMD Ryzen AI 9 HX PRO 375 w/ Radeon 890M",
                    "AMD Ryzen 7 7840U w/ Radeon  780M Graphics",
                    "AMD Ryzen 7 8840U w/ Radeon 780M Graphics"):
            self.assertEqual(tdp_mod.fallback_tdp(cpu), 25, cpu)
        for cpu in ("AMD Ryzen Z1", "AMD Ryzen Z2 Go", "AMD RYZEN AI MAX+ 395",
                    "AMD Ryzen 9 7945HX", "AMD Custom APU 0405", ""):
            self.assertIsNone(tdp_mod.fallback_tdp(cpu), cpu)

    def test_the_win_5_is_left_as_it_was(self):
        dmi = {"/sys/class/dmi/id/sys_vendor": "GPD",
               "/sys/class/dmi/id/product_name": "G1618-05"}
        with mock.patch.object(tdp_mod, "read_sysfs",
                               side_effect=lambda path, default="": dmi.get(path, default)):
            self.assertIsNone(tdp_mod.fallback_tdp("AMD Ryzen AI 9 HX 370"))


class UnreadableBiosTests(unittest.TestCase):
    def test_plugged_in_gets_25_w(self):
        p = _on("AMD Ryzen Z1 Extreme")
        self.assertEqual(p._effective_tdp(p.current_profile), (25, "default"))
        self.assertEqual(_apply(p)[0][0], 25)

    def test_battery_gets_two_thirds_of_it(self):
        p = _on("AMD Ryzen Z1 Extreme", source="battery")
        self.assertEqual(p._effective_tdp(p.current_profile), (17, "derived"))

    def test_the_users_own_value_wins(self):
        p = _on("AMD Ryzen Z1 Extreme", tdp=18)
        self.assertEqual(p._effective_tdp(p.current_profile), (18, "set"))

    def test_the_other_sources_value_wins(self):
        p = _on("AMD Ryzen Z1 Extreme", source="battery", sibling=30)
        self.assertEqual(p._effective_tdp(p.current_profile), (20, "derived"))

    def test_a_readable_bios_limit_wins(self):
        p = _on("AMD Ryzen Z1 Extreme", bios=BIOS)
        self.assertEqual(p._effective_tdp(p.current_profile), (45, "firmware"))

    def test_other_chips_still_write_nothing(self):
        p = _on("AMD Ryzen Z2 Go")
        self.assertEqual(p._effective_tdp(p.current_profile), (None, "firmware"))


if __name__ == "__main__":
    unittest.main()
