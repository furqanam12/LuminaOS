#!/usr/bin/env python3
"""Stage 3 tests: Lumina Rescue, Activity Centre UI, settings revisions,
Notepad draft recovery, GRUB recovery submenu and interrupted-update recovery."""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "src/lib/lumina"
API = (LIB / "api.py").read_text(encoding="utf-8")
OVERLAY = (ROOT / "src/ui/overlay.html").read_text(encoding="utf-8")
SETTINGS = (ROOT / "src/ui/apps/settings.html").read_text(encoding="utf-8")
NOTEPAD = (ROOT / "src/ui/apps/notepad.html").read_text(encoding="utf-8")
RESCUE_HTML = (ROOT / "src/ui/apps/rescue.html").read_text(encoding="utf-8")
SESSION = (ROOT / "src/bin/lumina-session").read_text(encoding="utf-8")
GRUB = (ROOT / "system/etc/grub.d/45_lumina_recovery").read_text(encoding="utf-8")
BUILD = (ROOT / "build.sh").read_text(encoding="utf-8")


def load_lib(name):
    spec = importlib.util.spec_from_file_location(name, LIB / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


class RescueBackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rs = load_lib("rescue")

    def test_five_levels_and_honest_snapshot_vs_backup(self):
        self.assertEqual(set(self.rs.LEVELS), {1, 2, 3, 4, 5})
        self.assertIn("NOT a backup", self.rs.SNAPSHOT_VS_BACKUP)
        self.assertIn("Documents", self.rs.SNAPSHOT_VS_BACKUP)
        self.assertIn("personal backup", self.rs.SNAPSHOT_VS_BACKUP.lower())
        self.assertEqual(self.rs.REINSTALL_CONFIRM, "REINSTALL LUMINAOS")
        for i in range(1, 6):
            self.assertIn("warning", self.rs.LEVELS[i])
            self.assertIn("description", self.rs.LEVELS[i])

    def test_interface_recovery_patch(self):
        p = self.rs.interface_recovery(str(Path.home() / ".config/lumina"))
        self.assertEqual(p["wallpaper"], "aurora.jpg")
        self.assertFalse(p["widgets"])
        self.assertFalse(p["dockMagnify"])
        self.assertFalse(p["transparency"])
        self.assertFalse(p["perfShadows"])
        self.assertEqual(p["motionLevel"], "subtle")
        self.assertEqual(p["performancePreset"], "custom")

    def test_session_recovery_moves_autostart_repairs_settings_and_marks_minimal(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = os.path.join(tmp, "home")
            conf = os.path.join(home, ".config", "lumina")
            cache = os.path.join(home, ".cache", "lumina")
            os.makedirs(os.path.join(conf, "autostart"), exist_ok=True)
            os.makedirs(cache, exist_ok=True)
            autostart = os.path.join(conf, "autostart", "malware.desktop")
            with open(autostart, "w", encoding="utf-8") as f:
                f.write("[Desktop Entry]\nExec=true\n")
            settings_file = os.path.join(conf, "settings.json")
            with open(settings_file, "w", encoding="utf-8") as f:
                f.write("{ broken json")  # corrupt settings
            with open(os.path.join(conf, "settings-revisions.json"), "w", encoding="utf-8") as f:
                json.dump([{"rev": 3, "settings": {"theme": "light", "wallpaper": "saved.jpg"}}], f)
            rep = self.rs.session_recovery(home, conf, cache)
            self.assertTrue(rep["ok"])
            self.assertEqual(rep["autostartDisabled"], ["malware.desktop"])
            self.assertFalse(os.path.exists(autostart), "autostart file must be moved away")
            self.assertTrue(os.path.isfile(os.path.join(conf, "autostart.lumina-disabled", "malware.desktop")))
            self.assertTrue(rep["settingsRepaired"])
            self.assertEqual(json.load(open(settings_file))["theme"], "light")
            self.assertTrue(rep["minimalSession"])
            self.assertTrue(os.path.isfile(os.path.join(cache, "lumina-minimal-session")))
            # Corrupt settings backup kept for forensics
            self.assertTrue(any("rescue-" in n for n in os.listdir(conf)))

    def test_session_recovery_quarantines_corrupt_revisions(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = os.path.join(tmp, "home")
            conf = os.path.join(home, ".config", "lumina")
            cache = os.path.join(home, ".cache", "lumina")
            os.makedirs(conf, exist_ok=True)
            os.makedirs(cache, exist_ok=True)
            with open(os.path.join(conf, "settings.json"), "w", encoding="utf-8") as f:
                json.dump({"theme": "dark"}, f)
            with open(os.path.join(conf, "settings-revisions.json"), "w", encoding="utf-8") as f:
                json.dump([{"rev": "not-a-number"}], f)
            rep = self.rs.session_recovery(home, conf, cache)
            self.assertTrue(rep["ok"])
            self.assertTrue(rep["revisionsQuarantined"])
            self.assertFalse(os.path.exists(os.path.join(conf, "settings-revisions.json")))
            self.assertTrue(any("settings-revisions.json.corrupt-" in n for n in os.listdir(conf)))

    def test_overview_structure(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, conf, cache = tmp, os.path.join(tmp, ".config/lumina"), os.path.join(tmp, ".cache/lumina")
            ov = self.rs.overview(home, conf, cache, hooks={
                "backups": [{"name": "lumina-backup-1.tar.gz", "path": "/tmp/a", "size": 10, "mtime": 1}],
                "drafts": [{"id": "x"}],
                "privacy": {"items": []},
                "snapshots": {"supported": False, "items": []},
                "recoveryNeeded": False,
            })
            self.assertTrue(ov["ok"])
            self.assertEqual(len(ov["levels"]), 5)
            self.assertEqual(ov["data"]["draftCount"], 1)
            self.assertEqual(len(ov["data"]["backups"]), 1)
            self.assertEqual(ov["reinstall"]["confirmPhrase"], "REINSTALL LUMINAOS")
            k = self.rs.installed_kernels()
            self.assertIn("current", k)
            self.assertIsInstance(k["kernels"], list)


class SettingsRevisionTests(unittest.TestCase):
    def test_revision_helpers_are_wired(self):
        for needle in ("SETTINGS_REV_FILE =", "def _load_revisions():", "def _current_revision():",
                       "def _record_revision(prev_saved, changed):", "def _restore_revision(rev):",
                       's["revision"] = _rec(before, changed)'):
            self.assertIn(needle, API)
        for route in ("/api/settings/revisions", "/api/settings/restore", "/api/settings/import",
                      "/api/settings/state"):
            self.assertIn('"%s"' % route, API)

    def test_revision_helpers_behaviour(self):
        import ast, time
        tree = ast.parse(API)
        names = {"read_json", "write_json", "_load_revisions", "_current_revision",
                 "_record_revision", "_restore_revision", "DEFAULTS", "REVISION_MAX"}
        body = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name in names)
                or (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in names for t in n.targets))]
        ns = {"os": os, "json": json, "time": time, "set_settings": lambda patch: {"ok": True, "patch": patch}}
        with tempfile.TemporaryDirectory() as tmp:
            ns["SETTINGS_REV_FILE"] = os.path.join(tmp, "revisions.json")
            exec(compile(ast.Module(body=body, type_ignores=[]), "api.py", "exec"), ns)
            self.assertEqual(ns["_current_revision"](), 0)
            r1 = ns["_record_revision"]({"theme": "dark"}, {"theme": "light"})
            self.assertEqual(r1, 1)
            self.assertEqual(ns["_current_revision"](), 1)
            ns["_record_revision"]({"theme": "light"}, {"theme": "dark"})
            self.assertEqual(ns["_current_revision"](), 2)
            items = ns["_load_revisions"]()
            self.assertEqual([i["changed"] for i in items], [["theme"], ["theme"]])
            self.assertEqual(items[0]["settings"]["theme"], "light")
            self.assertEqual(items[1]["settings"]["theme"], "dark")
            restored = ns["_restore_revision"](2)
            self.assertEqual(restored["patch"]["theme"], "light")
            self.assertIsNone(ns["_restore_revision"](999))
            # Corrupt revisions (non-dict entries, non-numeric rev) must not crash.
            with open(ns["SETTINGS_REV_FILE"], "w", encoding="utf-8") as f:
                json.dump([{"rev": "abc", "settings": {}}, "junk", {"rev": 4, "settings": {"theme": "dark"}}], f)
            self.assertEqual(ns["_current_revision"](), 0)
            self.assertEqual(len(ns["_load_revisions"]()), 2)
            self.assertEqual(ns["_record_revision"]({"theme": "dark"}, {"theme": "light"}), 1)
            self.assertIsNone(ns["_restore_revision"]("not-a-number"))


class ActivityCentreTests(unittest.TestCase):
    def test_operation_manager_wired_to_ui_and_sse(self):
        self.assertIn('id="act-tab"', OVERLAY)
        self.assertIn('id="activity-w"', OVERLAY)
        self.assertIn("function renderActivity()", OVERLAY)
        self.assertIn("L.on('ops'", OVERLAY)
        self.assertIn("/api/ops/cancel", OVERLAY)
        self.assertIn("/api/ops/retry", OVERLAY)
        # Cancel offered only when the operation's current phase is safe
        self.assertIn("op.canCancel", OVERLAY)
        self.assertNotIn("cancel-all", OVERLAY)
        self.assertIn('OPS.on_event = lambda event, data: HUB.emit(event, data)', API)


class RecoveryUITests(unittest.TestCase):
    def test_notepad_draft_autosave_and_recovery(self):
        for needle in ("/api/drafts", "scheduleDraft", "checkDrafts", "deleteDraft", "Recover unsaved drafts"):
            self.assertIn(needle, NOTEPAD)
        self.assertIn("ed.addEventListener('input'", NOTEPAD)

    def test_update_recovery_banner(self):
        self.assertIn("recoveryNeeded", SETTINGS)
        self.assertIn("/api/update/recover", SETTINGS)
        self.assertIn("Interrupted update detected", SETTINGS)

    def test_rescue_app_covers_five_levels_and_confirmations(self):
        for needle in ("/api/rescue/overview", "/api/rescue/interface", "/api/rescue/session",
                       "/api/rescue/os", "/api/rescue/reinstall", "ov.reinstallConfirm",
                       "snapshotVsBackup", "Restore…"):
            self.assertIn(needle, RESCUE_HTML)
        self.assertIn('"rescue": (980, 700)', (ROOT / "src/bin/lumina-app").read_text(encoding="utf-8"))
        self.assertIn("lumina-rescue.desktop", [p.name for p in (ROOT / "src/data/applications").iterdir()])
        self.assertTrue((ROOT / "src/ui/img/apps/rescue.svg").is_file())
        self.assertIn('"$SRC/libexec/lumina-rescue"', BUILD)
        self.assertIn("/usr/libexec/lumina/lumina-rescue", SESSION)

    def test_grub_recovery_submenu(self):
        for needle in ("menuentry 'LuminaOS (safe graphics)'", "nomodeset",
                       "lumina.safe=1", "lumina.rescue=1", "previous kernel"):
            self.assertIn(needle, GRUB)
        self.assertIn("lumina.safe=1", SESSION)
        self.assertIn("lumina.rescue=1", SESSION)
        self.assertIn("LUMINA_SAFE_MODE", SESSION)
        self.assertIn("lumina-minimal-session", SESSION)
        self.assertIn("x-terminal-emulator -e /usr/libexec/lumina/lumina-rescue", SESSION)


if __name__ == "__main__":
    unittest.main(verbosity=2)
