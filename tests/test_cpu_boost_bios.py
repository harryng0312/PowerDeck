"""CPU Boost switched off in the BIOS.

On a GPD Win 5, "Core Performance Boost: Disabled" removes the `cpb` CPU flag.
The boost sysfs file stays, so the toggle has to be locked from the flag, and
boost must be left alone: turning it "off" from software also caps the clock.
"""
from __future__ import annotations

import os
import tempfile
import unittest
from unittest import mock

import tests.conftest  # noqa: F401

from powerdeck import capabilities
from powerdeck.hardware import cpu as cpu_mod
from tests.test_ppt_and_tdp_range import _plugin, _run


def _cpuinfo(vendor="AuthenticAMD", flags="fpu msr cpb ssse3"):
    fh = tempfile.NamedTemporaryFile("w", delete=False)
    fh.write(f"processor\t: 0\nvendor_id\t: {vendor}\nflags\t\t: {flags}\n")
    fh.close()
    return fh.name


class DetectionTests(unittest.TestCase):
    def test_amd_without_cpb_is_disabled_by_the_bios(self):
        self.assertTrue(capabilities._boost_disabled_by_bios(_cpuinfo(flags="fpu msr")))

    def test_amd_with_cpb_is_not(self):
        self.assertFalse(capabilities._boost_disabled_by_bios(_cpuinfo()))

    def test_intel_has_no_cpb_and_is_left_alone(self):
        path = _cpuinfo(vendor="GenuineIntel", flags="fpu msr")
        self.assertFalse(capabilities._boost_disabled_by_bios(path))

    def test_nothing_is_locked_when_cpuinfo_cannot_be_read(self):
        missing = os.path.join(tempfile.mkdtemp(), "cpuinfo")
        self.assertFalse(capabilities._boost_disabled_by_bios(missing))

    def test_detection_reports_it(self):
        with mock.patch.object(capabilities, "CPU_BOOST_PATH", _cpuinfo()), \
             mock.patch.object(capabilities, "_boost_disabled_by_bios", return_value=True):
            self.assertTrue(capabilities.detect().to_dict()["cpu_boost_bios_disabled"])


    def test_reported_even_where_the_driver_drops_the_boost_file(self):
        missing = os.path.join(tempfile.mkdtemp(), "boost")
        with mock.patch.object(capabilities, "CPU_BOOST_PATH", missing), \
             mock.patch.object(capabilities, "_boost_disabled_by_bios", return_value=True):
            self.assertTrue(capabilities.detect().cpu_boost_bios_disabled)


class ApplyTests(unittest.TestCase):
    def _boost_writes(self, locked, saved):
        p = _plugin(cpuBoost=saved)
        p.capabilities.cpu_boost_bios_disabled = locked
        with mock.patch.object(cpu_mod, "set_boost", return_value=True) as write:
            ok = _run(p.apply_settings({"cpuBoost": saved}))
        self.assertTrue(ok)
        return [c.args[0] for c in write.call_args_list], p.current_profile.cpuBoost

    def test_boost_is_never_written_when_the_bios_disabled_it(self):
        for saved in (True, False):
            written, kept = self._boost_writes(locked=True, saved=saved)
            self.assertEqual(written, [])
            self.assertEqual(kept, saved)

    def test_boost_is_written_as_before_otherwise(self):
        for saved in (True, False):
            written, _ = self._boost_writes(locked=False, saved=saved)
            self.assertIn(saved, written)


if __name__ == "__main__":
    unittest.main()
