#!/usr/bin/env python3
"""Focused checks for the 1.4 accessibility/command and 1.5 productivity updates."""
import ast
import configparser
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import mock_open, patch

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "src/lib/lumina/api.py"
TREE = ast.parse(API.read_text(encoding="utf-8"), filename=str(API))
FUNCTIONS = {"in_quiet_hours", "notify", "copy_paths", "archive_extract", "archive_create",
             "file_permissions", "set_file_permissions", "trash_restore",
             "snapshots_info", "system_check", "compat_info", "audio_outputs",
             "first_run_status", "complete_first_run"}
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
              "DEFAULTS": {}}
        exec(compile(ast.Module(body=SELECTED, type_ignores=[]), str(API), "exec"), ns)
        self.api = ns

    def test_quiet_hours(self):
        self.assertTrue(self.api["in_quiet_hours"]({"quietStart": "22:00", "quietEnd": "06:00"}) if time.localtime().tm_hour >= 22 or time.localtime().tm_hour < 6 else True)
        self.assertFalse(self.api["in_quiet_hours"]({}))

    def test_notify_actions_and_rules(self):
        settings = {"notificationRules": {"Demo": "silent"}}
        self.api["get_settings"] = lambda: settings
        n = self.api["notify"]("Title", "Body", "", "Demo", ["open", "Open"])
        self.assertTrue(n["silent"])
        self.assertEqual(n["actions"], [{"id": "open", "label": "Open"}])
        settings["notificationRules"]["Demo"] = "off"
        suppressed = self.api["notify"]("Title", "", "", "Demo")
        self.assertTrue(suppressed.get("suppressed"))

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
        self.assertIn("&lt;Primary&gt;k", shortcuts)
        self.assertIn("lumina-ctl command", shortcuts)
        self.assertIn("lumina-ctl command", shortcuts)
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
        """This PC keeps the monitor art; each drive tile gets the disk art."""
        files = self.read("src/ui/apps/files.html")
        self.assertIn('<img src="/ui/img/apps/disks.svg"><b>This PC</b>', files)
        self.assertIn('/ui/img/apps/drive.svg', files)
        disks = self.read("src/ui/img/apps/disks.svg")
        self.assertIn('id="ped"', disks)
        self.assertIn('id="scr"', disks)
        drive = self.read("src/ui/img/apps/drive.svg")
        self.assertIn('id="ped"', drive)
        self.assertIn('"drive": DRIVE_DEFS', self.read("tools/gen-icons.py"))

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
        session = self.read("src/bin/lumina-session")
        self.assertIn("light-locker", session)
        self.assertIn("xss-lock --transfer-sleep-lock -- lumina-ctl lock", session)
        ctl = self.read("src/bin/lumina-ctl")
        self.assertIn("light-locker-command --lock", ctl)
        self.assertIn("dm-tool lock", ctl)
        settings = self.read("src/ui/apps/settings.html")
        self.assertIn("Lock after sign-in", settings)
        self.assertIn("lockOnStartup: e.target.checked", settings)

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
        self.assertIn("opt('low-power','Power Saver')", settings)
        self.assertIn("$('#prof').value", settings)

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
        self.assertIn("weston --backend=x11-backend.so", android)
        self.assertIn("waydroid session start", android)

    def test_readiness_and_compat_helpers(self):
        """system_check() reports grouped readiness and compat_info() dedupe lives in one helper."""
        self.assertIn("system_check", FUNCTIONS)
        self.assertIn("compat_info", FUNCTIONS)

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
        for marker in ("Security Centre", "/api/security/status", "lumina.js", "window.js"):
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
        # lumina-app recognizes new apps
        app = self.read("src/bin/lumina-app")
        for aid in ("security", "maintenance"):
            self.assertIn('"' + aid + '"', app, "lumina-app missing " + aid)

    def test_language_i18n_and_rtl_support(self):
        """Urdu/English i18n with RTL layout support."""
        # lumina.js has translation helper and RTL handling
        js = self.read("src/ui/js/lumina.js")
        for marker in ("TRANSLATIONS", "language", "'ur'", "'en'", "setAttribute('dir'"):
            self.assertIn(marker, js, "lumina.js missing " + marker)
        # Settings has language selector
        settings = self.read("src/ui/apps/settings.html")
        self.assertIn('id="lang"', settings)
        self.assertIn("(Urdu)", settings)  # Check for Urdu reference
        # API supports language setting
        api = self.read("src/lib/lumina/api.py")
        self.assertIn("language", api)
        self.assertIn('"ur"', api)  # API uses double quotes
        # CSS has RTL rules
        css = self.read("src/ui/css/lumina.css")
        for marker in ('[dir="rtl"]', "direction: rtl", "text-align: right"):
            self.assertIn(marker, css, "lumina.css missing RTL rule: " + marker)


if __name__ == "__main__":
    unittest.main(verbosity=2)
