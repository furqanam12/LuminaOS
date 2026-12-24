#!/usr/bin/env python3
"""Static + live checks for LuminaOS systemd units and drop-ins.

Runs everywhere (pure stdlib).  The `systemd-analyze verify` test only runs
on a Linux host that is actually running systemd and has the referenced
helpers installed; elsewhere it skips cleanly.
"""
import configparser
import os
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UNITS = ROOT / "system/etc/systemd/system"


def read(path):
    return Path(path).read_text(encoding="utf-8")


def unit_value(text, key):
    """Value of key in the [Unit] section, ignoring comments."""
    section = None
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s.startswith(";"):
            continue
        if s.startswith("[") and s.endswith("]"):
            section = s[1:-1]
            continue
        if section == "Unit" and s.startswith(key + "="):
            return s[len(key) + 1:]
    return None


class SystemdUnitTests(unittest.TestCase):
    def test_user_sessions_override_drops_network_ordering(self):
        text = read(UNITS / "systemd-user-sessions.service")
        after = unit_value(text, "After") or ""
        self.assertNotIn("network.target", after)
        self.assertIn("nss-user-lookup.target", after)
        self.assertIn("remote-fs.target", after)

    def test_ssh_override_drops_network_ordering(self):
        text = read(UNITS / "ssh.service")
        after = unit_value(text, "After") or ""
        self.assertNotIn("network.target", after)
        self.assertIn("nss-user-lookup.target", after)

    def test_lightdm_dropin_resets_after_and_keeps_required_ordering(self):
        dropin = UNITS / "lightdm.service.d/10-lumina-boot.conf"
        self.assertTrue(dropin.is_file(), "lightdm drop-in missing")
        text = read(dropin)
        self.assertIn("After=\n", text.replace("\r\n", "\n"), "drop-in must reset inherited After=")
        lines = [l.strip() for l in text.splitlines() if l.strip().startswith("After=")]
        self.assertGreaterEqual(len(lines), 2)
        merged = " ".join(lines)
        self.assertNotIn("network.target", merged)
        self.assertNotIn("network-online.target", merged)
        for needed in ("systemd-user-sessions.service", "plymouth-quit.service",
                       "lumina-autologin.service", "dbus.socket"):
            self.assertIn(needed, lines[-1], "lightdm must stay ordered after " + needed)

    def test_autologin_runs_before_lightdm(self):
        text = read(UNITS / "lumina-autologin.service")
        self.assertIn("Before=lightdm.service", text)
        self.assertIn("After=local-fs.target systemd-user-sessions.service", text)
        self.assertIn("ExecStart=/usr/libexec/lumina/lumina-autologin", text)

    def test_swap_setup_unit_is_first_boot_oneshot_after_desktop(self):
        text = read(UNITS / "lumina-swap-setup.service")
        self.assertIn("Type=oneshot", text)
        self.assertIn("ExecStart=/usr/libexec/lumina/lumina-swap-setup", text)
        self.assertIn("ConditionPathExists=!/etc/lumina/swap-setup-done", text)
        self.assertIn("ConditionPathExists=!/run/live/medium", text)
        self.assertIn("After=graphical.target", text)
        self.assertIn("WantedBy=graphical.target", text)
        helper = ROOT / "system/usr/libexec/lumina/lumina-swap-setup"
        self.assertTrue(helper.is_file())
        self.assertIn("lumina-swap-setup", read(ROOT / "build.sh"))

    def test_all_unit_files_parse(self):
        files = list(UNITS.glob("*.service")) + list(UNITS.glob("*.service.d/*.conf"))
        self.assertGreaterEqual(len(files), 5)
        for f in files:
            cp = configparser.RawConfigParser(strict=False)
            cp.optionxform = str
            cp.read(f, encoding="utf-8")
            self.assertTrue(cp.sections(), "no sections in " + str(f))

    @unittest.skipUnless(shutil.which("systemd-analyze") and os.path.isdir("/run/systemd/system")
                         and os.path.isfile("/usr/libexec/lumina/lumina-autologin"),
                         "systemd-analyze / installed LuminaOS units not available on this host")
    def test_systemd_analyze_verify(self):
        files = [str(UNITS / "lumina-autologin.service"),
                 str(UNITS / "lumina-swap-setup.service"),
                 str(UNITS / "ssh.service"),
                 str(UNITS / "systemd-user-sessions.service")]
        r = subprocess.run(["systemd-analyze", "verify"] + files, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        if os.path.isfile("/etc/systemd/system/lightdm.service.d/10-lumina-boot.conf"):
            r = subprocess.run(["systemd-analyze", "verify", "lightdm.service"], capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
