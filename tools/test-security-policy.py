#!/usr/bin/env python3
"""Stage 1 security policy tests: live/installed separation, trusted lock,
polkit/sudoers privileges, Privacy Centre and verified Security Centre fields.

Pure stdlib; runs on Windows and Linux.
"""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "src/lib/lumina"
API_SRC = (ROOT / "src/lib/lumina/api.py").read_text(encoding="utf-8")


def load_lib(name):
    spec = importlib.util.spec_from_file_location(name, LIB / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


class LiveInstalledPolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policy = load_lib("live_policy")

    def make_root(self, base):
        root = os.path.join(base, "root")
        for d in ("etc/lightdm/lightdm.conf.d", "etc/sudoers.d", "etc/skel/Desktop", "home", "var/lib/lumina"):
            os.makedirs(os.path.join(root, d), exist_ok=True)
        with open(os.path.join(root, "etc/passwd"), "w", encoding="utf-8") as f:
            f.write("root:x:0:0:root:/root:/bin/bash\nfurqan:x:1000:1000:Furqan:/home/furqan:/bin/bash\n")
        with open(os.path.join(root, "etc/lightdm/lightdm.conf.d/50-lumina.conf"), "w", encoding="utf-8") as f:
            f.write("[Seat:*]\ngreeter-session=slick-greeter\nuser-session=lumina\n")
        return root

    def test_clean_installed_root_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp)
            res = self.policy.check_installed_root(root)
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["violations"], [])
            self.assertIsNone(res["autologin"])

    def test_every_live_only_path_is_flagged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp)
            for rel, _reason in self.policy.LIVE_ONLY_PATHS:
                p = os.path.join(root, rel)
                if rel == "home/lumina":
                    os.makedirs(p, exist_ok=True)
                else:
                    os.makedirs(os.path.dirname(p), exist_ok=True)
                    with open(p, "w", encoding="utf-8") as f:
                        f.write("x")
            res = self.policy.check_installed_root(root)
            self.assertFalse(res["ok"])
            flagged = {v["path"] for v in res["violations"]}
            for rel, _ in self.policy.LIVE_ONLY_PATHS:
                if rel == "etc/sudoers.d/lumina":
                    # covered only if present; we created it above
                    pass
                self.assertIn(rel, flagged)

    def test_autologin_requires_explicit_opt_in(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp)
            with open(os.path.join(root, "etc/lightdm/lightdm.conf.d/60-lumina-session.conf"), "w", encoding="utf-8") as f:
                f.write("[Seat:*]\nuser-session=lumina\nautologin-user=furqan\nautologin-user-timeout=0\n")
            res = self.policy.check_installed_root(root)
            self.assertFalse(res["ok"])
            self.assertTrue(any("without explicit user opt-in" in v["reason"] for v in res["violations"]))
            # Now create the opt-in file -> allowed for that user only
            os.makedirs(os.path.join(root, "etc/lumina"), exist_ok=True)
            with open(os.path.join(root, "etc/lumina/autologin-user"), "w", encoding="utf-8") as f:
                f.write("furqan\n")
            res2 = self.policy.check_installed_root(root)
            self.assertTrue(res2["ok"], res2)
            self.assertEqual(res2["autologin"], "furqan")

    def test_live_user_autologin_never_allowed_even_with_opt_in(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp)
            os.makedirs(os.path.join(root, "etc/lumina"), exist_ok=True)
            with open(os.path.join(root, "etc/lumina/autologin-user"), "w", encoding="utf-8") as f:
                f.write("furqan\n")
            with open(os.path.join(root, "etc/lightdm/lightdm.conf.d/60-lumina-session.conf"), "w", encoding="utf-8") as f:
                f.write("[Seat:*]\nautologin-user=lumina\n")
            res = self.policy.check_installed_root(root)
            self.assertFalse(res["ok"])
            self.assertTrue(any("Live demo account" in v["reason"] for v in res["violations"]))

    def test_opt_in_rejects_live_demo_account_and_bad_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp)
            os.makedirs(os.path.join(root, "etc/lumina"), exist_ok=True)
            for bad in ("lumina\n", "root; rm -rf /\n", "Bad Name\n", "\n"):
                with open(os.path.join(root, "etc/lumina/autologin-user"), "w", encoding="utf-8") as f:
                    f.write(bad)
                self.assertIsNone(self.policy.read_autologin_user(root), repr(bad))

    def test_live_demo_account_in_passwd_is_flagged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp)
            with open(os.path.join(root, "etc/passwd"), "a", encoding="utf-8") as f:
                f.write("lumina:x:1000:1000:Lumina Live User:/home/lumina:/bin/bash\n")
            res = self.policy.check_installed_root(root)
            self.assertFalse(res["ok"])
            self.assertTrue(any(v["path"] == "etc/passwd" for v in res["violations"]))


class ConfigScriptContractTests(unittest.TestCase):
    def test_lightdm_base_config_has_no_autologin(self):
        conf = read("system/etc/lightdm/lightdm.conf.d/50-lumina.conf")
        self.assertNotIn("autologin", conf)
        self.assertIn("user-session=lumina", conf)

    def test_live_hook_is_the_only_place_with_live_autologin_and_sudoers(self):
        hook = read("system/usr/lib/live/config/2000-lumina")
        self.assertIn("55-lumina-live.conf", hook)
        self.assertIn("autologin-user=lumina", hook)
        self.assertIn("/etc/sudoers.d/lumina-live", hook)
        self.assertIn("chmod 0440 /etc/sudoers.d/lumina-live", hook)
        self.assertFalse((ROOT / "system/etc/sudoers.d/lumina").exists(),
                         "passwordless sudoers rule must not exist in the shared rootfs")
        self.assertFalse((ROOT / "system/etc/skel/Desktop/Install LuminaOS.desktop").exists(),
                         "installer shortcut must not be copied into installed users' desktops")

    def test_installed_autologin_requires_opt_in(self):
        script = read("system/usr/libexec/lumina/lumina-autologin")
        self.assertIn("OPT_IN=/etc/lumina/autologin-user", script)
        self.assertIn("cleanup_installed", script)
        self.assertIn("if is_live && id -u lumina", script)
        self.assertIn("AUTOLOGIN=", script)
        self.assertIn('[ "$cand" != "lumina" ]', script)
        self.assertIn("grep -vE", script)

    def test_cleanup_script_covers_policy_and_installed_marker(self):
        script = read("src/libexec/lumina-live-cleanup").replace("\\ ", " ")
        policy = load_lib("live_policy")
        for rel, _ in policy.LIVE_ONLY_PATHS:
            if rel == "etc/live":
                self.assertIn("/etc/live", script)
            elif rel.startswith("home/"):
                self.assertIn("/home/lumina", script)
            else:
                self.assertIn("/" + rel, script, "cleanup missing " + rel)
        self.assertIn("userdel -r lumina", script)
        self.assertIn('"$LOG_DIR/installed"', script)
        self.assertIn("autologin-user", script)
        self.assertIn("chmod 0440", script)
        self.assertIn("lumina-live-cleanup", read("system/etc/calamares/modules/lumina-cleanup.conf"))

    def test_build_wires_cleanup_and_never_enables_ai(self):
        build = read("build.sh")
        self.assertIn("lumina-live-cleanup", build)
        self.assertIn("lumina-cleanup.conf", build)
        self.assertIn("calamares-add-cleanup.py", build)
        self.assertNotIn("chmod 0440 \"$CH/etc/sudoers.d/lumina\"", build)
        self.assertNotIn("systemctl enable lumina-ai-service", build)

    def test_calamares_patcher_is_idempotent(self):
        spec = importlib.util.spec_from_file_location("cal_add", ROOT / "tools" / "calamares-add-cleanup.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        sample = """# Calamares settings
modules-search: [ local ]
sequence:
  show:
    - welcome
  exec:
    - partition
    - unpackfs
    - users
  branding: [ debian ]
"""
        out, changed = mod.patch_settings(sample)
        self.assertTrue(changed)
        self.assertIn("lumina-cleanup", out)
        self.assertIn("module: shellprocess", out)
        self.assertIn("config: lumina-cleanup.conf", out)
        # Calamares 3.3 sequences take instance keys, not inline mappings.
        self.assertIn("    - shellprocess@lumina-cleanup\n", out)
        self.assertIn("instances:\n- id: lumina-cleanup\n  module: shellprocess\n  config: lumina-cleanup.conf\n", out)
        # Declared before the sequence and before branding
        self.assertLess(out.index("instances:"), out.index("sequence:"))
        self.assertLess(out.index("lumina-cleanup"), out.index("branding:"))
        out2, changed2 = mod.patch_settings(out)
        self.assertFalse(changed2)
        self.assertEqual(out2, out)

    def test_calamares_patcher_handles_debian13_column0_exec(self):
        spec = importlib.util.spec_from_file_location("cal_add", ROOT / "tools" / "calamares-add-cleanup.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        fixture = read("tools/fixtures/calamares-settings-debian-13.0.13.conf")
        self.assertIn("\n- exec:\n", fixture)
        out, changed = mod.patch_settings(fixture)
        self.assertTrue(changed)
        self.assertNotIn("/n", out)
        self.assertIn("instances:\n- id: lumina-cleanup\n  module: shellprocess\n  config: lumina-cleanup.conf\n", out)
        cleanup_at = out.index("  - shellprocess@lumina-cleanup\n")
        self.assertLess(cleanup_at, out.index("  - umount\n"),
                        "cleanup must run before umount (it chroots into the target)")
        self.assertLess(out.index("  - umount\n"), out.index("\n- show:\n", cleanup_at))
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML is not installed; cannot parse the patched settings.conf")
        doc = yaml.safe_load(out)
        self.assertEqual(doc["instances"],
                         [{"id": "lumina-cleanup", "module": "shellprocess",
                           "config": "lumina-cleanup.conf"}])
        seq = doc["sequence"]
        exec_items = [item["exec"] for item in seq if isinstance(item, dict) and "exec" in item]
        self.assertEqual(len(exec_items), 1)
        self.assertEqual(exec_items[0][-2:], ["shellprocess@lumina-cleanup", "umount"])
        self.assertEqual([item["show"] for item in seq if isinstance(item, dict) and "show" in item],
                         [["welcome", "locale", "keyboard", "partition", "users", "summary"], ["finished"]])
        self.assertEqual(doc["branding"], "debian")
        out2, changed2 = mod.patch_settings(out)
        self.assertFalse(changed2)
        self.assertEqual(out2, out)
        with self.assertRaises(SystemExit):
            mod.patch_settings("sequence:\n  show:\n    - welcome\n")

    def test_calamares_media_sources_stripped_for_offline_install(self):
        spec = importlib.util.spec_from_file_location(
            "cal_nomedia", ROOT / "tools" / "calamares-no-media-sources.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        fixture = read("tools/fixtures/calamares-settings-debian-13.0.13.conf")
        out, changed = mod.strip_settings(fixture)
        self.assertTrue(changed)
        for step in ("sources-media", "sources-media-unmount", "sources-final"):
            self.assertNotIn("  - " + step + "\n", out)
        self.assertIn("  - unpackfs\n", out)
        self.assertIn("  - umount\n", out)
        out2, changed2 = mod.strip_settings(out)
        self.assertFalse(changed2)
        self.assertEqual(out2, out)
        with self.assertRaises(SystemExit):
            mod.strip_settings("sequence:\n  show:\n    - welcome\n")
        build = read("build.sh")
        self.assertIn("calamares-no-media-sources.py", build)
        self.assertIn("calamares-desktop-icon.desktop", build)
        self.assertIn("chmod 0644 /boot/grub/grub.cfg", build)
        self.assertNotIn("build-manifest.py sbom /usr/share/lumina/sbom.json >/dev/null 2>&1 || true", build)
        self.assertIn('sha256sum "$(basename "$OUT")"', build)

    def test_installer_tools_and_offline_package_removal(self):
        pkgs = read("packages.list")
        for tool in ("e2fsprogs", "dosfstools", "squashfs-tools", "xfsprogs"):
            self.assertIn("\n" + tool + "\n", pkgs, "installer tool missing from packages.list: " + tool)
        conf = read("system/etc/calamares/modules/packages.conf")
        for installed in ("live-boot", "live-boot-initramfs-tools", "live-config",
                          "live-config-systemd", "calamares-settings-debian"):
            self.assertIn("'" + installed + "'", conf)
        for absent in ("live-boot-doc", "live-config-doc", "live-tools",
                       "live-task-localisation", "live-task-recommended"):
            self.assertNotIn(absent, conf, "packages.conf lists uninstalled package: " + absent)


class PolkitPrivilegeTests(unittest.TestCase):
    def test_polkit_rules_do_not_grant_manage_units(self):
        rules = read("system/usr/share/polkit-1/rules.d/49-lumina.rules")
        # No rule code may return YES for manage-units (StartTransientUnit -> root)
        self.assertNotIn('action.id === "org.freedesktop.systemd1.manage-units"', rules)
        code_lines = [l for l in rules.splitlines() if not l.strip().startswith("//")]
        code = "\n".join(code_lines)
        self.assertNotIn("manage-units", code)
        self.assertIn("!subject.local || !subject.active || !subject.session", rules)
        self.assertIn("allow.indexOf(action.id) !== -1", rules)
        # every allowed action must be an exact quoted org.freedesktop id inside allow list
        allow_block = rules.split("var allow = [", 1)[1].split("];", 1)[0]
        allowed = __import__("re").findall(r'"(org\.freedesktop\.[^"]+)"', allow_block)
        self.assertTrue(allowed)
        for a in allowed:
            self.assertRegex(a, r"^org\.freedesktop\.[A-Za-z0-9_.-]+$")
            self.assertNotIn("systemd1", a)
            self.assertNotIn("packagekit", a)

    def test_pkg_polkit_action_requires_admin_auth(self):
        pol = read("system/usr/share/polkit-1/actions/org.luminaos.pkg.policy")
        self.assertIn("auth_admin", pol)
        self.assertNotIn("<allow_active>yes</allow_active>", pol)
        self.assertIn("org.luminaos.pkg", pol)
        self.assertIn("/usr/libexec/lumina/lumina-pkg", pol)

    def test_pkg_polkit_action_keeps_display_for_pkexec(self):
        # pkexec strips DISPLAY/XAUTHORITY unless the action allows GUI; without
        # it lumina-pkg's desktop-session guard refuses every installed-system
        # Store install and Update Centre run (exit 13).
        pol = read("system/usr/share/polkit-1/actions/org.luminaos.pkg.policy")
        self.assertIn('key="org.freedesktop.policykit.exec.allow_gui">true<', pol)


class PrivacyCentreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.privacy = load_lib("privacy")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="lumina-priv-")
        self.addCleanup(self.tmp.cleanup)
        self.home = os.path.join(self.tmp.name, "home")
        self.cache = os.path.join(self.home, ".cache", "lumina")
        self.conf = os.path.join(self.home, ".config", "lumina")
        for d in (self.cache, self.conf, os.path.join(self.home, ".local", "share"),
                  os.path.join(self.cache, "thumbs"), os.path.join(self.cache, "clipboard"),
                  os.path.join(self.home, "Pictures", "Screenshots")):
            os.makedirs(d, exist_ok=True)
        self._write(os.path.join(self.home, ".local/share/recently-used.xbel"),
                    '<xbel><bookmark href="file:///a"/><bookmark href="file:///b"/></xbel>')
        self._write(os.path.join(self.cache, "clipboard", "history"), "secret1\nsecret2\n")
        self._write(os.path.join(self.conf, "notifications.json"), json.dumps([{"t": 1}, {"t": 2}, {"t": 3}]))
        self._write(os.path.join(self.conf, "drafts.json"), json.dumps({"a": "draft"}))
        self._write(os.path.join(self.cache, "thumbs", "x.jpg"), "jpeg")
        self._write(os.path.join(self.cache, "store-history.json"), json.dumps([{"a": 1}]))
        self._write(os.path.join(self.cache, "update-history.json"), json.dumps([{"a": 1}]))
        self._write(os.path.join(self.cache, "audit.log"), "line1\nline2\n")
        self._write(os.path.join(self.home, "lumina-diagnostics-1.json"), "{}")
        self._write(os.path.join(self.home, ".cache", "lumina-shell.log"), "log")
        self._write(os.path.join(self.home, ".cache", "lumina-shell.log.1"), "old log")
        self._write(os.path.join(self.home, "Pictures", "Screenshots", "shot.png"), "png")

    def _write(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def test_report_lists_all_traces_with_counts(self):
        rep = self.privacy.build_report(self.home, self.cache, self.conf, {})
        self.assertTrue(rep["ok"])
        by = {i["key"]: i for i in rep["items"]}
        self.assertEqual(by["recent_files"]["count"], 2)
        self.assertEqual(by["clipboard"]["count"], 2)
        self.assertEqual(by["notifications"]["count"], 3)
        self.assertEqual(by["drafts"]["count"], 1)
        self.assertEqual(by["screenshots"]["count"], 1)
        self.assertFalse(by["screenshots"]["clearable"])
        self.assertFalse(by["search_history"]["exists"])
        self.assertIn("Not stored", by["search_history"]["note"])
        self.assertTrue(by["clipboard"]["enabled"])
        self.assertIn("camera", rep["notAvailable"])
        self.assertNotIn("notEnforceable", rep)
        self.assertNotIn("policy", rep)
        self.assertEqual(len(rep["controls"]), 3)
        self.assertNotIn("score", rep)
        self.assertNotIn("percentage", json.dumps(rep).lower())

    def test_clear_removes_selected_trace_only(self):
        called = []
        r = self.privacy.clear_trace("clipboard", self.home, self.cache, self.conf,
                                     callbacks={"clipboard": lambda: called.append("cb")})
        self.assertTrue(r["ok"])
        self.assertEqual(called, ["cb"])
        with open(os.path.join(self.cache, "clipboard", "history")) as f:
            self.assertEqual(f.read(), "")
        rep = self.privacy.build_report(self.home, self.cache, self.conf, {})
        by = {i["key"]: i for i in rep["items"]}
        self.assertFalse(by["clipboard"]["exists"])
        self.assertTrue(by["recent_files"]["exists"])  # untouched

    def test_clear_all_clearable_traces(self):
        called = []
        for key in ("recent_files", "clipboard", "notifications", "drafts", "thumbnails",
                    "store_history", "update_history", "diagnostics_exports", "audit_log", "crash_logs"):
            r = self.privacy.clear_trace(key, self.home, self.cache, self.conf,
                                         callbacks={"audit_log": lambda: called.append("audit"),
                                                    "recent_files": lambda: called.append("recent")})
            self.assertTrue(r["ok"], (key, r))
        self.assertEqual(called, ["recent", "audit"])
        rep = self.privacy.build_report(self.home, self.cache, self.conf, {})
        for item in rep["items"]:
            if item["clearable"]:
                self.assertFalse(item["exists"], item["key"])
        # Drafts stay a JSON list so Notepad and /api/drafts keep reading them.
        with open(os.path.join(self.conf, "drafts.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), [])
        # The rotated shell log is cleared with the rest.
        self.assertFalse(os.path.exists(os.path.join(self.home, ".cache", "lumina-shell.log.1")))
        # Screenshots are personal files and must remain
        self.assertTrue(os.path.exists(os.path.join(self.home, "Pictures", "Screenshots", "shot.png")))

    def test_non_clearable_and_unknown_rejected(self):
        for key in ("screenshots", "search_history", "nope", ""):
            r = self.privacy.clear_trace(key, self.home, self.cache, self.conf)
            self.assertFalse(r["ok"], key)
        self.assertTrue(os.path.exists(os.path.join(self.home, "Pictures", "Screenshots", "shot.png")))

    def test_settings_toggles_reflected(self):
        rep = self.privacy.build_report(self.home, self.cache, self.conf,
                                        {"privacyClipboard": False, "privacyThumbnails": False})
        by = {i["key"]: i for i in rep["items"]}
        self.assertFalse(by["clipboard"]["enabled"])
        self.assertFalse(by["thumbnails"]["enabled"])


class SecurityStatusContractTests(unittest.TestCase):
    def test_verified_status_fields_and_required_checks(self):
        for needle in ('"status": status or', '"meaning": meaning', '"why": why',
                       '"how": how or detail', '"action": action', '"admin": bool(admin)'):
            self.assertIn(needle, API_SRC)
        for check in ("System security updates", "Firewall (UFW)", "Disk encryption", "Session lock",
                      "Secure Boot", "Software sources", "Backups", "Recovery"):
            self.assertIn(check, API_SRC)
        self.assertIn("no arbitrary security percentage is produced", API_SRC)
        self.assertIn("No arbitrary \"security percentage\"", API_SRC)
        # No numeric percentage claim field
        self.assertNotIn('"score"', API_SRC)

    def test_security_centre_renders_why_and_how(self):
        html = read("src/ui/apps/security.html")
        for needle in ("c.meaning", "c.why", "c.how", "c.action", "c.admin"):
            self.assertIn(needle, html)

    def test_privacy_routes_and_gating_wired(self):
        self.assertIn('if p == "/api/privacy/report":', API_SRC)
        self.assertIn('if p == "/api/privacy/clear":', API_SRC)
        self.assertIn('if p == "/api/live-policy":', API_SRC)
        self.assertIn("privacyThumbnails", API_SRC)
        self.assertIn("privacyClipboard", API_SRC)
        self.assertIn("privacyDiagnostics", API_SRC)
        self.assertIn("logsIncluded", API_SRC)
        # Diagnostics omit logs unless the user opts in
        m = API_SRC.split("def diagnostics_export():", 1)[1].split("\ndef ", 1)[0]
        self.assertIn('s.get("privacyDiagnostics", False)', m)
        self.assertIn("tail_text(AUDIT_FILE) if include_logs else None", m)
        # Both preview caches honour the thumbnails switch.
        thumb = API_SRC.split('if p == "/api/fs/thumb":', 1)[1].split('if p == "/api/fs/read":', 1)[0]
        self.assertIn('get_settings().get("privacyThumbnails", True)', thumb)
        prev = API_SRC.split('if p == "/api/wallpaper/preview":', 1)[1].split('if p == "/api/wallpaper/blur":', 1)[0]
        self.assertIn('get_settings().get("privacyThumbnails", True)', prev)
        # Clearing the audit log drops buffered lines too, so old entries cannot reappear.
        clear = API_SRC.split('if p == "/api/privacy/clear":', 1)[1].split("return self._send(404", 1)[0]
        self.assertIn('"audit_log": _clear_audit', clear)
        self.assertIn("_AUDIT_BUF.clear()", clear)

    def test_real_lock_does_not_depend_on_shell(self):
        m = API_SRC.split("def real_session_lock():", 1)[1].split("\ndef pam_auth", 1)[0]
        self.assertIn("light-locker-command", m)
        self.assertIn("dm-tool", m)
        self.assertNotIn("HUB.emit", m)
        self.assertIn("def _request_real_lock", read("src/bin/lumina-shell"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
