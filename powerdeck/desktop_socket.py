"""Local socket for the Desktop Mode app.

The plugin stays the only thing that touches the hardware; the app sends it
the same calls the Quick Access panel makes. A Unix socket owned by the
desktop user, not a network port, so only that user can reach it.

One request per connection, each a line of JSON:
    {"method": "get_state", "args": []}
    {"ok": true, "result": ...}  or  {"ok": false, "error": "..."}
"""

from __future__ import annotations

import asyncio
import json
import os
import socket
import stat
from typing import Any

import decky_plugin

SOCKET_PATH = "/run/powerdeck-desktop.sock"
# Everything the app needs, and nothing that installs or updates code.
METHODS = frozenset((
    "apply_settings",
    "get_ac_power_status",
    "get_fan_status",
    "get_state",
    "set_battery_charge_limit",
    "set_fan_curve",
    "set_fan_level",
    "set_per_game_profiles_enabled",
    "set_power_source_view",
    "set_tdp_range",
))
READ_TIMEOUT_S = 10


async def _call(plugin: Any, method: Any, args: Any) -> Any:
    if not isinstance(method, str) or method not in METHODS:
        raise ValueError(f"unknown method {method!r}")
    if not isinstance(args, list):
        raise ValueError("args must be a list")
    if method == "apply_settings" and args and isinstance(args[0], dict):
        # The app cannot see which game is running, so the choice of profile
        # stays with the plugin's own monitor.
        partial = {k: v for k, v in args[0].items() if k != "target_profile_id"}
        if not partial:
            return True
        args = [partial]
    return await getattr(plugin, method)(*args)


async def serve(plugin: Any, path: str, uid: int, gid: int) -> asyncio.AbstractServer:
    """Listen on `path` for the user `uid`. Raises OSError if it cannot."""

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            line = await asyncio.wait_for(reader.readline(), READ_TIMEOUT_S)
            try:
                request = json.loads(line)
                result = await _call(plugin, request.get("method"), request.get("args"))
                answer = json.dumps({"ok": True, "result": result})
            except Exception as exc:
                decky_plugin.logger.warning(f"Desktop app request failed: {exc}")
                answer = json.dumps({"ok": False, "error": str(exc)})
            writer.write(answer.encode() + b"\n")
            await writer.drain()
        except (asyncio.TimeoutError, ValueError, OSError):
            pass  # a client that sends nothing, too much, or goes away
        finally:
            writer.close()

    # A socket left by a run that was killed; anything else is not ours.
    if os.path.exists(path) and stat.S_ISSOCK(os.stat(path).st_mode):
        os.unlink(path)
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.bind(path)
        # Set before listening, so nobody else can get in first.
        os.chmod(path, 0o600)
        os.chown(path, uid, gid)
        return await asyncio.start_unix_server(handle, sock=sock)
    except OSError:
        sock.close()
        raise


async def close(server: asyncio.AbstractServer, path: str) -> None:
    server.close()
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
