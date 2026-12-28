"""Self-update behaviour specific to the `_ppt` build.

The build carries a suffixed version and lives in its own fork, so the
updater has to ask that fork - asking upstream would offer to replace it.
"""

import json
import os
import pathlib
import stat
import tempfile
import unittest
import zipfile
from unittest import mock

from powerdeck import updates

ROOT = pathlib.Path(__file__).resolve().parent.parent


class _Response:
    def __init__(self, payload):
        self._payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return json.dumps(self._payload).encode("utf-8")


class UpdateSourceTests(unittest.TestCase):
    def test_checks_the_fork_not_upstream(self):
        asked = []

        def fake_urlopen(url, timeout=10):
            asked.append(url)
            return _Response({"tag_name": "v" + updates.current_version(), "assets": []})

        with mock.patch.object(updates, "_urlopen", fake_urlopen), \
             mock.patch.object(updates, "_write_last_check"):
            result = updates.check_for_updates()

        self.assertEqual(asked, ["https://api.github.com/repos/harryng0312/PowerDeck/releases/latest"])
        self.assertFalse(result["update_available"])


class VersionTests(unittest.TestCase):
    def test_every_version_file_carries_the_ppt_suffix(self):
        version = (ROOT / "VERSION").read_text().strip()
        self.assertRegex(version, r"^\d+\.\d+\.\d+_ppt$")
        for name in ("package.json", "plugin.json"):
            self.assertEqual(json.loads((ROOT / name).read_text())["version"], version, name)


class InstallStagedUpdateTests(unittest.TestCase):
    def test_bundled_ryzenadj_stays_executable(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugin_dir = os.path.join(tmp, "PowerDeck")
            binary = os.path.join(plugin_dir, "RyzenAdj", "build", "ryzenadj")
            os.makedirs(os.path.dirname(binary))
            with open(binary, "w") as f:
                f.write("old")
            os.chmod(binary, 0o755)

            staging = os.path.join(tmp, "staged")
            os.makedirs(staging)
            with zipfile.ZipFile(os.path.join(staging, "PowerDeck-x.zip"), "w") as zf:
                zf.writestr("PowerDeck/RyzenAdj/build/ryzenadj", "new")

            done = mock.Mock(returncode=0)
            with mock.patch.object(updates, "STAGING_DIR", staging), \
                 mock.patch.dict(os.environ, {"DECKY_PLUGIN_DIR": plugin_dir}), \
                 mock.patch.object(updates.subprocess, "run", return_value=done):
                result = updates.install_staged_update()

            self.assertEqual(result, {"success": True})
            with open(binary) as f:
                self.assertEqual(f.read(), "new")
            self.assertTrue(os.stat(binary).st_mode & stat.S_IXUSR)


if __name__ == "__main__":
    unittest.main()
