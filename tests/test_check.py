"""check.sh: can this machine run PowerDeck's TDP control?"""

import os
import pathlib
import subprocess
import tempfile
import unittest
import zipfile

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "check.sh"

WORKING = """#!/bin/sh
echo '| STAPM LIMIT         |    45.000 | stapm-limit        |'
echo '| PPT LIMIT FAST      |    55.000 | fast-limit         |'
echo '| PPT LIMIT SLOW      |    50.000 | slow-limit         |'
"""
BLOCKED = """#!/bin/sh
echo 'Unable to get os_access Obj, check permission' >&2
exit 255
"""


class CheckTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = pathlib.Path(tmp.name)
        self.binary = self.tmp / "homebrew/plugins/PowerDeck/RyzenAdj/build/ryzenadj"
        self.secure_boot = self.tmp / "SecureBoot"
        self.set_secure_boot(False)

        stubs = self.tmp / "stubs"
        stubs.mkdir()
        self._exe(stubs / "id", '#!/bin/sh\necho "${FAKE_UID:-0}"\n')
        self._exe(stubs / "systemctl", '#!/bin/sh\nprintf "%s" "${FAKE_HHD:-}"\n')
        self._exe(stubs / "rpm-ostree", "#!/bin/sh\n:\n")
        self.env = dict(os.environ, PATH=f"{stubs}:{os.environ['PATH']}",
                        HOME=str(self.tmp), HOMEBREW=str(self.tmp / "homebrew"),
                        SECUREBOOT_VAR=str(self.secure_boot))
        self.env.pop("SUDO_USER", None)

    @staticmethod
    def _exe(path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(0o755)

    def set_secure_boot(self, enabled):
        self.secure_boot.write_bytes(b"\x06\x00\x00\x00" + (b"\x01" if enabled else b"\x00"))

    def run_script(self, *args, **env):
        return subprocess.run(["bash", str(SCRIPT), *args], env={**self.env, **env},
                              capture_output=True, text=True)

    def test_healthy_machine_passes_and_shows_the_limits(self):
        self._exe(self.binary, WORKING)

        result = self.run_script()

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for watts in ("45.000", "55.000", "50.000"):
            self.assertIn(watts, result.stdout)
        self.assertNotIn("FAIL", result.stdout)
        self.assertNotIn("WARN", result.stdout)

    def test_secure_boot_fails(self):
        self._exe(self.binary, WORKING)
        self.set_secure_boot(True)

        result = self.run_script()

        self.assertEqual(result.returncode, 1)
        self.assertIn("FAIL  Secure Boot is on", result.stdout)

    def test_blocked_memory_access_suggests_the_kernel_argument(self):
        self._exe(self.binary, BLOCKED)

        result = self.run_script()

        self.assertEqual(result.returncode, 1)
        self.assertIn("FAIL  ryzenadj cannot read the chip", result.stdout)
        self.assertIn("check permission", result.stdout)
        self.assertIn("rpm-ostree kargs --append-if-missing=iomem=relaxed", result.stdout)

    def test_running_handheld_daemon_warns_but_passes(self):
        self._exe(self.binary, WORKING)

        result = self.run_script(FAKE_HHD="hhd@deck.service loaded active running hhd")

        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("WARN  Handheld Daemon is running", result.stdout)

    def test_uses_ryzenadj_from_the_zip_before_install(self):
        archive = self.tmp / "PowerDeck_1.0.96_EX.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("PowerDeck/RyzenAdj/build/ryzenadj", WORKING)

        result = self.run_script(str(archive))

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("45.000", result.stdout)
        self.assertFalse(self.binary.exists())

    def test_finds_the_newest_zip_next_to_the_script(self):
        script = self.tmp / "downloads" / "check.sh"
        self._exe(script, SCRIPT.read_text())
        for version, chip in (("1.0.99_EX", BLOCKED), ("1.0.100_EX", WORKING)):
            with zipfile.ZipFile(script.parent / f"PowerDeck_{version}.zip", "w") as zf:
                zf.writestr("PowerDeck/RyzenAdj/build/ryzenadj", chip)

        result = subprocess.run(["bash", str(script)], env=self.env,
                                capture_output=True, text=True)

        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_no_ryzenadj_anywhere_fails(self):
        result = self.run_script()

        self.assertEqual(result.returncode, 1)
        self.assertIn("FAIL  ryzenadj not found", result.stdout)

    def test_refuses_without_root(self):
        self._exe(self.binary, WORKING)

        result = self.run_script(FAKE_UID="1000")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("sudo", result.stderr)


if __name__ == "__main__":
    unittest.main()
