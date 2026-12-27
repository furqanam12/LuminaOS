#!/usr/bin/env python3
"""Focused regression checks for the installer and first-run feature update."""
import ast
import configparser
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import mock_open, patch

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "src/lib/lumina/api.py"
TREE = ast.parse(API.read_text(encoding="utf-8"), filename=str(API))
FUNCTIONS = {"session_user", "is_live_session", "first_run_status", "complete_first_run",
             "installed_boot_checks", "desktop_entry"}
SELECTED = [n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name in FUNCTIONS]


def load_api(setup_done):
    fake_pwd = types.SimpleNamespace(getpwuid=lambda uid: types.SimpleNamespace(pw_name="lumina"))
    ns = {"os": os, "shutil": shutil, "configparser": configparser, "pwd": fake_pwd,
          "socket": __import__("socket"), "time": __import__("time"), "HOME": str(Path.home()),
          "SETUP_DONE": str(setup_done), "sh": lambda *a, **k: "UTC"}
    exec(compile(ast.Module(body=SELECTED, type_ignores=[]), str(API), "exec"), ns)
    return ns


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="lumina-setup-")
        self.addCleanup(self.temp.cleanup)
        self.api = load_api(Path(self.temp.name) / "setup-complete")

    def test_desktop_entry_name_icon_and_exec(self):
        path = Path(self.temp.name) / "Install LuminaOS.desktop"
        path.write_text("[Desktop Entry]\nType=Application\nName=Install LuminaOS\nIcon=lumina-logo\nExec=lumina-install %f\n", encoding="utf-8")
        entry = self.api["desktop_entry"](str(path))
        self.assertEqual(entry, {"id": "Install LuminaOS.desktop", "name": "Install LuminaOS",
                                 "icon": "lumina-logo", "exec": "lumina-install"})

    def test_first_run_status_and_completion_marker(self):
        with patch("builtins.open", mock_open(read_data="luminaos\n")), patch("os.path.exists", return_value=False):
            status = self.api["first_run_status"]()
        self.assertEqual(status["live"], False)
        self.assertEqual(status["complete"], False)
        self.assertEqual(status["hostname"], "luminaos")
        self.assertEqual(status["timezone"], "UTC")
        self.assertTrue(self.api["complete_first_run"]()["ok"])
        self.assertTrue(Path(self.api["SETUP_DONE"]).exists())

    def test_installed_boot_checks_detect_good_and_missing_system(self):
        exists = lambda p: p != "/run/live/medium"
        with patch("os.path.exists", side_effect=exists), patch("os.path.isdir", return_value=True), \
             patch("os.access", return_value=True), patch("shutil.which", return_value="/usr/bin/calamares"), \
             patch("builtins.open", mock_open(read_data="menuentry 'LuminaOS (safe graphics)'")):
            result = self.api["installed_boot_checks"]()
        self.assertTrue(result["ok"], [c for c in result["checks"] if not c["ok"]])
        self.assertEqual(len(result["checks"]), 10)
        with patch("os.path.exists", return_value=False), patch("os.path.isdir", return_value=False), \
             patch("os.access", return_value=False), patch("shutil.which", return_value=None), \
             patch("builtins.open", side_effect=OSError("missing")):
            result = self.api["installed_boot_checks"]()
        self.assertFalse(result["ok"])
        self.assertTrue(any(c["name"] == "Safe-graphics recovery" and not c["ok"] for c in result["checks"]))


class SourceTests(unittest.TestCase):
    def read(self, rel):
        return (ROOT / rel).read_text(encoding="utf-8")

    def test_installer_launcher_is_branded_and_hides_generic_entries(self):
        desktop = configparser.RawConfigParser(strict=False)
        desktop.read(ROOT / "src/data/applications/lumina-install.desktop", encoding="utf-8")
        entry = desktop["Desktop Entry"]
        self.assertEqual(entry["Name"], "Install LuminaOS")
        self.assertEqual(entry["Exec"], "lumina-install")
        self.assertEqual(entry["Icon"], "lumina-logo")
        build = self.read("build.sh")
        self.assertIn("lumina-session lumina-install", build)
        self.assertIn("/usr/share/applications/calamares*.desktop", build)
        self.assertIn("NoDisplay=true", build)
        self.assertIn("Install\\ LuminaOS.desktop", build)
        live = self.read("system/usr/lib/live/config/2000-lumina")
        self.assertIn("/home/lumina/Desktop/calamares*.desktop", live)
        self.assertIn("Install\\ LuminaOS.desktop", live)

    def test_first_run_wiring(self):
        session = self.read("src/bin/lumina-session")
        self.assertIn("/run/live/medium", session)
        self.assertIn("lumina-app welcome", session)
        self.assertIn("lumina-app setup", session)
        self.assertIn("setup-complete", session)
        app = self.read("src/bin/lumina-app")
        self.assertIn('"setup": (860, 640)', app)
        self.assertIn('"setup": "LuminaOS Setup"', app)
        import ast as _ast
        singles = set()
        for _n in _ast.walk(_ast.parse(app)):
            if isinstance(_n, _ast.Assign) and any(isinstance(t, _ast.Name) and t.id == 'SINGLE' for t in _n.targets):
                try:
                    singles = set(_ast.literal_eval(_n.value))
                except ValueError:
                    pass
        self.assertTrue({"snip", "setup", "compat", "check"}.issubset(singles), singles)
        ctl = self.read("src/bin/lumina-ctl")
        self.assertIn("exec lumina-app", ctl)
        for cmd_name in ("welcome", "setup", "compat", "rescue", "updates"):
            self.assertIn(cmd_name, ctl)
        api_source = API.read_text(encoding="utf-8")
        for endpoint in ("/api/first-run/status", "/api/first-run/complete", "/api/system/check"):
            self.assertIn(endpoint, api_source)
        setup = self.read("src/ui/apps/setup.html")
        for marker in ("Current password", "Device name", "Time zone", "Performance", "System check"):
            self.assertIn(marker, setup)
        self.assertIn("L.app('store', ['--essentials'])", setup)
        self.assertNotIn("/api/auth", setup)
        self.assertIn("/api/password", setup)
        self.assertIn("{ old: $('#cur').value, new: $('#pw1').value }", setup)
        self.assertIn("changed.error || tr('setup.err_pw_change', 'The password could not be changed.')", setup)

    def test_installed_recovery_is_built_and_validated(self):
        grub = self.read("system/etc/grub.d/45_lumina_recovery")
        self.assertIn("menuentry 'LuminaOS (safe graphics)'", grub)
        self.assertIn("nomodeset", grub)
        self.assertIn("GRUB_DEVICE_UUID", grub)
        build = self.read("build.sh")
        self.assertIn("chmod 0755 /etc/grub.d/45_lumina_recovery", build)
        self.assertIn("update-grub", build)
        self.assertIn("safe graphics", self.read("iso-grub.cfg"))

    def test_grub_recovery_script_executes_under_dash(self):
        script = ROOT / "system/etc/grub.d/45_lumina_recovery"
        with tempfile.TemporaryDirectory(prefix="lumina-grub-") as tmp:
            boot = Path(tmp) / "boot"
            boot.mkdir()
            for k in ("6.12.0", "6.12.1", "6.12.2"):
                (boot / ("vmlinuz-" + k)).write_text("k", encoding="utf-8")
                (boot / ("initrd.img-" + k)).write_text("i", encoding="utf-8")
            (boot / "vmlinuz-6.13.0.old").write_text("old", encoding="utf-8")
            (boot / "initrd.img-6.13.0.old").write_text("old", encoding="utf-8")
            boot_arg = str(boot)
            if os.name == "nt" and shutil.which("cygpath"):
                boot_arg = subprocess.run(["cygpath", "-u", boot_arg], capture_output=True,
                                          text=True).stdout.strip() or boot_arg
            env = dict(os.environ, GRUB_DEVICE_UUID="1111-2222", LUMINA_BOOT_DIR=boot_arg)
            shell = shutil.which("dash") or shutil.which("sh")
            self.assertIsNotNone(shell)
            result = subprocess.run([shell, str(script)], capture_output=True, text=True, env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn("Bad substitution", result.stderr)
            out = result.stdout
            for entry in ("safe graphics", "minimal desktop / Rescue", "terminal Rescue", "previous kernel"):
                self.assertIn("menuentry 'LuminaOS (" + entry + ")'", out)
            # /boot is on the root filesystem here: GRUB paths must include /boot.
            self.assertIn("linux /boot/vmlinuz-6.12.2 root=UUID=1111-2222", out)
            self.assertIn("initrd /boot/initrd.img-6.12.2", out)
            self.assertIn("linux /boot/vmlinuz-6.12.1 root=UUID=1111-2222", out)
            self.assertIn("initrd /boot/initrd.img-6.12.1", out)
            self.assertNotIn("recordfail", out)
            self.assertNotIn("6.13.0", out)
            self.assertNotIn("//boot", out)
            self.assertNotRegex(script.read_text(encoding="utf-8"), r"\$\{[A-Za-z_]+/[^}]*\}")
            # Separate /boot partition: root is set to the boot filesystem, so
            # the kernel paths are relative to it.
            env2 = dict(env, GRUB_DEVICE="/dev/sda2", GRUB_DEVICE_BOOT="/dev/sda1",
                        GRUB_DEVICE_BOOT_UUID="3333-4444")
            result2 = subprocess.run([shell, str(script)], capture_output=True, text=True, env=env2)
            self.assertEqual(result2.returncode, 0, result2.stderr)
            out2 = result2.stdout
            self.assertIn("search --no-floppy --fs-uuid --set=root 3333-4444", out2)
            self.assertIn("linux /vmlinuz-6.12.2 root=UUID=1111-2222", out2)
            self.assertIn("initrd /initrd.img-6.12.2", out2)

    def test_live_hook_is_executable(self):
        hook = "system/usr/lib/live/config/2000-lumina"
        if (ROOT / ".git").exists() and shutil.which("git"):
            r = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-s", hook],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(r.stdout.startswith("100755 "),
                            "live-config executes hooks directly; " + hook + " must be executable in git: " + r.stdout.strip())
        elif os.name != "nt":
            self.assertTrue(os.access(ROOT / hook, os.X_OK))

    def test_shell_syntax(self):
        scripts = [ROOT / "build.sh", ROOT / "src/bin/lumina-install", ROOT / "src/bin/lumina-ctl",
                   ROOT / "src/bin/lumina-session", ROOT / "src/bin/lumina-android",
                   ROOT / "src/libexec/lumina-pkg", ROOT / "system/usr/lib/live/config/2000-lumina",
                   ROOT / "system/etc/grub.d/45_lumina_recovery"]
        build = self.read("build.sh")
        self.assertIn("lumina-android", build)
        self.assertIn("systemctl enable cups bluetooth", build)
        for path in scripts:
            shell = "bash" if path.name == "build.sh" else "sh"
            result = subprocess.run([shell, "-n", str(path)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, f"{path}: {result.stderr}")

    def test_inline_setup_javascript_syntax(self):
        node = shutil.which("node")
        self.assertIsNotNone(node, "node is required for inline JavaScript validation")
        html = self.read("src/ui/apps/setup.html")
        blocks = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)</script>", html)
        self.assertTrue(blocks)
        for block in blocks:
            result = subprocess.run([node, "--check"], input=block, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
