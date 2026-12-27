#!/usr/bin/env python3
"""Stage 4 tests: Debian packages, signed repo prototype, Update Centre,
installer user policy and live-only package separation."""
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "src/lib/lumina"


def load_lib(name):
    spec = importlib.util.spec_from_file_location(name, LIB / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


import sys


class UpdateCentreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.up = load_lib("updates")

    def test_channels_honest_about_unconfigured(self):
        info = self.up.channel_info({"updateChannel": "stable", "dataSaver": True})
        self.assertEqual(info["current"], "stable")
        by = {c["id"]: c for c in info["channels"]}
        self.assertTrue(by["stable"]["configured"])
        self.assertFalse(by["beta"]["configured"])
        self.assertFalse(by["development"]["configured"])
        self.assertNotIn("Stage", by["beta"]["description"])
        self.assertIn("not available", by["beta"]["description"].lower())
        self.assertTrue(info["securityUpdatesAlwaysVisible"])
        self.assertTrue(info["dataSaver"])

    def test_check_updates_parses_simulation_and_security(self):
        sim = """Reading package lists...
The following packages will be upgraded:
  libfoo1 linux-image-amd64
2 upgraded, 0 newly installed, 0 to remove and 0 not upgraded.
Inst libfoo1 [1.0] (1.1 Debian:trixie/stable [amd64])
Inst linux-image-amd64 [6.12.1] (6.12.9 Debian:trixie-security/stable [amd64])
Need to get 24.7 MB of archives.
After this operation, 1,024 kB of additional disk space will be used."""
        sh = lambda cmd, timeout=10, inp=None: ""
        sh_rc = lambda cmd, timeout=20, inp=None: (0, sim)
        r = self.up.check_updates(sh, sh_rc, force=True, cache_ttl=0)
        self.assertTrue(r["ok"])
        self.assertEqual(r["count"], 2)
        self.assertEqual(r["securityCount"], 1)
        self.assertEqual(r["downloadSize"], "24.7 MB")
        by = {u["name"]: u for u in r["updates"]}
        self.assertEqual(by["libfoo1"]["to"], "1.1")
        self.assertFalse(by["libfoo1"]["security"])
        self.assertTrue(by["linux-image-amd64"]["security"])
        self.assertIn("simulation only", r["note"].lower())

    def test_check_updates_offline_honest(self):
        sh = lambda cmd, timeout=10, inp=None: ""
        sh_rc = lambda cmd, timeout=20, inp=None: (100, "")
        r = self.up.check_updates(sh, sh_rc, force=True, cache_ttl=0)
        self.assertFalse(r["ok"])
        self.assertEqual(r["updates"], [])
        self.assertEqual(r["count"], 0)
        self.assertIn("offline", r["error"].lower())

    def test_security_list_detection_marks_security_updates(self):
        sim = "Inst foo [1.0] (1.1 Debian:trixie/stable [amd64])\nNeed to get 1 MB of archives."
        sh = lambda cmd, timeout=10, inp=None: ""
        sh_rc = lambda cmd, timeout=20, inp=None: (0, sim)
        orig = self.up._security_packages
        self.up._security_packages = lambda: {"foo"}
        try:
            r = self.up.check_updates(sh, sh_rc, force=True, cache_ttl=0)
            self.assertTrue(r["updates"][0]["security"])
        finally:
            self.up._security_packages = orig

    def test_check_updates_print_uris_size_and_data_saver(self):
        sim = "Inst foo [1.0] (1.1 Debian:trixie/stable [amd64])\n"
        uris = ("Reading package lists...\n"
                "Need to get 43.0 MB of archives.\n"
                "'http://deb.debian.org/debian/pool/main/f/foo/foo_1.1_amd64.deb' foo_1.1_amd64.deb 45088768 SHA256:abc\n")
        calls = []
        def sh_rc(cmd, timeout=20, inp=None):
            calls.append(cmd)
            if "--print-uris" in cmd:
                return 0, uris
            return 0, sim
        r = self.up.check_updates(lambda *a, **k: "", sh_rc, force=True, cache_ttl=0,
                                  settings={"dataSaver": True})
        self.assertTrue(r["ok"])
        self.assertEqual(r["downloadSize"], "43.0 MB")
        self.assertTrue(r["dataSaver"])
        self.assertTrue(any("--print-uris" in c for c in calls))
        # Per-file byte sizes are summed when APT omits the summary line.
        uris2 = ("'http://example/a.deb' a.deb 1048576 SHA256:a\n"
                 "'http://example/b.deb' b.deb 2097152 SHA256:b\n")
        def sh_rc2(cmd, timeout=20, inp=None):
            return (0, uris2) if "--print-uris" in cmd else (0, sim)
        r2 = self.up.check_updates(lambda *a, **k: "", sh_rc2, force=True, cache_ttl=0,
                                   settings={"dataSaver": False})
        self.assertEqual(r2["downloadSize"], "3.0 MB")
        self.assertFalse(r2["dataSaver"])
        # Cached results still reflect the current Data Saver setting.
        cached = self.up.check_updates(lambda *a, **k: "", sh_rc2, force=False, cache_ttl=60,
                                       settings={"dataSaver": True})
        self.assertTrue(cached.get("cached"))
        self.assertTrue(cached["dataSaver"])


class PackagingContracts(unittest.TestCase):
    def test_package_build_script_covers_starter_set(self):
        s = (ROOT / "packaging/build-packages.sh").read_text(encoding="utf-8")
        for pkg in ("lumina-core", "lumina-shell", "lumina-ui", "lumina-apps",
                    "lumina-live-config", "lumina-desktop"):
            self.assertIn(pkg, s)
        self.assertIn("dpkg-deb", s)
        self.assertIn("--root-owner-group", s)
        self.assertIn("DEBIAN/control", s)
        self.assertIn("md5sums", s)
        self.assertIn("md5sum", s)
        # live-only config isolated into its own package
        self.assertIn("2000-lumina", s)
        self.assertIn("lumina-live-config", s)
        self.assertIn("lumina-rescue", s)
        self.assertIn("org.luminaos.pkg.policy", s)
        self.assertIn("49-lumina.rules", s)
        # LightDM drop-in must land in lightdm.conf.d/, not flat /etc/lightdm/
        self.assertIn('"$ROOT/system/etc/lightdm/lightdm.conf.d/50-lumina.conf" \\\n'
                      '               "$SHELL_DIR/etc/lightdm/lightdm.conf.d/"', s)
        self.assertIn('install -m 644 "$ROOT/system/etc/lightdm/slick-greeter.conf" "$SHELL_DIR/etc/lightdm/"', s)

    def test_repo_builder_signs_metadata_and_warns_when_unsigned(self):
        s = (ROOT / "tools/build-repo.sh").read_text(encoding="utf-8")
        for needle in ("dpkg-scanpackages", "Release.gpg", "InRelease", "SHA256:",
                       "LUMINA_REPO_GPG_KEY", "UNSIGNED", "signed-by=", "gpg --batch"):
            self.assertIn(needle, s)

    def test_installer_user_policy_disables_autologin(self):
        conf = (ROOT / "system/etc/calamares/modules/users.conf").read_text(encoding="utf-8")
        self.assertIn("doAutologin: false", conf)
        self.assertIn("sudoersGroup: sudo", conf)
        self.assertIn("vboxadd", conf)
        build = (ROOT / "build.sh").read_text(encoding="utf-8")
        self.assertIn("users.conf", build)
        self.assertIn("lumina-cleanup.conf", build)

    def test_update_centre_integration(self):
        app = (ROOT / "src/ui/apps/updates.html").read_text(encoding="utf-8")
        for needle in ("/api/updates/check", "/api/updates/info", "/api/update/install",
                       "/api/update/recover", "/api/update/auto", "Create a personal backup first",
                       "Security", "Download size"):
            self.assertIn(needle, app)
        # Install outcome comes from the real job state, not a missing ok key
        self.assertIn("L.on('job', onJob)", app)
        self.assertIn("/api/store/jobs", app)
        self.assertIn("j.state === 'done'", app)
        self.assertIn("j.state === 'failed'", app)
        self.assertNotIn("r && r.ok ? 'Update finished.'", app)
        api = (LIB / "api.py").read_text(encoding="utf-8")
        self.assertIn('"/api/updates/check"', api)
        self.assertIn('"/api/updates/info"', api)
        self.assertIn("_updates.check_updates", api)
        self.assertTrue((ROOT / "src/ui/img/apps/updates.svg").is_file())
        desktop = (ROOT / "src/data/applications/lumina-updates.desktop").read_text(encoding="utf-8")
        self.assertIn("Exec=lumina-app updates", desktop)
        self.assertIn('"updates": (1000, 700)', (ROOT / "src/bin/lumina-app").read_text(encoding="utf-8"))
        self.assertIn("Open Update Centre", (ROOT / "src/ui/apps/settings.html").read_text(encoding="utf-8"))

    def test_live_only_config_is_in_separate_spec_and_package(self):
        policy = load_lib("live_policy")
        pkg = (ROOT / "packaging/build-packages.sh").read_text(encoding="utf-8")
        self.assertIn("lumina-live-config", pkg)
        self.assertIn("/etc/live/config.conf.d", pkg)
        # live_cleanup must remove live-only paths from installed root
        cleanup = (ROOT / "src/libexec/lumina-live-cleanup").read_text(encoding="utf-8")
        self.assertIn("remove_path /etc/lightdm/lightdm.conf.d/55-lumina-live.conf", cleanup)
        self.assertIn("remove_path /etc/sudoers.d/lumina-live", cleanup)
        self.assertIn("remove_path /etc/live", cleanup)
        self.assertIn("remove_path /home/lumina", cleanup)
        self.assertTrue((ROOT / "docs/PACKAGING.md").is_file())
        # Every live-only entry is a relative path with a documented reason.
        for rel, reason in policy.LIVE_ONLY_PATHS:
            self.assertIsInstance(rel, str)
            self.assertIsInstance(reason, str)
            self.assertTrue(rel and not rel.startswith("/") and ".." not in rel.split("/"), rel)
            self.assertTrue(reason.strip(), rel)
        self.assertEqual([x["path"] for x in policy.describe()["liveOnly"]],
                         [p for p, _ in policy.LIVE_ONLY_PATHS])
        # Real check_installed_root behaviour on a temporary root tree.
        with tempfile.TemporaryDirectory(prefix="lumina-live-policy-") as tmp:
            self.assertTrue(policy.check_installed_root(tmp)["ok"])
            os.makedirs(os.path.join(tmp, "etc/sudoers.d"), exist_ok=True)
            with open(os.path.join(tmp, "etc/sudoers.d/lumina-live"), "w", encoding="utf-8") as f:
                f.write("lumina ALL=(root) NOPASSWD: /usr/libexec/lumina/lumina-pkg\n")
            dirty = policy.check_installed_root(tmp)
            self.assertFalse(dirty["ok"])
            self.assertIn("etc/sudoers.d/lumina-live", [v["path"] for v in dirty["violations"]])
        with tempfile.TemporaryDirectory(prefix="lumina-live-autologin-") as tmp:
            os.makedirs(os.path.join(tmp, "etc/lightdm/lightdm.conf.d"), exist_ok=True)
            with open(os.path.join(tmp, "etc/lightdm/lightdm.conf.d/60-lumina-session.conf"), "w", encoding="utf-8") as f:
                f.write("[Seat:*]\nautologin-user=alice\n")
            self.assertFalse(policy.check_installed_root(tmp)["ok"], "autologin without opt-in is a violation")
            os.makedirs(os.path.join(tmp, "etc/lumina"), exist_ok=True)
            with open(os.path.join(tmp, "etc/lumina/autologin-user"), "w", encoding="utf-8") as f:
                f.write("alice\n")
            self.assertTrue(policy.check_installed_root(tmp)["ok"], "explicit opt-in allows autologin")
            with open(os.path.join(tmp, "etc/lightdm/lightdm.conf.d/60-lumina-session.conf"), "w", encoding="utf-8") as f:
                f.write("[Seat:*]\nautologin-user=lumina\n")
            self.assertFalse(policy.check_installed_root(tmp)["ok"], "live demo account is never allowed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
