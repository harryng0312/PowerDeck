"""The local socket the Desktop Mode app talks to."""
from __future__ import annotations

import asyncio
import json
import os
import stat
import tempfile
import unittest
from unittest import mock

import tests.conftest  # noqa: F401
from tests.test_fan_control import FakeHwmon, controller

from powerdeck import desktop_socket
from powerdeck.plugin import Plugin
from powerdeck.state import PowerProfile


class SocketTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.hw = FakeHwmon(self, cpu=60)
        self.plugin = Plugin()
        self.plugin.fan = controller(self)
        self.plugin.current_profile_id = "00000000_ac"
        self.plugin.current_profile = PowerProfile()
        self.addCleanup(self.plugin.persistent.set, "fan_level", None)
        self.path = os.path.join(tempfile.mkdtemp(), "d.sock")
        self.server = await desktop_socket.serve(self.plugin, self.path, os.getuid(), os.getgid())
        self.addAsyncCleanup(desktop_socket.close, self.server, self.path)

    async def send(self, raw: bytes):
        reader, writer = await asyncio.open_unix_connection(self.path)
        writer.write(raw)
        await writer.drain()
        answer = await asyncio.wait_for(reader.read(), 5)
        writer.close()
        return json.loads(answer)

    async def call(self, method, *args):
        return await self.send(json.dumps({"method": method, "args": list(args)}).encode() + b"\n")

    async def test_only_the_owner_can_use_the_socket(self):
        mode = os.stat(self.path)
        self.assertTrue(stat.S_ISSOCK(mode.st_mode))
        self.assertEqual(stat.S_IMODE(mode.st_mode), 0o600)
        self.assertEqual(mode.st_uid, os.getuid())

    async def test_a_call_reaches_the_plugin(self):
        self.assertEqual(await self.call("set_fan_level", "cooling"), {"ok": True, "result": True})
        self.assertEqual(self.hw.percent(), 60)
        status = await self.call("get_fan_status")
        self.assertEqual(status["result"]["level"], "cooling")

    async def test_the_state_comes_through_whole(self):
        answer = await self.call("get_state")
        self.assertTrue(answer["ok"], answer)
        self.assertEqual(answer["result"]["current_profile_id"], "00000000_ac")

    async def test_nothing_outside_the_list_can_be_called(self):
        for name in ("install_staged_update", "stage_update", "update_plugin", "initialize",
                     "_unload", "__class__", "shutdown", "nope", None, 5):
            with mock.patch.object(Plugin, "_unload") as unload:
                answer = await self.call(name)
            self.assertFalse(answer["ok"], name)
            unload.assert_not_called()

    async def test_the_app_cannot_switch_the_profile(self):
        with mock.patch.object(self.plugin, "switch_active_profile") as switch:
            answer = await self.call("apply_settings", {"target_profile_id": "00000000_battery"})
            self.assertEqual(answer, {"ok": True, "result": True})
            await self.call("apply_settings", {"target_profile_id": "9_ac", "cpuCores": 8})
        switch.assert_not_called()
        self.assertEqual(self.plugin.current_profile_id, "00000000_ac")

    async def test_settings_are_applied_to_the_running_profile(self):
        self.plugin.current_profile_id = "1234_ac"
        with mock.patch.object(self.plugin, "_apply_field", return_value=True) as apply:
            await self.call("apply_settings", {"target_profile_id": "00000000_ac", "cpuCores": 6})
        apply.assert_called_once_with("cpuCores", 6)
        self.assertEqual(self.plugin.profile_store.load("1234_ac").cpuCores, 6)

    async def test_bad_requests_get_an_error_and_the_server_lives_on(self):
        for raw in (b"not json\n", b"[1]\n", b'{"method": "get_state", "args": 3}\n',
                    b'{"method": "set_fan_level"}\n', b"x" * 200_000 + b"\n"):
            try:
                answer = await self.send(raw)
            except (ConnectionError, json.JSONDecodeError):
                continue  # an oversized request may simply be dropped
            self.assertFalse(answer["ok"], raw[:40])
        self.assertTrue((await self.call("get_fan_status"))["ok"])

    async def test_closing_removes_the_socket(self):
        await desktop_socket.close(self.server, self.path)
        self.assertFalse(os.path.exists(self.path))

    async def test_a_socket_left_behind_is_replaced(self):
        self.server.close()
        again = await desktop_socket.serve(self.plugin, self.path, os.getuid(), os.getgid())
        self.addAsyncCleanup(desktop_socket.close, again, self.path)
        self.assertTrue((await self.call("get_fan_status"))["ok"])

    async def test_an_ordinary_file_is_not_overwritten(self):
        other = os.path.join(tempfile.mkdtemp(), "keep")
        with open(other, "w") as f:
            f.write("data")
        with self.assertRaises(OSError):
            await desktop_socket.serve(self.plugin, other, os.getuid(), os.getgid())
        with open(other) as f:
            self.assertEqual(f.read(), "data")


class PluginLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_the_plugin_opens_it_and_closes_it(self):
        FakeHwmon(self)
        path = os.path.join(tempfile.mkdtemp(), "d.sock")
        plugin = Plugin()
        plugin.fan = controller(self)
        plugin.DESKTOP_SOCKET = path
        me = __import__("pwd").getpwuid(os.getuid()).pw_name
        with mock.patch("decky_plugin.DECKY_USER", me, create=True), \
                mock.patch.object(Plugin, "_game_monitor"):
            await plugin._main()
            self.assertTrue(os.path.exists(path))
            await plugin._unload()
        self.assertFalse(os.path.exists(path))

    async def test_a_socket_failure_does_not_stop_the_plugin(self):
        FakeHwmon(self)
        plugin = Plugin()
        plugin.fan = controller(self)
        plugin.DESKTOP_SOCKET = "/nonexistent-dir/d.sock"
        me = __import__("pwd").getpwuid(os.getuid()).pw_name
        with mock.patch("decky_plugin.DECKY_USER", me, create=True), \
                mock.patch.object(Plugin, "_game_monitor"):
            await plugin._main()
            self.assertIsNotNone(plugin._game_monitor_thread)
            await plugin._unload()


if __name__ == "__main__":
    unittest.main()
