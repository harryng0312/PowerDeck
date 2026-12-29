"""migrate.sh, run against a throwaway homebrew tree with stub system tools."""

import json
import os
import pathlib
import subprocess
import tempfile
import unittest
import zipfile

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "migrate.sh"


class MigrateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = pathlib.Path(tmp.name)

        self.home = self.tmp / "home"
        self.plugin = self.home / "homebrew/plugins/PowerDeck"
        self.settings = self.home / "homebrew/settings/PowerDeck"
        (self.plugin).mkdir(parents=True)
        (self.plugin / "VERSION").write_text("1.0.92\n")
        (self.plugin / "old_only.py").write_text("old")
        (self.settings / "profiles").mkdir(parents=True)
        self.profile = self.settings / "profiles/00000000_ac.json"
        self.profile.write_text(json.dumps({"tdp": 25, "epp": "power"}))

        self.zip = self.tmp / "PowerDeck_ppt_fan.zip"
        with zipfile.ZipFile(self.zip, "w") as zf:
            zf.writestr("PowerDeck/plugin.json", '{"name": "PowerDeck"}')
            zf.writestr("PowerDeck/VERSION", "1.0.92_ppt\n")
            zf.writestr("PowerDeck/RyzenAdj/build/ryzenadj", "bin")

        self.calls = self.tmp / "systemctl.log"
        stubs = self.tmp / "stubs"
        stubs.mkdir()
        self._stub(stubs / "id", 'echo "${FAKE_UID:-0}"')
        self._stub(stubs / "systemctl", f'echo "$@" >> "{self.calls}"')
        self._stub(stubs / "chown", ":")
        self.env = dict(os.environ, PATH=f"{stubs}:{os.environ['PATH']}",
                        HOME=str(self.home), HOMEBREW=str(self.home / "homebrew"))
        self.env.pop("SUDO_USER", None)

    @staticmethod
    def _stub(path, body):
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)

    def run_script(self, *args, **env):
        return subprocess.run(["bash", str(SCRIPT), *args], env={**self.env, **env},
                              capture_output=True, text=True)

    def backup_dir(self):
        found = list(self.home.glob("powerdeck-backup-*"))
        self.assertEqual(len(found), 1, found)
        return found[0]

    def test_installs_over_old_version_and_backs_it_up(self):
        result = self.run_script(str(self.zip))

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.plugin / "VERSION").read_text(), "1.0.92_ppt\n")
        self.assertFalse((self.plugin / "old_only.py").exists())
        self.assertTrue(os.access(self.plugin / "RyzenAdj/build/ryzenadj", os.X_OK))
        self.assertEqual(json.loads(self.profile.read_text())["tdp"], 25)
        backup = self.backup_dir()
        self.assertEqual((backup / "plugin/VERSION").read_text(), "1.0.92\n")
        self.assertTrue((backup / "settings/profiles/00000000_ac.json").exists())
        # Left stopped on purpose: the reboot is what restores the BIOS limits.
        self.assertEqual(self.calls.read_text().split(), ["stop", "plugin_loader"])

    def test_reset_tdp_clears_saved_watts_only(self):
        result = self.run_script(str(self.zip), "--reset-tdp")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(self.profile.read_text()), {"tdp": None, "epp": "power"})
        saved = self.backup_dir() / "settings/profiles/00000000_ac.json"
        self.assertEqual(json.loads(saved.read_text())["tdp"], 25)

    def test_restore_brings_the_old_version_back(self):
        self.assertEqual(self.run_script(str(self.zip), "--reset-tdp").returncode, 0)

        result = self.run_script("--restore", str(self.backup_dir()))

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.plugin / "VERSION").read_text(), "1.0.92\n")
        self.assertTrue((self.plugin / "old_only.py").exists())
        self.assertEqual(json.loads(self.profile.read_text())["tdp"], 25)

    def test_bad_zip_changes_nothing(self):
        with zipfile.ZipFile(self.zip, "w") as zf:
            zf.writestr("PowerDeck/plugin.json", "{}")

        result = self.run_script(str(self.zip))

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((self.plugin / "VERSION").read_text(), "1.0.92\n")
        self.assertFalse(self.calls.exists())

    def test_restore_from_a_wrong_folder_changes_nothing(self):
        result = self.run_script("--restore", str(self.tmp / "nope"))

        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(self.plugin.exists())
        self.assertTrue(self.profile.exists())

    def test_refuses_without_root(self):
        result = self.run_script(str(self.zip), FAKE_UID="1000")

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((self.plugin / "VERSION").read_text(), "1.0.92\n")


if __name__ == "__main__":
    unittest.main()
