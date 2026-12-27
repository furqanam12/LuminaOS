#!/usr/bin/env python3
"""Stage 5 tests: Store verification records, Compatibility Centre, hardware
certification database, and built-in application quality gates."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "src/lib/lumina"
API = (LIB / "api.py").read_text(encoding="utf-8")


def load_lib(name):
    spec = importlib.util.spec_from_file_location(name, LIB / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = load_lib("catalog")

    def sample_catalog(self):
        return {"apps": [
            {"id": "firefox-esr", "name": "Firefox", "pkg": "firefox-esr", "kind": "apt",
             "category": "internet", "desc": "Browser", "installed": True},
            {"id": "gimp", "name": "GIMP", "pkg": "org.gimp.GIMP", "kind": "flatpak",
             "category": "graphics", "desc": "Editor", "installed": False},
            {"id": "android", "name": "Android apps", "pkg": "waydroid", "kind": "android",
             "category": "dev", "desc": "APK", "installed": False},
        ], "categories": []}

    def test_store_verification_records_honest_unknowns(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = self.cat.enrich_catalog(self.sample_catalog(), tmp, live=False)
            self.assertEqual(len(c["apps"]), 3)
            by = {a["id"]: a for a in c["apps"]}
            ff = by["firefox-esr"]["verification"]
            self.assertEqual(ff["publisher"], "Mozilla")
            self.assertEqual(ff["packageType"], "APT")
            self.assertEqual(ff["architecture"], "amd64")
            self.assertEqual(ff["compatibility"], "Native Linux")
            self.assertIsNone(ff["installedSize"])
            self.assertIsNone(ff["license"])
            self.assertIsNone(ff["verificationDate"])
            self.assertFalse(ff["verified"])
            self.assertEqual(by["gimp"]["verification"]["compatibility"], "Flatpak")
            self.assertEqual(by["android"]["verification"]["compatibility"], "Experimental")
            self.assertIn("binder", by["android"]["verification"]["knownLimitations"])
            # Live session must mark Android Unsupported
            c_live = self.cat.enrich_catalog(self.sample_catalog(), tmp, live=True)
            self.assertEqual([a for a in c_live["apps"] if a["id"] == "android"][0]["verification"]["compatibility"],
                             "Unsupported")
            self.assertIn("verificationPolicy", c)

    def test_store_verification_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "store-verification.json"), "w", encoding="utf-8") as f:
                json.dump({"firefox-esr": {"publisher": "Mozilla Corporation", "installedSize": "72 MB",
                                           "license": "MPL-2.0", "compatibility": "Verified on LuminaOS",
                                           "verificationDate": "2026-12-23"}}, f)
            c = self.cat.enrich_catalog(self.sample_catalog(), tmp, live=False)
            v = [a for a in c["apps"] if a["id"] == "firefox-esr"][0]["verification"]
            self.assertEqual(v["publisher"], "Mozilla Corporation")
            self.assertEqual(v["installedSize"], "72 MB")
            self.assertEqual(v["license"], "MPL-2.0")
            self.assertTrue(v["verified"])

    def test_parse_mimeapps(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "mimeapps.list")
            with open(p, "w", encoding="utf-8") as f:
                f.write("[Default Applications]\ntext/plain=org.gnome.gedit.desktop;\n"
                        "image/png=lumina-photos.desktop;eog.desktop;\n[Added Associations]\ntext/plain=foo.desktop;\n")
            m = self.cat.parse_mimeapps(p)
            self.assertEqual(m["text/plain"], ["org.gnome.gedit.desktop"])
            self.assertEqual(m["image/png"], ["lumina-photos.desktop", "eog.desktop"])

    def test_compat_overview_and_gating(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = self.cat.compat_overview({"apt": True, "wine": True, "flatpak": True, "binder": False,
                                          "waydroid": False, "weston": False}, tmp, live=False)
            self.assertEqual(c["statuses"]["linux"], "Verified")
            self.assertEqual(c["statuses"]["wine"], "Unknown")
            self.assertEqual(c["statuses"]["android"], "Unsupported")
            self.assertFalse(c["androidGate"]["supported"])
            self.assertTrue(any("binder" in r for r in c["androidGate"]["reasons"]))
            self.assertEqual(len(c["statusLegend"]), 5)
            no_apt = self.cat.compat_overview({"apt": False}, tmp, live=False)
            self.assertEqual(no_apt["statuses"]["linux"], "Unknown")
            missing_apt = self.cat.compat_overview({}, tmp, live=False)
            self.assertEqual(missing_apt["statuses"]["linux"], "Unknown")
            ok = self.cat.compat_overview({"apt": True, "binder": True, "waydroid": True,
                                           "waydroidImage": True, "weston": True}, tmp, live=False)
            self.assertTrue(ok["androidGate"]["supported"])
            self.assertTrue(ok["androidGate"]["ready"])
            self.assertEqual(ok["statuses"]["android"], "Experimental")
            # Waydroid + Weston + binder without the Android image is not ready yet.
            no_image = self.cat.compat_overview({"apt": True, "binder": True, "waydroid": True,
                                                 "waydroidImage": False, "weston": True}, tmp, live=False)
            self.assertTrue(no_image["androidGate"]["supported"])
            self.assertTrue(no_image["androidGate"]["canSetup"])
            self.assertFalse(no_image["androidGate"]["ready"])
            self.assertTrue(any("image" in r.lower() for r in no_image["androidGate"]["pending"]))
            self.assertEqual(no_image["statuses"]["android"], "Unknown")
            # Setup is enabled when binder is present and not live, even before
            # Waydroid/Weston are installed (the wizard installs them).
            setup = self.cat.compat_overview({"apt": True, "binder": True, "waydroid": False,
                                              "weston": False}, tmp, live=False)
            self.assertTrue(setup["androidGate"]["supported"])
            self.assertTrue(setup["androidGate"]["canSetup"])
            self.assertFalse(setup["androidGate"]["ready"])
            self.assertEqual(setup["androidGate"]["reasons"], [])
            self.assertTrue(any("Waydroid" in r for r in setup["androidGate"]["pending"]))
            self.assertTrue(any("Weston" in r for r in setup["androidGate"]["pending"]))
            self.assertEqual(setup["statuses"]["android"], "Unknown")
            live = self.cat.compat_overview({"apt": True, "binder": True, "waydroid": True,
                                             "waydroidImage": True, "weston": True}, tmp, live=True)
            self.assertFalse(live["androidGate"]["supported"])
            self.assertTrue(any("live" in r.lower() for r in live["androidGate"]["reasons"]))
            bad = self.cat.add_compat_profile({"name": "App", "status": "Guaranteed"}, tmp)
            self.assertFalse(bad["ok"])
            good = self.cat.add_compat_profile({"name": "Notepad++", "status": "Mostly functional",
                                                "wineVersion": "9.0", "notes": "Menus work"}, tmp)
            self.assertTrue(good["ok"])
            c2 = self.cat.compat_overview({}, tmp, live=False)
            self.assertEqual(len(c2["profiles"]), 1)
            self.assertIn("format", self.cat.compat_report({}, tmp))
            self.assertNotIn("api_key", json.dumps(self.cat.compat_report({}, tmp)))

    def test_hardware_certification_18_fields_and_5_levels(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = self.cat.load_hw_db(tmp)
            self.assertEqual(len(db["fields"]), 18)
            self.assertEqual(len(db["levels"]), 5)
            self.assertEqual(db["records"], [])
            self.assertIn("not verification", db["policy"].lower())
            self.assertIn("No physical hardware", db["note"])
            self.assertIn("kernel", db["collectedLocal"])
            rec = {"certificationLevel": "Verified",
                   **{k: "tested" for k in self.cat.HW_FIELDS}}
            bad = self.cat.validate_hw_record({"certificationLevel": "Verified", "manufacturer": "Dell"})
            self.assertFalse(bad["ok"])
            self.assertIn("Missing required", bad["error"])
            bad2 = self.cat.validate_hw_record(rec)
            self.assertFalse(bad2["ok"])  # "tested" is not a successful installation result
            rec["installationResult"] = "Passed"
            rec["suspendResult"] = "Passed"
            rec["batteryResult"] = "Passed"
            self.assertTrue(self.cat.validate_hw_record(rec)["ok"])
            added = self.cat.add_hw_record(rec, tmp)
            self.assertTrue(added["ok"])
            self.assertEqual(len(self.cat.load_hw_db(tmp)["records"]), 1)


class Stage5UIContracts(unittest.TestCase):
    def test_store_detail_and_offline(self):
        s = (ROOT / "src/ui/apps/store.html").read_text(encoding="utf-8")
        for needle in ("v.publisher", "v.source", "v.packageType", "v.architecture",
                       "v.installedSize", "v.license", "v.compatibility", "v.verificationDate",
                       "v.knownLimitations", "Store catalogue unavailable while offline",
                       "Compatibility notice"):
            self.assertIn(needle, s)
        self.assertIn('"/api/store"', API)
        self.assertIn("_catalog.enrich_catalog", API)

    def test_compat_centre_ui(self):
        s = (ROOT / "src/ui/apps/compat.html").read_text(encoding="utf-8")
        for needle in ("Compatibility Centre", "/api/compat/centre", "/api/compat/profiles",
                       "/api/compat/report", "androidGate", "fileAssociations", "statusLegend",
                       "btn.disabled = !gate.supported"):
            self.assertIn(needle, s)
        for needle in ('"/api/compat/centre"', '"/api/compat/profiles"', '"/api/compat/report"',
                       '"/api/hardware/certification"'):
            self.assertIn(needle, API)

    def test_compat_setup_reports_honest_result(self):
        self.assertIn('"error": "Unknown compatibility setup action."', API)
        self.assertIn("Darling is not bundled with LuminaOS", API)
        self.assertNotIn('notify("macOS Darling Layer"', API)
        self.assertIn('"started": True', API)
        self.assertIn("Administrator permission may have been cancelled.", API)

    def test_files_large_directory_protection(self):
        s = (ROOT / "src/ui/apps/files.html").read_text(encoding="utf-8")
        for needle in ("fileLimit = 200", "FILE_STEP", "const shown = list.slice(0, fileLimit)",
                       "Load ", "loadmore", "ct._list = shown"):
            self.assertIn(needle, s)

    def test_taskmgr_honest_grouping_and_export(self):
        s = (ROOT / "src/ui/apps/taskmgr.html").read_text(encoding="utf-8")
        for needle in ("tr('tm.hist_lumina', 'Lumina Desktop & web content')", "shared", "approximate",
                       "expdiag", "/api/diagnostics/export", "Measuring…"):
            self.assertIn(needle, s)

    def test_settings_recovery_ui_and_api(self):
        s = (ROOT / "src/ui/apps/settings.html").read_text(encoding="utf-8")
        for needle in ("/api/settings/revisions", "/api/settings/restore", "/api/settings/import",
                       "/api/settings/reset", "Restore default settings", "Import settings"):
            self.assertIn(needle, s)
        for needle in ('"/api/settings/revisions"', '"/api/settings/restore"',
                       '"/api/settings/import"', '"/api/settings/reset"'):
            self.assertIn(needle, API)

    def test_hw_cert_cli(self):
        p = ROOT / "tools/hw-cert.py"
        self.assertTrue(p.is_file())
        s = p.read_text(encoding="utf-8")
        for needle in ("collect", "list", "validate", "add", "catalog.py"):
            self.assertIn(needle, s)
        cat = load_lib("catalog")
        with tempfile.TemporaryDirectory(prefix="lumina-hw-cert-") as tmp:
            env = dict(os.environ, HOME=tmp, USERPROFILE=tmp)
            listed = subprocess.run([sys.executable, str(p), "list"], capture_output=True, text=True, env=env, timeout=30)
            self.assertEqual(listed.returncode, 0, listed.stderr)
            db = json.loads(listed.stdout)
            self.assertEqual(len(db["fields"]), 18)
            self.assertEqual(db["records"], [])
            bad = Path(tmp) / "bad.json"
            bad.write_text(json.dumps({"certificationLevel": "Verified", "manufacturer": "Dell"}), encoding="utf-8")
            r = subprocess.run([sys.executable, str(p), "validate", str(bad)], capture_output=True, text=True, env=env, timeout=30)
            self.assertEqual(r.returncode, 1)
            self.assertFalse(json.loads(r.stdout)["ok"])
            good_rec = {"certificationLevel": "Verified", **{k: "tested" for k in cat.HW_FIELDS},
                        "installationResult": "Passed", "suspendResult": "Passed", "batteryResult": "Passed"}
            good = Path(tmp) / "good.json"
            good.write_text(json.dumps(good_rec), encoding="utf-8")
            r2 = subprocess.run([sys.executable, str(p), "validate", str(good)], capture_output=True, text=True, env=env, timeout=30)
            self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
            self.assertTrue(json.loads(r2.stdout)["ok"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
