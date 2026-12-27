#!/usr/bin/env python3
"""Focused checks for the 1.4 accessibility/command and 1.5 productivity updates."""
import ast
import importlib.util
import configparser
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import zipfile
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "src/lib/lumina/api.py"
TREE = ast.parse(API.read_text(encoding="utf-8"), filename=str(API))
FUNCTIONS = {"in_quiet_hours", "notify", "copy_paths", "archive_extract", "archive_create",
             "file_permissions", "set_file_permissions", "trash_restore",
             "snapshots_info", "system_check", "compat_info", "audio_outputs",
             "first_run_status", "complete_first_run", "hibernate_capability", "find_bin"}
SELECTED = [n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name in FUNCTIONS]


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="lumina-features-")
        self.addCleanup(self.temp.cleanup)
        ns = {"os": os, "time": time, "shutil": shutil, "re": re,
              "zipfile": __import__("zipfile"), "tarfile": __import__("tarfile"),
              "urllib": __import__("urllib.parse", fromlist=["parse"]) and __import__("urllib"),
              "pwd": types.SimpleNamespace(getpwuid=lambda uid: types.SimpleNamespace(pw_name="lumina")),
              "uuid": types.SimpleNamespace(uuid4=lambda: types.SimpleNamespace(hex="abcdef123456")),
              "HOME": self.temp.name, "NOTIF_FILE": str(Path(self.temp.name) / "notifications.json"),
              "HUB": types.SimpleNamespace(emit=lambda *a, **k: None),
              "_notif_lock": __import__("threading").Lock(),
              "_notifs": [],
              "read_json": lambda p, d: d, "write_json": lambda p, v: None,
              "get_settings": lambda: {}, "sh": lambda *a, **k: "", "sh_rc": lambda *a, **k: (0, ""),
              "safe_path": lambda p: os.path.abspath(os.path.expanduser(p)),
              "SNAPSHOT_DIR": str(Path(self.temp.name) / "missing-snapshots"),
              "installed_boot_checks": lambda: {"ok": True, "checks": [{"name": "Boot", "ok": True}]},
              "is_live_session": lambda: False, "session_user": lambda: "lumina",
              "SETUP_DONE": str(Path(self.temp.name) / "setup-done"),
              "DEFAULTS": {}, "SYSTEM_BIN_DIRS": (), "ufw_enabled": lambda: False}
        exec(compile(ast.Module(body=SELECTED, type_ignores=[]), str(API), "exec"), ns)
        self.api = ns

    def test_quiet_hours(self):
        def at(hour, minute=0):
            return time.struct_time((2026, 12, 24, hour, minute, 0, 3, 358, -1))
        settings = {"quietStart": "22:00", "quietEnd": "06:00"}
        self.api["time"] = types.SimpleNamespace(localtime=lambda: at(23, 30))
        self.assertTrue(self.api["in_quiet_hours"](settings))
        self.api["time"] = types.SimpleNamespace(localtime=lambda: at(5, 59))
        self.assertTrue(self.api["in_quiet_hours"](settings))
        self.api["time"] = types.SimpleNamespace(localtime=lambda: at(6, 0))
        self.assertTrue(self.api["in_quiet_hours"](settings))
        self.api["time"] = types.SimpleNamespace(localtime=lambda: at(6, 1))
        self.assertFalse(self.api["in_quiet_hours"](settings))
        self.api["time"] = types.SimpleNamespace(localtime=lambda: at(12, 0))
        self.assertFalse(self.api["in_quiet_hours"](settings))
        self.assertFalse(self.api["in_quiet_hours"]({}))
        self.api["time"] = types.SimpleNamespace(localtime=lambda: at(14, 0))
        self.assertTrue(self.api["in_quiet_hours"]({"quietStart": "13:00", "quietEnd": "15:00"}))
        self.api["time"] = types.SimpleNamespace(localtime=lambda: at(15, 30))
        self.assertFalse(self.api["in_quiet_hours"]({"quietStart": "13:00", "quietEnd": "15:00"}))

    def test_notify_actions_and_rules(self):
        settings = {"notificationRules": {"Demo": "silent"}}
        self.api["get_settings"] = lambda: settings
        n = self.api["notify"]("Title", "Body", "", "Demo", ["open", "Open"])
        self.assertTrue(n["silent"])
        self.assertEqual(n["actions"], [{"id": "open", "label": "Open"}])
        settings["notificationRules"]["Demo"] = "off"
        suppressed = self.api["notify"]("Title", "", "", "Demo")
        self.assertTrue(suppressed.get("suppressed"))

    def test_notify_survives_disk_full_and_non_list_store(self):
        self.api["get_settings"] = lambda: {}
        def boom(path, value):
            raise OSError("disk full")
        self.api["write_json"] = boom
        n = self.api["notify"]("Title", "Body")
        self.assertEqual(n["title"], "Title")
        self.api["_notifs"] = {"not": "a list"}
        n2 = self.api["notify"]("Second", "Body")
        self.assertEqual(n2["title"], "Second")
        self.assertIsInstance(self.api["_notifs"], list)
        self.assertEqual(self.api["_notifs"][0]["title"], "Second")

    def test_copy_conflict_policies(self):
        src = Path(self.temp.name) / "source.txt"; src.write_text("new")
        dest = Path(self.temp.name) / "out"; dest.mkdir()
        (dest / "source.txt").write_text("old")
        out = self.api["copy_paths"]([str(src)], str(dest), conflict="skip")
        self.assertEqual(out, [])
        self.assertEqual((dest / "source.txt").read_text(), "old")
        out = self.api["copy_paths"]([str(src)], str(dest), conflict="replace")
        self.assertEqual((dest / "source.txt").read_text(), "new")
        out = self.api["copy_paths"]([str(src)], str(dest), conflict="rename")
        self.assertIn("source (2).txt", str(out[0]))

    def test_archive_and_permissions_roundtrip(self):
        src = Path(self.temp.name) / "a.txt"; src.write_text("hello")
        zip_path = self.api["archive_create"]([str(src)], self.temp.name, "bundle")
        self.assertTrue(zip_path.endswith("bundle.zip"))
        out = Path(self.temp.name) / "out"; out.mkdir()
        self.assertTrue(self.api["archive_extract"](zip_path, str(out)))
        self.assertEqual((out / "a.txt").read_text(), "hello")
        info = self.api["set_file_permissions"](str(src), "700")
        if sys.platform.startswith("win"):
            self.assertEqual(info["octal"], "%03o" % (os.stat(src).st_mode & 0o777))
        else:
            self.assertEqual(info["octal"], "700")
            self.assertEqual(os.stat(src).st_mode & 0o777, 0o700)

    def test_snapshot_status_lists_only_directories(self):
        snap = Path(self.temp.name) / "snapshots"; snap.mkdir()
        (snap / "20260101-120000").mkdir()
        (snap / "20260102-120000").mkdir()
        (snap / "not-a-snapshot").write_text("ignore")
        self.api["SNAPSHOT_DIR"] = str(snap)
        self.api["sh"] = lambda *a, **k: "btrfs\n"
        self.api["sh_rc"] = lambda *a, **k: (0, "")
        self.api["shutil"] = types.SimpleNamespace(which=lambda name: "/usr/bin/" + name)
        info = self.api["snapshots_info"]()
        self.assertTrue(info["supported"])
        self.assertEqual(info["filesystem"], "btrfs")
        self.assertEqual([x["name"] for x in info["items"]], ["20260102-120000", "20260101-120000"])
        self.api["sh"] = lambda *a, **k: "ext4\n"
        self.assertFalse(self.api["snapshots_info"]()["supported"])

    def test_system_check_groups_and_compat_info(self):
        self.api["shutil"] = types.SimpleNamespace(which=lambda name: "/usr/bin/" + name if name in ("firefox-esr", "vlc", "wine") else None)
        self.api["sh"] = lambda *a, **k: "wine-10.0\n" if a and a[0] == "wine" else ""
        info = self.api["compat_info"]()
        self.assertTrue(info["wine"])
        self.assertIn("sessionType", info)
        res = self.api["system_check"]()
        self.assertIn("checks", res)
        cats = res["categories"]
        for c in ("System", "Work", "Media", "Compatibility", "Hardware", "Security"):
            self.assertIn(c, cats)
        by = {x["name"]: x for x in res["checks"]}
        self.assertTrue(by["Web browser"]["ok"])
        self.assertTrue(by["Video & music player"]["ok"])
        self.assertFalse(by["Office suite (Writer, Calc, Impress)"]["ok"])
        self.assertTrue(by["Office suite (Writer, Calc, Impress)"]["hint"])
        self.assertEqual(len({x["name"] for x in res["checks"]}), len(res["checks"]))

    def test_find_bin_falls_back_to_system_dirs(self):
        with tempfile.TemporaryDirectory(prefix="lumina-bin-") as tmp:
            p = os.path.join(tmp, "ufw")
            with open(p, "w") as f:
                f.write("#!/bin/sh\n")
            os.chmod(p, 0o755)
            self.api["SYSTEM_BIN_DIRS"] = (tmp,)
            self.api["shutil"] = types.SimpleNamespace(which=lambda name: None)
            self.assertEqual(self.api["find_bin"]("ufw"), p)
            self.assertIsNone(self.api["find_bin"]("missing-tool"))
            self.api["shutil"] = types.SimpleNamespace(which=lambda name: "/custom/" + name if name == "ufw" else None)
            self.assertEqual(self.api["find_bin"]("ufw"), "/custom/ufw")

    def test_system_check_firewall_reports_enabled_inactive_and_missing(self):
        self.api["shutil"] = types.SimpleNamespace(which=lambda name: "/usr/sbin/ufw" if name == "ufw" else None)
        self.api["ufw_enabled"] = lambda: True
        res = self.api["system_check"]()
        fw = {c["name"]: c for c in res["checks"]}["Firewall (UFW)"]
        self.assertTrue(fw["ok"])
        self.assertEqual(fw["detail"], "Enabled")
        self.assertEqual(fw["hint"], "")
        self.api["ufw_enabled"] = lambda: False
        res = self.api["system_check"]()
        fw = {c["name"]: c for c in res["checks"]}["Firewall (UFW)"]
        self.assertFalse(fw["ok"])
        self.assertEqual(fw["detail"], "Installed (inactive)")
        self.assertIn("Settings > Security", fw["hint"])
        self.api["shutil"] = types.SimpleNamespace(which=lambda name: None)
        res = self.api["system_check"]()
        fw = {c["name"]: c for c in res["checks"]}["Firewall (UFW)"]
        self.assertFalse(fw["ok"])
        self.assertEqual(fw["detail"], "Not installed")
        self.assertIn("sudo apt install ufw", fw["hint"])
        self.assertNotIn("Store", fw["hint"])

    def test_audio_outputs_parses_pactl(self):
        self.api["shutil"] = types.SimpleNamespace(which=lambda name: "/usr/bin/" + name if name == "pactl" else None)
        def fake_sh(argv, *a, **k):
            if argv[:3] == ["pactl", "get-default-sink"]:
                return "alsa_output.pci-0000_00_1f"
            if argv[:3] == ["pactl", "list", "short"]:
                return "50\talsa_output.pci-0000_00_1f\tRUNNING\talsa_output\n51\talsa_output.hdmi\tSUSPENDED\talsa_output\n"
            return ""
        self.api["sh"] = fake_sh
        outs = self.api["audio_outputs"]()
        self.assertEqual(len(outs), 2)
        self.assertTrue(outs[0]["default"])
        self.assertFalse(outs[1]["default"])

    def test_readiness_and_compat_helpers(self):
        """system_check() reports grouped readiness and compat_info() reports installed layers."""
        self.api["shutil"] = types.SimpleNamespace(which=lambda name: None)
        self.api["sh"] = lambda *a, **k: ""
        info = self.api["compat_info"]()
        for key in ("apt", "wine", "wineVersion", "winePrefix", "flatpak", "waydroid", "binder",
                    "sessionType", "kali", "kaliTools"):
            self.assertIn(key, info)
        self.assertFalse(info["wine"])
        self.assertFalse(info["flatpak"])
        self.assertFalse(info["apt"])
        res = self.api["system_check"]()
        self.assertTrue(res["checks"])
        self.assertIn("System", res["categories"])
        self.assertIn("Security", res["categories"])
        names = [c["name"] for c in res["checks"]]
        self.assertEqual(len(names), len(set(names)))
        by = {c["name"]: c for c in res["checks"]}
        self.assertFalse(by["Windows programs (Wine)"]["ok"])
        self.assertTrue(by["Windows programs (Wine)"]["hint"])

    def test_compat_info_binder_and_android_readiness(self):
        """Binder needs binderfs or all three device nodes; Android is Ready only with image."""
        self.api["shutil"] = types.SimpleNamespace(
            which=lambda name: "/usr/bin/" + name if name in ("waydroid", "weston") else None)
        self.api["sh"] = lambda *a, **k: ""
        fake_os = types.SimpleNamespace(
            path=types.SimpleNamespace(
                exists=lambda p: p in ("/dev/binder", "/dev/vndbinder", "/dev/hwbinder",
                                       "/var/lib/waydroid/waydroid.cfg"),
                isdir=lambda p: p in ("/var/lib/waydroid/rootfs",),
                join=os.path.join),
            environ={})
        self.api["os"] = fake_os
        info = self.api["compat_info"]()
        self.assertTrue(info["binder"])
        self.assertFalse(info["binderfs"])
        self.assertEqual(info["binderDevices"], ["binder", "vndbinder", "hwbinder"])
        self.assertTrue(info["waydroid"])
        self.assertTrue(info["waydroidImage"])
        self.assertEqual(info["androidProfile"], "default")
        profiles = {p["id"]: p for p in info["androidProfiles"]}
        self.assertIn("s25ultra", profiles)
        self.assertIn("Samsung Galaxy S25 Ultra", profiles["s25ultra"]["name"])
        self.assertNotIn("iphone18promax", profiles)
        # A saved phone profile is reported back; unknown values fall back to default.
        self.api["get_settings"] = lambda: {"androidProfile": "s25ultra"}
        self.assertEqual(self.api["compat_info"]()["androidProfile"], "s25ultra")
        self.api["get_settings"] = lambda: {"androidProfile": "bogus"}
        self.assertEqual(self.api["compat_info"]()["androidProfile"], "default")
        self.api["get_settings"] = lambda: {}
        by = {c["name"]: c for c in self.api["system_check"]()["checks"]}
        self.assertTrue(by["Android apps (Waydroid)"]["ok"])
        self.assertEqual(by["Android apps (Waydroid)"]["detail"], "Ready")
        # Only /dev/binder (module loaded without vndbinder/hwbinder) is not enough.
        fake_os.path.exists = lambda p: p in ("/dev/binder", "/var/lib/waydroid/waydroid.cfg")
        info2 = self.api["compat_info"]()
        self.assertFalse(info2["binder"])
        self.assertEqual(info2["binderDevices"], ["binder"])
        # binderfs in /proc/filesystems is enough even before the device nodes exist.
        self.api["sh"] = lambda *a, **k: "nodev\tbinder\n"
        fake_os.path.exists = lambda p: False
        info3 = self.api["compat_info"]()
        self.assertTrue(info3["binder"])
        self.assertTrue(info3["binderfs"])
        # Waydroid + binder without the Android image is not Ready.
        self.api["sh"] = lambda *a, **k: ""
        fake_os.path.exists = lambda p: p in ("/dev/binder", "/dev/vndbinder", "/dev/hwbinder")
        by2 = {c["name"]: c for c in self.api["system_check"]()["checks"]}
        self.assertFalse(by2["Android apps (Waydroid)"]["ok"])
        self.assertEqual(by2["Android apps (Waydroid)"]["detail"], "Android image not downloaded")

    def test_hibernate_capability_requires_disk_state_and_swap(self):
        with tempfile.TemporaryDirectory(prefix="lumina-hib-") as tmp:
            state = os.path.join(tmp, "state")
            swaps = os.path.join(tmp, "swaps")
            resume = os.path.join(tmp, "resume")
            meminfo = os.path.join(tmp, "meminfo")
            def write(path, text):
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
            write(state, "freeze mem disk\n")
            write(swaps, "Filename\tType\tSize\tUsed\tPriority\n")
            write(resume, "0:0\n")
            write(meminfo, "MemTotal:       1048576 kB\n")
            ok, reason = self.api["hibernate_capability"](state, swaps, resume, meminfo)
            self.assertFalse(ok)
            self.assertIn("swap area", reason)
            write(swaps, "Filename\tType\tSize\tUsed\tPriority\n/swapfile file 2097148 0 -2\n")
            ok, reason = self.api["hibernate_capability"](state, swaps, resume, meminfo)
            self.assertTrue(ok)
            self.assertEqual(reason, "")
            # Swap smaller than RAM must not offer hibernation.
            write(meminfo, "MemTotal:       8388608 kB\n")
            ok, reason = self.api["hibernate_capability"](state, swaps, resume, meminfo)
            self.assertFalse(ok)
            self.assertIn("at least as large as RAM", reason)
            write(meminfo, "MemTotal:       1048576 kB\n")
            write(swaps, "Filename\tType\tSize\tUsed\tPriority\n")
            write(resume, "8:1\n")
            self.assertTrue(self.api["hibernate_capability"](state, swaps, resume, meminfo)[0])
            write(state, "freeze mem\n")
            write(resume, "0:0\n")
            self.assertFalse(self.api["hibernate_capability"](state, swaps, resume, meminfo)[0])


class SourceTests(unittest.TestCase):
    def read(self, rel):
        return (ROOT / rel).read_text(encoding="utf-8")

    def test_accessibility_settings_and_css(self):
        api = API.read_text(encoding="utf-8")
        for key in ('"uiScale": 100', '"highContrast": False', '"strongFocus": False'):
            self.assertIn(key, api)
        js = self.read("src/ui/js/lumina.js")
        for marker in ("high-contrast", "strong-focus", "--ui-scale", "initKeyboardNav"):
            self.assertIn(marker, js)
        css = self.read("src/ui/css/lumina.css")
        self.assertIn(".high-contrast", css)
        self.assertIn(".strong-focus :focus", css)
        settings = self.read("src/ui/apps/settings.html")
        self.assertIn("async accessibility(pg)", settings)
        self.assertIn("accessibility: 'accessibility'", settings)

    def test_command_palette(self):
        overlay = self.read("src/ui/overlay.html")
        for marker in ('id="command"', "'command', 'menu'", 'function renderCommands', 'function commandNav',
                       "['start', 'cc', 'notifications', 'search', 'command', 'launchpad'", "performance', 'bolt'"):
            self.assertIn(marker, overlay)
        shortcuts = self.read("system/etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfce4-keyboard-shortcuts.xml")
        import xml.etree.ElementTree as ET
        root = ET.fromstring(shortcuts)
        props = {p.get("name"): p.get("value") for p in root.iter("property") if p.get("name")}
        self.assertEqual(props.get("<Primary>k"), "lumina-ctl command")
        self.assertEqual(props.get("<Primary><Alt>t"), "lumina-ctl terminal")
        self.assertIn('\\"cmd\\":\\"$cmd\\"', self.read("src/bin/lumina-ctl"))

    def test_files_features(self):
        files = self.read("src/ui/apps/files.html")
        for marker in ("undoStack", "redoStack", "toggleSplit", 'id="splitpane"', "/api/fs/archive/create",
                       "editPermissions", "body.conflict", "editAddress", "k === 'l'"):
            self.assertIn(marker, files)
        api = API.read_text(encoding="utf-8")
        for marker in ("def copy_paths(paths, dest, move=False, conflict=", "def archive_extract",
                       "def archive_create", "def file_permissions", "def set_file_permissions",
                       "def trash_restore", "/api/fs/restore"):
            self.assertIn(marker, api)

    def test_wallpaper_picker_applies_to_the_desktop(self):
        """Background picker: bundled and own pictures both reach the desktop."""
        settings = self.read("src/ui/apps/settings.html")
        self.assertIn("await L.wallpaper(t.dataset.n)", settings)
        self.assertIn("await L.wallpaper(p)", settings)
        js = self.read("src/ui/js/lumina.js")
        for marker in ("async wallpaper(target)", "const isPath", "/api/wallpaper/upload",
                       "const home = ((this.sys"):
            self.assertIn(marker, js)
        api = API.read_text(encoding="utf-8")
        for marker in ("def wallpaper_file", "/api/wallpaper/preview",
                       'wallpaper_file(changed["wallpaper"])',
                       "That picture could not be found",
                       '"/api/wallpaper/preview",'):
            self.assertIn(marker, api)
        self.assertIn("icon: '/ui/img/apps/disks.svg'", self.read("src/ui/desktop.html"))

    def test_this_pc_icon_art_and_drive_tiles(self):
        """This PC uses the crisp monitor/drive line icons; the disk SVGs stay generated."""
        files = self.read("src/ui/apps/files.html")
        self.assertIn("""<span class="qa-ico">${L.icon('monitor')}</span><b>${L.esc(tr('files.this_pc', 'This PC'))}</b>""", files)
        self.assertIn("L.icon(d.removable ? 'usb' : 'drive')", files)
        disks = self.read("src/ui/img/apps/disks.svg")
        self.assertIn('id="ped"', disks)
        self.assertIn('id="scr"', disks)
        drive = self.read("src/ui/img/apps/drive.svg")
        self.assertIn('id="ped"', drive)
        self.assertIn('"drive": DRIVE_DEFS', self.read("tools/gen-icons.py"))

    def test_gen_icons_matches_checked_in_svgs(self):
        """Running the icon generator reproduces every checked-in SVG (no stale overwrite)."""
        with tempfile.TemporaryDirectory(prefix="lumina-icons-") as tmp:
            result = subprocess.run([sys.executable, str(ROOT / "tools/gen-icons.py"), tmp],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            generated = {p.name: p.read_text(encoding="utf-8") for p in Path(tmp).glob("*.svg")}
        checked_in = {p.name: p.read_text(encoding="utf-8")
                      for p in (ROOT / "src/ui/img/apps").glob("*.svg")}
        self.assertEqual(sorted(generated), sorted(checked_in))
        for name in sorted(checked_in):
            self.assertEqual(generated[name], checked_in[name], name)
        # The default output directory is the repo's src/ui/img/apps, not the cwd.
        self.assertIn('ROOT / "src/ui/img/apps"', self.read("tools/gen-icons.py"))

    def test_notification_features(self):
        api = API.read_text(encoding="utf-8")
        for marker in ("focusUntil", "quietStart", "notificationRules", "def in_quiet_hours",
                       "/api/notifications/action", "/api/notifications/snooze"):
            self.assertIn(marker, api)
        overlay = self.read("src/ui/overlay.html")
        self.assertIn('id="nsnooze"', overlay)
        self.assertIn("/api/notifications/action", overlay)
        settings = self.read("src/ui/apps/settings.html")
        self.assertIn("Quiet hours", settings)
        self.assertIn("App rules", settings)

    def test_compatibility_wizard(self):
        html = self.read("src/ui/apps/compat.html")
        for marker in ("Compatibility wizard", "/api/compat", "Set up Wine", "Waydroid", "Flatpak"):
            self.assertIn(marker, html)
        self.assertIn("Wayland session", html)
        self.assertIn("c.sessionType", html)
        self.assertIn("L.launch('lumina-android.desktop')", html)
        self.assertNotIn("L.launch('lumina-android')", html)
        self.assertIn("const r = await L.post('/api/compat/setup', { what });", html)
        self.assertIn("if (!r || !r.ok)", html)
        self.assertNotIn("command executed successfully", html)
        self.assertNotIn("has completed", html)
        self.assertNotIn("near-native speed", html)
        self.assertNotIn("Darling runs macOS command-line apps", html)
        self.assertNotIn("row('Linux graphics', true", html)
        self.assertIn("row(tr('compat.row_graphics', 'Linux graphics'), !!sys.gpu", html)
        self.assertIn("c.darling ? tr('compat.installed', 'Installed') : tr('compat.not_installed', 'Not installed')", html)
        desktop = configparser.RawConfigParser(strict=False)
        desktop.read(ROOT / "src/data/applications/lumina-compat.desktop", encoding="utf-8")
        self.assertEqual(desktop["Desktop Entry"]["Exec"], "lumina-app compat")
        app = self.read("src/bin/lumina-app")
        self.assertIn('"compat": (780, 620)', app)
        self.assertIn('"compat": "Compatibility Wizard"', app)
        settings = self.read("src/ui/apps/settings.html")
        self.assertIn("id=\"compat-wizard\"", settings)
        api = API.read_text(encoding="utf-8")
        pkg = self.read("src/libexec/lumina-pkg")
        for marker in ('"sessionType"', '"wayland"'):
            self.assertIn(marker, api)
        for marker in ("flatpak remote-add --system", "--system -y --noninteractive", "waydroid.gpg"):
            self.assertIn(marker, pkg)

    def test_screen_reader_orca_support(self):
        api = API.read_text(encoding="utf-8")
        for marker in ('"screenReader": False', "def apply_screen_reader", 'spawn(["orca", "--replace"])',
                       'if "screenReader" in patch'):
            self.assertIn(marker, api)
        settings = self.read("src/ui/apps/settings.html")
        self.assertIn("Screen reader (Orca)", settings)
        self.assertIn("screenReader: e.target.checked", settings)
        session = self.read("src/bin/lumina-session")
        self.assertNotIn("export NO_AT_BRIDGE=1", session)
        self.assertIn("orca --replace", session)
        for pkg in ("orca", "at-spi2-core", "speech-dispatcher", "espeak-ng"):
            self.assertIn(pkg, self.read("packages.list"))

    def test_orca_atspi_bridge_and_accessx_keys(self):
        api = API.read_text(encoding="utf-8")
        for marker in ("def _a11y_bus_set", "def _a11y_bus_get", "org.a11y.Status",
                       "toolkit-accessibility", "screen-reader-enabled", "ScreenReaderEnabled",
                       "def apply_xkbset_feature", "def _xkbset_state", "_XKBSET_FEATURES",
                       '"slowKeys"', '"mouseKeys"', '"bounceKeys"', '"atspi"', '"orca"',
                       "text-scaling-factor", "enable-animations", "HighContrast",
                       '"/api/accessibility/keys"'):
            self.assertIn(marker, api, marker)
        session = self.read("src/bin/lumina-session")
        for marker in ("export NO_AT_BRIDGE=0", "atk-bridge", "toolkit-accessibility",
                       "org.a11y.Status", "ScreenReaderEnabled"):
            self.assertIn(marker, session, marker)
        settings = self.read("src/ui/apps/settings.html")
        for marker in ("Sticky keys", "Slow keys", "Mouse keys", "Bounce keys",
                       "/api/accessibility/keys", "AT-SPI bridge"):
            self.assertIn(marker, settings, marker)
        packages = self.read("packages.list")
        for pkg in ("xkbset", "x11-apps", "gnome-themes-extra"):
            self.assertIn(pkg, packages, pkg)

    def test_luks_btrfs_installer_and_snapshots(self):
        conf = self.read("system/etc/calamares/modules/partition.conf")
        for marker in ("luksGeneration: luks1", "enableLuksAutomatedPartitioning: true",
                       'availableFileSystemTypes: ["ext4", "btrfs", "xfs"]'):
            self.assertIn(marker, conf)
        packages = self.read("packages.list")
        for pkg in ("cryptsetup", "cryptsetup-initramfs", "btrfs-progs"):
            self.assertIn(pkg, packages)
        build = self.read("build.sh")
        self.assertIn("lumina-snapshot", build)
        snap = self.read("src/bin/lumina-snapshot")
        self.assertIn("run_privileged snapshot-create", snap)
        pkg = self.read("src/libexec/lumina-pkg")
        for marker in ("snapshot-create)", "snapshot-delete)", "btrfs subvolume snapshot -r",
                       "/.snapshots exists but is not a btrfs subvolume"):
            self.assertIn(marker, pkg)
        api = API.read_text(encoding="utf-8")
        for marker in ("def snapshots_info", "/api/snapshots", 'action == "delete"',
                       "SNAPSHOT_NAME_RE.fullmatch"):
            self.assertIn(marker, api)
        settings = self.read("src/ui/apps/settings.html")
        self.assertIn("System snapshots", settings)
        self.assertIn("/api/snapshots", settings)

    def test_dock_compositor_shadow_disabled(self):
        """The tall dock window must not get an xfwm4 drop shadow.

        xfwm4 shadows the transparent 1920x400 dock window; its top edge then
        paints a hard, screen-wide dark band across light app windows (most
        visible in a maximized Files window).  Keep the /etc/xdg default and
        the session-time enforcement in sync.
        """
        xml = self.read("system/etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfwm4.xml")
        self.assertIn('name="show_dock_shadow" type="bool" value="false"', xml)
        session = self.read("src/bin/lumina-session")
        self.assertIn("show_dock_shadow -s false", session)

    def test_trusted_session_lock(self):
        """Session locking must be a separate trusted process (Assessment 4.5).

        The old in-shell HTML password overlay died with lumina-shell and was
        not a security boundary. Locking now uses light-locker / the LightDM
        greeter, which survives a shell crash, restart or VT switch.
        """
        shell = self.read("src/bin/lumina-shell")
        self.assertIn("self.startup_lock = False", shell)
        self.assertNotIn('query="lock=1" if lock_at_start else ""', shell)
        self.assertIn("_request_real_lock", shell)
        self.assertIn("light-locker-command", shell)
        api = API.read_text(encoding="utf-8")
        self.assertIn('"lockOnStartup": False', api)
        self.assertIn("def real_session_lock():", api)
        self.assertIn("light-locker-command", api)
        self.assertIn('"mechanism": mech', api)
        self.assertNotIn('if p == "/api/auth":', api)
        overlay = self.read("src/ui/overlay.html")
        self.assertIn("function realLock()", overlay)
        self.assertIn("L.post('/api/power', { action: 'lock' })", overlay)
        self.assertNotIn("L.post('/api/auth'", overlay)
        self.assertNotIn("action: () => open('lock')", overlay)
        self.assertNotIn("$('b-lock').onclick = () => open('lock')", overlay)
        # The retired HTML lock layer is gone entirely: no fake password box.
        self.assertNotIn('id="lock"', overlay)
        self.assertNotIn("open('lock')", overlay)
        self.assertNotIn("showAuth", overlay)
        self.assertNotIn("function unlock", overlay)
        self.assertNotIn("lockPainted", overlay)
        self.assertIn("if (c === 'lock') { realLock(); return; }", overlay)
        overlay_css = self.read("src/ui/css/overlay.css")
        self.assertNotIn("#lock", overlay_css)
        dock = self.read("src/ui/dock.html")
        self.assertNotIn("L.ui('lock')", dock)
        self.assertIn("L.post('/api/power', { action: 'lock' })", dock)
        js = self.read("src/ui/js/lumina.js")
        self.assertNotIn("L.ui('lock')", js)
        self.assertIn("L.post('/api/power', { action: 'lock' })", js)
        session = self.read("src/bin/lumina-session")
        self.assertIn("light-locker", session)
        self.assertIn("xss-lock --transfer-sleep-lock -- lumina-ctl lock", session)
        ctl = self.read("src/bin/lumina-ctl")
        self.assertIn("light-locker-command --lock", ctl)
        self.assertIn("dm-tool lock", ctl)
        settings = self.read("src/ui/apps/settings.html")
        self.assertIn("Lock after sign-in", settings)
        self.assertIn("lockOnStartup: e.target.checked", settings)

    def test_real_session_lock_prefers_light_locker_and_falls_back(self):
        tree = ast.parse(API.read_text(encoding="utf-8"), filename=str(API))
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "real_session_lock")
        calls = []
        state = {"which": {"light-locker-command": "/usr/bin/light-locker-command", "dm-tool": "/usr/bin/dm-tool"},
                 "rcs": {"light-locker-command": 0, "dm-tool": 0}}
        ns = {
            "shutil": types.SimpleNamespace(which=lambda name: state["which"].get(name)),
            "sh_rc": lambda cmd, timeout=10: (calls.append(cmd) or (state["rcs"].get(cmd[0], 1), "")),
        }
        exec(compile(ast.Module(body=[fn], type_ignores=[]), str(API), "exec"), ns)
        self.assertEqual(ns["real_session_lock"](), (True, "light-locker"))
        self.assertEqual(calls[-1], ["light-locker-command", "--lock"])
        state["rcs"]["light-locker-command"] = 1
        self.assertEqual(ns["real_session_lock"](), (True, "lightdm"))
        self.assertEqual(calls[-1], ["dm-tool", "lock"])
        state["which"] = {}
        self.assertEqual(ns["real_session_lock"](), (False, ""))

    def test_no_unreachable_post_routes(self):
        """Every POST route must be reachable: no return before later handlers."""
        tree = ast.parse(API.read_text(encoding="utf-8"), filename=str(API))
        route = next(n for n in ast.walk(tree)
                     if isinstance(n, ast.FunctionDef) and n.name == "route_post")

        def dead_lines(body):
            dead, terminated = [], False
            for st in body:
                if terminated:
                    dead.append(st.lineno)
                if isinstance(st, (ast.Return, ast.Raise)):
                    terminated = True
                for field in ("body", "orelse", "finalbody"):
                    dead.extend(dead_lines(getattr(st, field, []) or []))
                for handler in getattr(st, "handlers", []) or []:
                    dead.extend(dead_lines(handler.body))
            return dead

        self.assertEqual(dead_lines(route.body), [],
                         "unreachable statements after a return in route_post")

    def test_power_profile_presets_are_canonical(self):
        api = API.read_text(encoding="utf-8")
        self.assertIn('"powersaver": "low-power"', api)
        self.assertIn('{"performancePreset": target}', api)
        self.assertNotIn("L.setSettings", api)
        settings = self.read("src/ui/apps/settings.html")
        self.assertEqual(settings.count("async power(pg)"), 1)
        self.assertIn("opt('low-power', tr('settings.power_saver', 'Power Saver'))", settings)
        self.assertIn("$('#prof').value", settings)

    def test_hibernate_option(self):
        """Hibernate is offered in the API and all power surfaces, gated on swap."""
        api = API.read_text(encoding="utf-8")
        for marker in ('elif a == "hibernate":', "def hibernate_capability(", "/api/power/capabilities",
                       "/sys/power/state", "/proc/swaps", "/sys/power/resume",
                       'spawn(["systemctl", "hibernate"])',
                       "Hibernation needs a swap area at least as large as RAM."):
            self.assertIn(marker, api)
        overlay = self.read("src/ui/overlay.html")
        for marker in ('data-a="hibernate"', "Hibernate", "hibernate: 'hibernate'"):
            self.assertIn(marker, overlay)
        self.assertTrue("action: 'hibernate'" in overlay or "powerAction('hibernate')" in overlay)
        settings = self.read("src/ui/apps/settings.html")
        for marker in ("Hibernate", "/api/power/capabilities", "phib"):
            self.assertIn(marker, settings)
        self.assertTrue("action: 'hibernate'" in settings or "power('hibernate'" in settings)
        js = self.read("src/ui/js/lumina.js")
        self.assertIn("hibernate:", js)
        rules = self.read("system/usr/share/polkit-1/rules.d/49-lumina.rules")
        self.assertIn("org.freedesktop.login1.hibernate", rules)

    def test_daily_driver_packages_and_services(self):
        """Office, media, dev, remote, printing, Bluetooth, firmware and Wine ship with the ISO."""
        pkgs = self.read("packages.list")
        for name in ("libreoffice-writer", "libreoffice-calc", "libreoffice-impress", "thunderbird", "vlc",
                     "evince", "simple-scan", "gimp", "transmission-gtk", "filezilla", "remmina",
                     "openssh-client", "git", "build-essential", "nodejs", "npm", "cups", "cups-client",
                     "printer-driver-all", "bluez", "bluetooth", "pavucontrol", "xdg-desktop-portal",
                     "xdg-desktop-portal-gtk", "desktop-file-utils", "smbclient", "exfatprogs", "ntfs-3g",
                     "openvpn", "wireguard-tools", "ufw", "firmware-iwlwifi", "firmware-realtek",
                     "firmware-atheros", "firmware-linux-nonfree", "intel-microcode", "wine", "wine64",
                     "winetricks", "weston", "oracle"):
            if name == "oracle":
                continue
            self.assertIn(name, pkgs.split(), "packages.list is missing " + name)
        build = self.read("build.sh")
        self.assertIn("systemctl enable cups bluetooth", build)
        self.assertIn("lumina-android", build)
        self.assertIn("update-desktop-database", build)

    def test_android_integration(self):
        """Waydroid ships from trixie-backports, binder loads at boot, setup works end to end."""
        pkgs = {line.strip() for line in self.read("packages.list").splitlines()
                if line.strip() and not line.strip().startswith("#")}
        self.assertIn("waydroid", pkgs)
        self.assertIn("weston", pkgs)
        build = self.read("build.sh")
        for marker in ("trixie-backports", 'BACKPORTS_PKGS="waydroid"',
                       "-t trixie-backports $BACKPORTS_PKGS",
                       "systemctl enable waydroid-container"):
            self.assertIn(marker, build)
        self.assertIn('options binder_linux devices="binder,hwbinder,vndbinder"',
                      self.read("system/etc/modprobe.d/lumina-binder.conf"))
        self.assertIn("binder_linux", self.read("system/etc/modules-load.d/lumina-binder.conf"))
        pkg = self.read("src/libexec/lumina-pkg")
        for marker in ("binder_ok()", 'binder_linux devices="binder,hwbinder,vndbinder"',
                       'bp_suite="${suite}-backports"', "apt-cache policy waydroid",
                       'install -t "$bp_suite" waydroid weston', "waydroid init -f",
                       "systemctl enable --now waydroid-container", "/run/live/medium"):
            self.assertIn(marker, pkg)
        android = self.read("src/bin/lumina-android")
        for marker in ("/run/live/medium", "Android is unavailable in the live session",
                       "/dev/vndbinder", "/dev/hwbinder", "grep -qw binder /proc/filesystems",
                       "--backend=x11-backend.so", "waydroid session start",
                       "panel-position=none", '--config="$WESTON_INI"',
                       "s25ultra", "persist.waydroid.width", "persist.waydroid.height",
                       "WESTON_W", "WESTON_H", '--width="$WESTON_W" --height="$WESTON_H"'):
            self.assertIn(marker, android)
        html = self.read("src/ui/apps/compat.html")
        for marker in ("compat.row_android_support", "androidReady", "c.waydroidImage",
                       "c.binder", "compat.sum_android", "aprofile", "c.androidProfiles",
                       "compat.row_android_profile", "androidProfile"):
            self.assertIn(marker, html)
        settings = self.read("src/ui/apps/settings.html")
        for marker in ("settings.android_image", "c.waydroidImage", "settings.android_ready",
                       "aprofile", "c.androidProfiles", "settings.android_profile",
                       "androidProfile"):
            self.assertIn(marker, settings)
        api = API.read_text(encoding="utf-8")
        for marker in ('"binderfs": binderfs', '"binderDevices": binder_devices',
                       "len(binder_devices) == 3", 'compat["waydroidImage"]',
                       '"Android image not downloaded"', '"androidProfile": android_profile',
                       '"androidProfiles": [dict(p) for p in android_profiles]',
                       '"s25ultra"', "Samsung Galaxy S25 Ultra"):
            self.assertIn(marker, api)
        en = json.loads(self.read("src/data/i18n/en.json"))
        ur = json.loads(self.read("src/data/i18n/ur.json"))
        for key in ("compat.row_android_support", "compat.android_ready", "compat.android_not_ready",
                    "compat.sum_android", "settings.android_image", "settings.android_image_ready",
                    "settings.android_image_missing", "settings.android_ready",
                    "compat.row_android_profile", "compat.android_profile_note",
                    "compat.android_profile_saved", "settings.android_profile",
                    "settings.android_profile_note", "settings.android_profile_saved"):
            self.assertIn(key, en)
            self.assertIn(key, ur)

    def test_laptop_power_hotkeys_and_vbox_guest_rules(self):
        """Laptop hotkeys, power/firmware packages and the late-sorting vboxguest rule ship."""
        import xml.etree.ElementTree as ET
        shortcuts = self.read("system/etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfce4-keyboard-shortcuts.xml")
        root = ET.fromstring(shortcuts)
        props = {p.get("name"): p.get("value") for p in root.iter("property") if p.get("name")}
        self.assertEqual(props.get("XF86MonBrightnessUp"), "brightnessctl set 5%+")
        self.assertEqual(props.get("XF86MonBrightnessDown"), "brightnessctl set 5%-")
        self.assertEqual(props.get("XF86AudioRaiseVolume"), "wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%+")
        self.assertEqual(props.get("XF86AudioLowerVolume"), "wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-")
        self.assertEqual(props.get("XF86AudioMute"), "wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle")
        self.assertEqual(props.get("XF86AudioMicMute"), "wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle")
        self.assertEqual(props.get("XF86Sleep"), "systemctl suspend")
        pkgs = {line.strip() for line in self.read("packages.list").splitlines()
                if line.strip() and not line.strip().startswith("#")}
        for name in ("xkbset", "x11-apps", "x11-xkb-utils", "linux-cpupower",
                     "firmware-sof-signed", "firmware-brcm80211", "xfce4-power-manager"):
            self.assertIn(name, pkgs, "packages.list is missing " + name)
        rules = ROOT / "system/etc/udev/rules.d/99-lumina-vboxguest.rules"
        self.assertTrue(rules.is_file())
        self.assertIn('KERNEL=="vboxguest", GROUP="vboxadd", MODE="0660"',
                      rules.read_text(encoding="utf-8"))
        self.assertFalse((ROOT / "system/etc/udev/rules.d/10-vboxguest.rules").exists())
        users = self.read("system/etc/calamares/modules/users.conf")
        self.assertIn("vboxadd", users.split("defaultGroups:")[1].splitlines()[0])

    def test_store_catalog_preinstalled_and_install_all(self):
        """Every apt Store app ships in the ISO; Store can install the rest in one go."""
        store = json.loads(self.read("src/data/store.json"))
        pkgs = set(self.read("packages.list").split())
        skip = {"libreoffice", "virtualbox-guest-x11"}
        missing = [a["pkg"] for a in store["apps"]
                   if a.get("kind") == "apt" and a["pkg"] not in skip and a["pkg"] not in pkgs]
        self.assertEqual(missing, [], "packages.list is missing Store apps: " + ", ".join(missing))
        self.assertNotIn("virtualbox-guest-x11", pkgs)
        html = self.read("src/ui/apps/store.html")
        for marker in ('id="installAll"', "Install all", "/api/store/install", "installableIds",
                       "kind === 'apt' || a.kind === 'flatpak'", "c.binder && c.waydroid"):
            self.assertIn(marker, html)

    def test_daily_driver_file_associations(self):
        for rel in ("system/etc/xdg/mimeapps.list", "system/usr/share/applications/mimeapps.list"):
            m = self.read(rel)
            for marker in ("application/pdf=org.gnome.Evince.desktop",
                           "application/vnd.openxmlformats-officedocument.wordprocessingml.document=libreoffice-writer.desktop",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet=libreoffice-calc.desktop",
                           "application/vnd.openxmlformats-officedocument.presentationml.presentation=libreoffice-impress.desktop",
                           "video/mp4=vlc.desktop", "audio/mpeg=vlc.desktop", "application/zip=lumina-files.desktop",
                           "application/x-msdownload=wine.desktop", "x-scheme-handler/mailto=thunderbird.desktop",
                           "x-scheme-handler/rdp=org.remmina.Remmina.desktop"):
                self.assertIn(marker, m, rel)
        for desktop in ("lumina-android.desktop", "lumina-check.desktop"):
            self.assertTrue((ROOT / "src/data/applications" / desktop).is_file(), desktop)

    def test_hardware_and_accounts_routes_and_pages(self):
        api = API.read_text(encoding="utf-8")
        for marker in ('if p == "/api/printers/default"', 'if p == "/api/printers/remove"',
                       'if p == "/api/printers/discover"', 'if p == "/api/audio/output/set"',
                       'if p == "/api/users/password"', 'if p == "/api/readiness"',
                       'def system_check()', 'def compat_info()', 'def bt_devices()', 'def audio_outputs()',
                       '"printer-add"', '"printer-default"', '"printer-remove"', '"user-add"', '"user-passwd"',
                       '"bt-pair"', '"audio-sink"'):
            self.assertIn(marker, api)
        settings = self.read("src/ui/apps/settings.html")
        for marker in ("/api/audio/output/set", "/api/printers/default", "/api/printers/remove",
                       "/api/printers/discover", "/api/bt', { action", "/api/users/password",
                       "data-usrpw", "No output devices"):
            self.assertIn(marker, settings)
        self.assertNotIn("API endpoint pending", settings)
        check = self.read("src/ui/apps/check.html")
        self.assertIn("/api/readiness", check)
        pkg = self.read("src/libexec/lumina-pkg")
        for cmd in ("printer-setup)", "printer-add)", "printer-default)", "printer-remove)", "printer-uri)",
                    "audio-devices)", "audio-sink)", "bt-setup)", "bt-enable)", "bt-disable)", "bt-pair)",
                    "bt-remove)", "bt-connect)", "bt-disconnect)", "user-add)", "user-remove)", "user-passwd)"):
            self.assertIn(cmd, pkg)
        android = self.read("src/bin/lumina-android")
        self.assertIn("--backend=x11-backend.so", android)
        self.assertIn("waydroid session start", android)

    def test_store_owner_rejects_empty_desktop(self):
        """An empty desktop name must not try to open the applications directory."""
        api = API.read_text(encoding="utf-8")
        self.assertIn('d = os.path.basename(q.get("desktop", "").strip())', api)
        self.assertIn('if not d.endswith(".desktop"):', api)
        self.assertIn("if os.path.isfile(f):", api)

    def test_inline_javascript_syntax(self):
        node = shutil.which("node")
        self.assertIsNotNone(node, "node is required for inline JavaScript validation")
        for rel in ("src/ui/overlay.html", "src/ui/apps/settings.html", "src/ui/apps/files.html",
                    "src/ui/apps/compat.html", "src/ui/apps/check.html", "src/ui/apps/security.html",
                    "src/ui/apps/maintenance.html", "src/ui/js/lumina.js"):
            path = ROOT / rel
            blocks = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)</script>", path.read_text(encoding="utf-8")) if path.suffix == ".html" else [path.read_text(encoding="utf-8")]
            self.assertTrue(blocks, rel)
            for block in blocks:
                result = subprocess.run([node, "--check"], input=block, capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(result.returncode, 0, rel + ": " + result.stderr)

    def test_security_and_maintenance_pages(self):
        """Security Centre and Maintenance pages exist with valid structure."""
        security = self.read("src/ui/apps/security.html")
        maintenance = self.read("src/ui/apps/maintenance.html")
        for marker in ("Security Centre", "/api/security/status", "lumina.js", "window.js",
                       "c.meaning", "c.why", "c.how", "c.action", "c.admin"):
            self.assertIn(marker, security, "security.html missing " + marker)
        for marker in ("Maintenance", "Backup", "lumina.js", "window.js"):
            self.assertIn(marker, maintenance, "maintenance.html missing " + marker)
        # Icons exist
        self.assertTrue((ROOT / "src/ui/img/apps/security.svg").is_file(), "security.svg missing")
        self.assertTrue((ROOT / "src/ui/img/apps/maintenance.svg").is_file(), "maintenance.svg missing")
        # Desktop entries exist
        for name in ("lumina-security.desktop", "lumina-maintenance.desktop"):
            path = ROOT / "src/data/applications" / name
            self.assertTrue(path.is_file(), name + " missing")
            d = configparser.RawConfigParser(strict=False)
            d.read(path, encoding="utf-8")
            self.assertEqual(d["Desktop Entry"]["Exec"], "lumina-app " + name.split("-")[1].split(".")[0])
        # Settings links to new pages
        settings = self.read("src/ui/apps/settings.html")
        self.assertIn("security", settings)
        self.assertIn("maintenance", settings)
        # Real firewall control in Settings > Security and the Security Centre app
        for marker in ("/api/firewall/status", "/api/firewall/toggle", "sw('fw'", "security.firewall.enabled"):
            self.assertIn(marker, settings, "settings.html missing " + marker)
        for marker in ("/api/firewall/status", "/api/firewall/toggle", 'id="fw"', "security.firewall.enabled"):
            self.assertIn(marker, security, "security.html missing " + marker)
        # Passing checks do not render a bogus "Next:" instruction
        self.assertIn("!c.ok && c.action", settings)
        self.assertIn("!c.ok && c.action", security)
        # lumina-app recognizes new apps
        app = self.read("src/bin/lumina-app")
        for aid in ("security", "maintenance"):
            self.assertIn('"' + aid + '"', app, "lumina-app missing " + aid)
        # System Check window icon matches its desktop entry (Icon=lumina-about)
        check = self.read("src/ui/apps/check.html")
        self.assertIn("/ui/img/apps/about.svg", check)
        self.assertNotIn("/ui/img/apps/settings.svg", check)
        self.assertIn("Icon=lumina-about", self.read("src/data/applications/lumina-check.desktop"))
        self.assertTrue((ROOT / "src/ui/img/apps/about.svg").is_file())

    def test_sample_files_and_build_install(self):
        """The three sample files are valid and build.sh installs them for users."""
        samples = ROOT / "src/data/samples"
        pdf = samples / "LuminaOS-Welcome.pdf"
        docx = samples / "LuminaOS-Sample.docx"
        mp4 = samples / "LuminaOS-Sample.mp4"
        for p in (pdf, docx, mp4):
            self.assertTrue(p.is_file(), p.name + " missing")
            self.assertGreater(p.stat().st_size, 100, p.name + " is empty")
        self.assertTrue(pdf.read_bytes().startswith(b"%PDF"), "PDF header missing")
        with zipfile.ZipFile(docx) as z:
            self.assertIn("word/document.xml", z.namelist())
        data = mp4.read_bytes()
        self.assertIn(b"ftyp", data[:64], "MP4 ftyp box missing")
        self.assertLess(mp4.stat().st_size, 1024 * 1024, "sample video should stay under 1 MB")
        build = self.read("build.sh")
        for marker in ("/etc/skel/Documents/Lumina Samples", "/usr/share/lumina/samples",
                       "LuminaOS-Welcome.pdf", "LuminaOS-Sample.docx", "LuminaOS-Sample.mp4"):
            self.assertIn(marker, build)
        gen = ROOT / "tools/gen-samples.py"
        self.assertTrue(gen.is_file(), "tools/gen-samples.py missing")
        compile(gen.read_text(encoding="utf-8"), str(gen), "exec")

    def test_language_i18n_and_rtl_support(self):
        """Urdu/English catalogues, language selector and RTL layout rules."""
        en = json.loads(self.read("src/data/i18n/en.json"))
        ur = json.loads(self.read("src/data/i18n/ur.json"))
        self.assertEqual(set(en), set(ur))
        self.assertGreaterEqual(len(en), 400)
        self.assertEqual(ur["welcome"], "خوش آمدید")
        self.assertNotEqual(en["welcome"], ur["welcome"])
        # Every key has text in both languages and interpolation placeholders match.
        for k in en:
            self.assertTrue(en[k].strip(), "empty English for " + k)
            self.assertTrue(ur[k].strip(), "empty Urdu for " + k)
            self.assertEqual(sorted(re.findall(r"\{(\w+)\}", en[k])), sorted(re.findall(r"\{(\w+)\}", ur[k])),
                             "placeholder mismatch for " + k)
        # Urdu is a real translation, not a copy of English (technical tokens may stay).
        same = [k for k in en if en[k] == ur[k]]
        self.assertLess(len(same), len(en) * 0.05, "too many untranslated keys: %s" % same[:10])
        # lumina.js has translation helper and RTL handling
        js = self.read("src/ui/js/lumina.js")
        for marker in ("TRANSLATIONS", "t(key", "this.get('/api/i18n')", "language",
                       "'ur'", "'en'", "setAttribute('dir'", "h.dir = ur ? 'rtl' : 'ltr'",
                       "h.lang = ur ? 'ur' : 'en'", "applyI18n(", "data-i18n", "tr(key, fallback",
                       "weekStart()", "appName("):
            self.assertIn(marker, js, "lumina.js missing " + marker)
        # Static markup is wired with data-i18n attributes and every referenced
        # key exists in both catalogues.
        ui = ROOT / "src/ui"
        pages = list(ui.glob("*.html")) + list((ui / "apps").glob("*.html"))
        self.assertGreaterEqual(len(pages), 26)
        wired = 0
        for page in pages:
            src = page.read_text(encoding="utf-8")
            keys = re.findall(r'data-i18n(?:-\w+)?="([^"]+)"', src)
            wired += len(keys)
            for k in keys:
                self.assertIn(k, en, "%s references unknown key %s" % (page.name, k))
                self.assertIn(k, ur, "%s references key without Urdu %s" % (page.name, k))
        self.assertGreaterEqual(wired, 250, "expected broad data-i18n coverage")
        # Every app page also wires its dynamic strings through tr()/L.t().
        for page in (ui / "apps").glob("*.html"):
            src = page.read_text(encoding="utf-8")
            calls = len(re.findall(r"\btr\(|\bL\.t\(|\bL\.tr\(", src))
            self.assertGreaterEqual(calls, 8, "%s has too few tr() calls (%d)" % (page.name, calls))
        # All 23 desktop entries carry Urdu Name and Comment for the session locale.
        entries = sorted((ROOT / "src/data/applications").glob("*.desktop"))
        self.assertGreaterEqual(len(entries), 23)
        for entry in entries:
            text = entry.read_text(encoding="utf-8")
            self.assertIn("Name[ur]=", text, entry.name)
            self.assertIn("Comment[ur]=", text, entry.name)
        # The Python validator agrees with the JSON catalogues.
        spec = importlib.util.spec_from_file_location("lumina_i18n", ROOT / "src/lib/lumina/i18n.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        report = mod.validate(str(ROOT / "src/data/i18n"))
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["languages"]["en"]["count"], len(en))
        self.assertEqual(report["languages"]["ur"]["count"], len(ur))
        self.assertTrue(mod.rtl("ur"))
        self.assertFalse(mod.rtl("en"))
        self.assertEqual(mod.load("xx", str(ROOT / "src/data/i18n")), mod.load("en", str(ROOT / "src/data/i18n")))
        # Settings has language selector
        settings = self.read("src/ui/apps/settings.html")
        self.assertIn('id="lang"', settings)
        self.assertIn('<option value="ur"', settings)
        self.assertIn("(Urdu)", settings)
        # API serves the catalogues and supports the language setting
        api = self.read("src/lib/lumina/api.py")
        self.assertIn('p.startswith("/api/i18n")', api)
        self.assertIn('"language"', api)
        self.assertIn('"ur"', api)
        # CSS has RTL rules
        css = self.read("src/ui/css/lumina.css")
        for marker in ('[dir="rtl"]', "direction: rtl", "text-align: right"):
            self.assertIn(marker, css, "lumina.css missing RTL rule: " + marker)


class BackendFixTests(unittest.TestCase):
    """Backend audit fixes: BT short-circuit/cache, audio input names, brightness,
    notify guards and Store install batching."""

    def _load(self, names, extra=None):
        tree = ast.parse(API.read_text(encoding="utf-8"), filename=str(API))
        body = [n for n in tree.body
                if (isinstance(n, ast.FunctionDef) and n.name in names)
                or (isinstance(n, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id in names for t in n.targets))]
        ns = {"os": os, "time": time, "re": re, "json": json, "shutil": shutil,
              "threading": threading, "queue": __import__("queue"), "subprocess": subprocess,
              "glob": __import__("glob"), "uuid": __import__("uuid"),
              "HUB": types.SimpleNamespace(emit=lambda *a, **k: None),
              "notify": lambda *a, **k: None, "store_history_add": lambda *a, **k: None,
              "priv_prefix": lambda helper=None: ["sudo", "-n", "/usr/libexec/lumina/lumina-pkg"],
              "open_path": lambda p: {"ok": True, "via": "wine"},
              "read_json": lambda p, d: d, "CACHE": tempfile.gettempdir(),
              "ROOT": str(ROOT), "STORE_JOBS": {},
              "sh": lambda *a, **k: "", "sh_rc": lambda *a, **k: (0, ""),
              "_BRIGHTNESS_LAST": {"mechanism": None, "level": None},
              "_AUDIO_CACHE": {"t": 0.0, "data": None},
              "_NET_CACHE": {"t": 0.0, "data": None},
              "_BT_CACHE": {"t": 0.0, "data": None},
              "_PERF_CACHE_TTL": 5.0, "_BT_CACHE_TTL": 30.0,
              "_PLACES_CACHE": {"t": 0.0, "data": None},
              "_LSPCI_CACHE": {"t": 0.0, "gpu": ""},
              "_STORE_CATALOG_CACHE": {"t": 0.0, "data": None},
              "_STORE_CATALOG_TTL": 30.0}
        if extra:
            ns.update(extra)
        exec(compile(ast.Module(body=body, type_ignores=[]), str(API), "exec"), ns)
        return ns

    def test_bt_get_short_circuits_and_caches(self):
        calls = []
        def fake_sh(cmd, timeout=10, inp=None):
            calls.append((cmd, timeout))
            if cmd[:2] == ["systemctl", "is-active"]:
                return "inactive"
            return ""
        ns = self._load({"bt_get", "bt_devices", "_bt_cache_clear", "_BT_CACHE", "_BT_CACHE_TTL"},
                        {"sh": fake_sh,
                         "shutil": types.SimpleNamespace(which=lambda n: "/usr/bin/" + n)})
        with patch.object(os.path, "isdir", return_value=False):
            r = ns["bt_get"]()
        self.assertEqual(r, {"available": False, "enabled": False, "devices": []})
        self.assertEqual(calls, [], "no adapter must not spawn bluetoothctl")
        ns["_BT_CACHE"].update(t=0.0, data=None)
        with patch.object(os.path, "isdir", return_value=True), \
             patch.object(os, "listdir", return_value=["hci0"]):
            r = ns["bt_get"]()
        self.assertTrue(r["available"])
        self.assertFalse(r["enabled"])
        self.assertEqual(calls[-1][0], ["systemctl", "is-active", "bluetooth"])
        self.assertEqual(calls[-1][1], 2)
        self.assertFalse(any(c[0][0] == "bluetoothctl" for c in calls))

        calls.clear()
        ns["_BT_CACHE"].update(t=0.0, data=None)
        def active_sh(cmd, timeout=10, inp=None):
            calls.append((cmd, timeout))
            if cmd[:2] == ["systemctl", "is-active"]:
                return "active"
            if cmd[0] == "rfkill":
                return "0: hci0: Bluetooth\n\tSoft blocked: no\n\tHard blocked: no"
            if "show" in cmd:
                return "Powered: yes"
            if "devices" in cmd:
                return "Device AA:BB:CC:DD:EE:FF Headphones"
            return ""
        ns["sh"] = active_sh
        with patch.object(os.path, "isdir", return_value=True), \
             patch.object(os, "listdir", return_value=["hci0"]):
            r1 = ns["bt_get"]()
            n = len(calls)
            r2 = ns["bt_get"]()
        self.assertTrue(r1["enabled"])
        self.assertEqual(r1["devices"][0]["name"], "Headphones")
        self.assertEqual(len(calls), n, "second call must come from the 30 s cache")
        self.assertEqual(r1, r2)
        bt_cmds = [c for c in calls if c[0][0] == "bluetoothctl"]
        self.assertTrue(bt_cmds)
        for cmd, _t in bt_cmds:
            self.assertEqual(cmd[:3], ["bluetoothctl", "--timeout", "2"])

    def test_audio_inputs_names_and_audio_cache(self):
        short = ("52\talsa_output.pci-0000_00_05.0.analog-stereo.monitor\tmodule-always-sink.c\t"
                 "s16le 2ch 48000Hz\tSUSPENDED\n"
                 "53\talsa_input.pci-0000_00_05.0.analog-stereo\tmodule-alsa-card.c\t"
                 "s16le 2ch 48000Hz\tRUNNING\n")
        full = ("Source #52\n\tName: alsa_output.pci-0000_00_05.0.analog-stereo.monitor\n"
                "\tDescription: Monitor of Built-in Audio Analog Stereo\n"
                "Source #53\n\tName: alsa_input.pci-0000_00_05.0.analog-stereo\n"
                "\tDescription: Built-in Audio Analog Stereo\n")
        def fake_sh(cmd, timeout=10, inp=None):
            return short if "short" in cmd else full
        ns = self._load({"audio_inputs", "audio_get", "_AUDIO_CACHE", "_PERF_CACHE_TTL"},
                        {"sh": fake_sh})
        srcs = ns["audio_inputs"]()
        self.assertEqual(len(srcs), 1)
        self.assertEqual(srcs[0]["name"], "alsa_input.pci-0000_00_05.0.analog-stereo")
        self.assertEqual(srcs[0]["description"], "Built-in Audio Analog Stereo")
        calls = []
        ns["sh"] = lambda cmd, timeout=10, inp=None: (calls.append(cmd) or "Volume: 0.42 [MUTED]")
        a1 = ns["audio_get"]()
        a2 = ns["audio_get"]()
        self.assertEqual(a1, {"available": True, "volume": 42, "muted": True})
        self.assertEqual(a2, a1)
        self.assertEqual(len(calls), 1)
        ns["_AUDIO_CACHE"]["t"] = 0.0
        ns["audio_get"]()
        self.assertEqual(len(calls), 2)

    def test_brightness_reads_xrandr_verbose(self):
        verbose = ("Screen 0: minimum 64 x 64, current 1920 x 921, maximum 32767 x 32767\n"
                   "VGA-1 connected primary 1920x921+0+0 (0x45) normal\n"
                   "\tBrightness: 0.42\n")
        ns = self._load({"brightness_state", "_xrandr_brightness", "_sysfs_backlight", "_BRIGHTNESS_LAST"},
                        {"sh": lambda cmd, timeout=10, inp=None: verbose if "xrandr" in cmd else "",
                         "shutil": types.SimpleNamespace(
                             which=lambda n: "/usr/bin/xrandr" if n == "xrandr" else None),
                         "glob": types.SimpleNamespace(glob=lambda p: [])})
        st = ns["brightness_state"]()
        self.assertEqual(st, {"supported": True, "mechanism": "xrandr-software", "level": 42})

    def test_store_install_batches_apt_individually_and_routes_exe(self):
        apps = [{"id": "a", "name": "A", "pkg": "pkg-a", "kind": "apt"},
                {"id": "b", "name": "B", "pkg": "pkg-b", "kind": "apt"}]
        recorded = []
        def fake_stream(argv, log_fp, job, total_timeout=1800, idle_timeout=600):
            recorded.append(argv)
            return 0, "ok", ""
        opened = []
        ns = self._load({"store_install", "_STORE_CATALOG_CACHE", "_STORE_CATALOG_TTL"},
                        {"store_catalog": lambda: {"apps": apps, "categories": []},
                         "_stream_command": fake_stream,
                         "open_path": lambda p: (opened.append(p) or {"ok": True, "via": "wine"}),
                         "STORE_JOBS": {}})
        job = ns["store_install"](["a", "b"])
        for _ in range(100):
            if job["state"] != "running":
                break
            time.sleep(0.02)
        self.assertEqual(job["state"], "done")
        self.assertEqual(recorded, [
            ["sudo", "-n", "/usr/libexec/lumina/lumina-pkg", "install", "pkg-a"],
            ["sudo", "-n", "/usr/libexec/lumina/lumina-pkg", "install", "pkg-b"]])
        exe_job = ns["store_install"]([], file="C:/tmp/setup.exe")
        self.assertEqual(exe_job["state"], "done")
        self.assertEqual(opened, ["C:/tmp/setup.exe"])
        self.assertEqual(len(recorded), 2)
        # A crashing step marks the job failed instead of leaving it running.
        def boom(*a, **k):
            raise OSError("pkexec missing")
        ns["_stream_command"] = boom
        job2 = ns["store_install"](["a"])
        for _ in range(100):
            if job2["state"] != "running":
                break
            time.sleep(0.02)
        self.assertEqual(job2["state"], "failed")
        self.assertIn("pkexec missing", job2.get("error", ""))


class AccessibilityBackendTests(unittest.TestCase):
    """Behavioural tests for the Orca/AT-SPI bridge, GTK mirroring and AccessX keys."""

    NAMES = {"apply_native_theme", "apply_screen_reader", "_a11y_bus_call", "_a11y_bus_set",
             "_a11y_bus_get", "_xkbset_state", "apply_xkbset_feature"}

    def setUp(self):
        selected = [n for n in TREE.body if
                    (isinstance(n, ast.FunctionDef) and n.name in self.NAMES) or
                    (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "_XKBSET_FEATURES" for t in n.targets))]
        self.sh = Mock(return_value="")
        self.spawn = Mock()
        self.sh_rc = Mock(return_value=(0, ""))
        self.notify = Mock()
        class SyncThread:
            def __init__(self, target=None, args=(), kwargs=None, daemon=None):
                self.target, self.args, self.kwargs = target, args, kwargs or {}
            def start(self):
                if self.target:
                    self.target(*self.args, **self.kwargs)
        self.ns = {
            "os": types.SimpleNamespace(environ=os.environ, path=os.path, getuid=lambda: 1000),
            "shutil": shutil, "threading": types.SimpleNamespace(Thread=SyncThread), "json": json, "time": time,
            "sh": self.sh, "spawn": self.spawn, "sh_rc": self.sh_rc, "notify": self.notify,
            "apply_window_shadows": Mock(), "apply_brightness": Mock(), "apply_blank": Mock(),
            "get_settings": lambda: {},
        }
        exec(compile(ast.Module(body=selected, type_ignores=[]), str(API), "exec"), self.ns)

    def calls(self):
        return [c.args[0] for c in self.sh.call_args_list]

    def test_high_contrast_scale_and_motion_reach_native_gtk(self):
        with patch.object(shutil, "which", return_value="mock"), patch.object(os.path, "isdir", return_value=True):
            self.ns["apply_native_theme"](
                {"theme": "dark", "highContrast": True, "uiScale": 125, "motionLevel": "off"},
                {"theme": "dark", "highContrast": True, "uiScale": 125, "motionLevel": "off"})
        calls = self.calls()
        self.assertIn(["xfconf-query", "-c", "xsettings", "-p", "/Net/ThemeName", "-n", "-t", "string", "-s", "HighContrast"], calls)
        self.assertIn(["gsettings", "set", "org.gnome.desktop.interface", "color-scheme", "prefer-dark"], calls)
        self.assertIn(["gsettings", "set", "org.gnome.desktop.interface", "text-scaling-factor", "1.25"], calls)
        self.assertIn(["gsettings", "set", "org.gnome.desktop.interface", "enable-animations", "false"], calls)

    def test_light_theme_without_high_contrast_restores_adwaita(self):
        with patch.object(shutil, "which", return_value="mock"), patch.object(os.path, "isdir", return_value=False):
            self.ns["apply_native_theme"]({"theme": "light", "highContrast": False, "uiScale": 100, "motionLevel": "full"},
                                          {"theme": "light"})
        calls = self.calls()
        self.assertIn(["xfconf-query", "-c", "xsettings", "-p", "/Net/ThemeName", "-n", "-t", "string", "-s", "Adwaita"], calls)
        self.assertIn(["xfconf-query", "-c", "xsettings", "-p", "/Net/IconThemeName", "-n", "-t", "string", "-s", "Papirus-Light"], calls)
        self.assertIn(["gsettings", "set", "org.gnome.desktop.interface", "text-scaling-factor", "1"], calls)
        self.assertIn(["gsettings", "set", "org.gnome.desktop.interface", "enable-animations", "true"], calls)

    def test_shadow_only_patch_does_not_touch_gtk_settings(self):
        with patch.object(shutil, "which", return_value="mock"):
            self.ns["apply_native_theme"]({"theme": "dark", "perfShadows": False}, {"perfShadows": False})
        self.ns["apply_window_shadows"].assert_called_once()
        self.assertEqual(self.sh.call_count, 0)

    def test_screen_reader_enables_atspi_bridge_before_orca(self):
        with patch.object(shutil, "which", return_value="mock"):
            self.ns["apply_screen_reader"]({"screenReader": True})
        calls = self.calls()
        self.assertIn(["gsettings", "set", "org.gnome.desktop.interface", "toolkit-accessibility", "true"], calls)
        self.assertIn(["gsettings", "set", "org.gnome.desktop.a11y.applications", "screen-reader-enabled", "true"], calls)
        bus = [c for c in calls if "dbus-send" in c]
        self.assertTrue(any("string:IsEnabled" in c and "variant:boolean:true" in c for c in bus), bus)
        self.assertTrue(any("string:ScreenReaderEnabled" in c and "variant:boolean:true" in c for c in bus), bus)
        self.spawn.assert_called_once_with(["orca", "--replace"])

    def test_screen_reader_disable_turns_bridge_off_and_stops_orca(self):
        self.sh.side_effect = lambda cmd, **k: "123" if cmd[:1] == ["pgrep"] else ""
        with patch.object(shutil, "which", return_value="mock"):
            self.ns["apply_screen_reader"]({"screenReader": False})
        calls = self.calls()
        self.assertIn(["gsettings", "set", "org.gnome.desktop.interface", "toolkit-accessibility", "false"], calls)
        self.assertIn(["gsettings", "set", "org.gnome.desktop.a11y.applications", "screen-reader-enabled", "false"], calls)
        bus = [c for c in calls if "dbus-send" in c]
        self.assertTrue(any("string:IsEnabled" in c and "variant:boolean:false" in c for c in bus), bus)
        self.assertTrue(any(c[:1] == ["pkill"] for c in calls), calls)
        self.spawn.assert_not_called()

    def test_xkbset_feature_commands(self):
        with patch.object(shutil, "which", return_value="mock"):
            self.assertEqual(self.ns["apply_xkbset_feature"]("sticky", True), (True, ""))
            self.assertEqual(self.sh_rc.call_args.args[0], ["xkbset", "sticky", "-twokey"])
            self.ns["apply_xkbset_feature"]("slow", True, 450)
            self.assertEqual(self.sh_rc.call_args.args[0], ["xkbset", "slowkeys", "450"])
            self.ns["apply_xkbset_feature"]("bounce", True)
            self.assertEqual(self.sh_rc.call_args.args[0], ["xkbset", "bouncekeys", "300"])
            self.ns["apply_xkbset_feature"]("mouse", True)
            self.assertEqual(self.sh_rc.call_args.args[0], ["xkbset", "mousekeys"])
            self.ns["apply_xkbset_feature"]("slow", False)
            self.assertEqual(self.sh_rc.call_args.args[0], ["xkbset", "-slowkeys"])
            ok, msg = self.ns["apply_xkbset_feature"]("nope", True)
            self.assertFalse(ok)
            self.assertIn("Unknown", msg)

    def test_xkbset_state_parses_query_output(self):
        self.sh.return_value = "Sticky-Keys = On\nSlow-Keys = Off\nMouse-Keys = On\nBounce-Keys = Off"
        with patch.object(shutil, "which", return_value="mock"):
            state = self.ns["_xkbset_state"]()
        self.assertEqual(state, {"sticky": True, "slow": False, "mouse": True, "bounce": False})

    def test_a11y_bus_get_parses_boolean_reply(self):
        with patch.object(shutil, "which", return_value="mock"):
            self.sh.return_value = "method return\n   variant       boolean true"
            self.assertIs(self.ns["_a11y_bus_get"]("IsEnabled"), True)
            self.sh.return_value = "method return\n   variant       boolean false"
            self.assertIs(self.ns["_a11y_bus_get"]("IsEnabled"), False)
            self.sh.return_value = ""
            self.assertIsNone(self.ns["_a11y_bus_get"]("IsEnabled"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
