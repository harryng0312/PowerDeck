"""The built-in screen's refresh rates, as the panel itself declares them (EDID)."""
from __future__ import annotations

import os
import tempfile
import unittest
from unittest import mock

import tests.conftest  # noqa: F401

from powerdeck.hardware import panel
from powerdeck.plugin import Plugin

HEADER = bytes([0, 255, 255, 255, 255, 255, 255, 0])


def block(data: bytes) -> bytes:
    """Pad to 128 bytes and set the checksum."""
    data = data.ljust(127, b"\0")
    return data + bytes([(-sum(data)) % 256])


def detailed(hz, hactive=1920, hblank=96, vactive=1080, vblank=30) -> bytes:
    clock = round(hz * (hactive + hblank) * (vactive + vblank) / 10000)
    return bytes([
        clock & 255, clock >> 8,
        hactive & 255, hblank & 255, (hactive >> 8) << 4 | hblank >> 8,
        vactive & 255, vblank & 255, (vactive >> 8) << 4 | vblank >> 8,
    ]).ljust(18, b"\0")


def ranges(low, high) -> bytes:
    return bytes([0, 0, 0, 0xFD, 0, low, high]).ljust(18, b"\0")


def edid(*descriptors, extensions=()) -> bytes:
    base = HEADER + bytes(46) + b"".join(descriptors).ljust(72, b"\0")
    return block(base.ljust(126, b"\0") + bytes([len(extensions)])) + b"".join(extensions)


def cta(*timings) -> bytes:
    return block(bytes([0x02, 0x03, 4, 0]) + b"".join(timings))


def display_id(tag, khz_per_unit, hz) -> bytes:
    hactive, hblank, vactive, vblank = 1920, 96, 1080, 30
    clock = round(hz * (hactive + hblank) * (vactive + vblank) / (khz_per_unit * 1000)) - 1
    fields = (hactive - 1, hblank - 1, 48 - 1, 32 - 1, vactive - 1, vblank - 1, 3 - 1, 5 - 1)
    timing = clock.to_bytes(3, "little") + b"\0" + b"".join(v.to_bytes(2, "little") for v in fields)
    data_block = bytes([tag, 0, len(timing)]) + timing
    return block(bytes([0x70, 0x13, len(data_block), 0, 0]) + data_block)


class EdidTest(unittest.TestCase):
    def test_range_limits_give_both_ends(self):
        self.assertEqual(panel.refresh_range(edid(detailed(60), ranges(48, 120))), (48, 120))

    def test_without_them_the_fastest_timing_is_the_maximum(self):
        self.assertEqual(panel.refresh_range(edid(detailed(60), detailed(120))), (None, 120))

    def test_timings_in_a_cta_extension_count(self):
        self.assertEqual(panel.refresh_range(edid(detailed(60), extensions=[cta(detailed(120))])), (None, 120))

    def test_timings_in_a_displayid_extension_count(self):
        for tag, unit in ((0x03, 10), (0x22, 1)):
            data = edid(detailed(60), extensions=[display_id(tag, unit, 120)])
            self.assertEqual(panel.refresh_range(data), (None, 120), hex(tag))

    def test_what_is_not_an_edid_gives_nothing(self):
        for data in (b"", b"\0" * 128, HEADER, edid()):
            self.assertIsNone(panel.refresh_range(data))


class SysfsTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()

    def connector(self, name, data):
        os.makedirs(os.path.join(self.root, name))
        with open(os.path.join(self.root, name, "edid"), "wb") as f:
            f.write(data)

    def test_only_the_built_in_screen_is_read(self):
        self.connector("card1-DP-1", edid(detailed(240)))
        self.connector("card1-HDMI-A-1", edid(detailed(144)))
        self.connector("card1-eDP-1", edid(detailed(60), ranges(48, 120)))
        self.assertEqual(panel.built_in_refresh(self.root), {"min": 48, "max": 120})

    def test_no_built_in_screen(self):
        self.connector("card1-DP-1", edid(detailed(240)))
        self.connector("card1-eDP-1", b"")
        self.assertIsNone(panel.built_in_refresh(self.root))


class ExternalTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()

    def connector(self, name, data, status="connected"):
        os.makedirs(os.path.join(self.root, name))
        with open(os.path.join(self.root, name, "edid"), "wb") as f:
            f.write(data)
        with open(os.path.join(self.root, name, "status"), "w") as f:
            f.write(status + "\n")

    def test_the_connected_screen_that_is_not_built_in(self):
        self.connector("card1-eDP-1", edid(detailed(120)))
        self.connector("card1-HDMI-A-1", edid(detailed(60)))
        self.connector("card1-DP-1", edid(detailed(144)), status="disconnected")
        self.assertEqual(panel.external_refresh(self.root), {"min": None, "max": 60})

    def test_range_limits_are_not_a_rate_the_screen_can_show(self):
        # Ordinary 60 Hz monitors declare ranges such as 56-76 Hz.
        self.connector("card1-DP-1", edid(detailed(60), ranges(56, 76)))
        self.assertEqual(panel.external_refresh(self.root), {"min": None, "max": 60})

    def test_nothing_connected(self):
        self.connector("card1-eDP-1", edid(detailed(120)))
        self.assertIsNone(panel.external_refresh(self.root))


class RpcTest(unittest.IsolatedAsyncioTestCase):
    async def test_the_frontend_can_ask_about_an_external_screen(self):
        with mock.patch.object(panel, "external_refresh", return_value={"min": None, "max": 60}):
            self.assertEqual(await Plugin().get_panel_refresh(True), {"min": None, "max": 60})


    async def test_the_frontend_can_ask(self):
        with mock.patch.object(panel, "built_in_refresh", return_value={"min": 48, "max": 120}):
            self.assertEqual(await Plugin().get_panel_refresh(), {"min": 48, "max": 120})


if __name__ == "__main__":
    unittest.main()
