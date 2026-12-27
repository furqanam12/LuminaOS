#!/usr/bin/env python3
"""Hardening tests for the remaining src/lib/lumina modules.

Covers the LUMI-89 audit fixes: atomic writes, logged errors with context,
bounded timeouts/threads, input validation and path/type safety for
backup, catalog, privacy, lens, rescue, lifecycle, spaces, display_backend,
updates, live_policy, data_saver, i18n and luminabench.
"""
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "src/lib/lumina"


def load_lib(name):
    spec = importlib.util.spec_from_file_location("lumina_test_" + name, LIB / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def capture_stderr(fn):
    buf = io.StringIO()
    with contextlib.redirect_stderr(buf):
        result = fn()
    return result, buf.getvalue()


class BackupHardeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bk = load_lib("backup")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="lumina-bk-hard-")
        self.addCleanup(self.tmp.cleanup)
        self.home = os.path.join(self.tmp.name, "home")
        for d in (".config/xfce4", ".config/lumina", "Documents"):
            os.makedirs(os.path.join(self.home, d), exist_ok=True)
        self.write(".config/xfce4/a.ini", "A-backup")
        self.write(".config/xfce4/b.ini", "B-backup")
        self.outdir = os.path.join(self.tmp.name, "out")
        os.makedirs(self.outdir)

    def write(self, rel, content):
        p = os.path.join(self.home, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(content)
        return p

    def read(self, rel):
        with open(os.path.join(self.home, rel), encoding="utf-8") as f:
            return f.read()

    def test_corrupt_registry_is_logged_and_defaults(self):
        reg_path = self.bk.registry_path(self.home)
        os.makedirs(os.path.dirname(reg_path), exist_ok=True)
        with open(reg_path, "w", encoding="utf-8") as f:
            f.write("{not json")
        reg, err = capture_stderr(lambda: self.bk.read_registry(self.home))
        self.assertEqual(reg, {"history": []})
        self.assertIn("[backup]", err)
        self.assertIn("backups.json", err)

    def test_registry_failure_does_not_fail_backup_or_restore(self):
        dest = os.path.join(self.outdir, "b.tar.gz")
        with patch.object(self.bk, "_write_registry", side_effect=OSError("disk full")):
            res, err = capture_stderr(lambda: self.bk.create_backup(dest, scopes=["settings"], home=self.home))
        self.assertTrue(res["ok"], res)
        self.assertTrue(os.path.isfile(dest))
        self.assertTrue(os.path.isfile(dest + ".manifest.json"))
        self.assertIn("[backup]", err)
        self.assertEqual([f for f in os.listdir(self.outdir) if ".tmp-" in f or ".part-" in f], [])
        with patch.object(self.bk, "_write_registry", side_effect=OSError("disk full")):
            res2, err2 = capture_stderr(lambda: self.bk.restore_backup(dest, home=self.home))
        self.assertTrue(res2["ok"], res2)
        self.assertIn("[backup]", err2)

    def test_restore_rejects_symlink_when_verify_is_bypassed(self):
        evil = os.path.join(self.outdir, "evil.tar.gz")
        with tarfile.open(evil, "w:gz") as tf:
            ti = tarfile.TarInfo(".config/xfce4/link")
            ti.type = tarfile.SYMTYPE
            ti.linkname = "/etc/passwd"
            tf.addfile(ti)
        with patch.object(self.bk, "verify_backup", return_value={"ok": True, "bytes": 0, "files": 0}):
            res = self.bk.restore_backup(evil, home=self.home)
        self.assertFalse(res["ok"])
        self.assertIn("links or special files", res["error"])
        self.assertEqual(self.read(".config/xfce4/a.ini"), "A-backup")

    def test_restore_keeps_staging_when_rollback_fails(self):
        dest = os.path.join(self.outdir, "rb.tar.gz")
        self.assertTrue(self.bk.create_backup(dest, scopes=["settings"], home=self.home)["ok"])
        self.write(".config/xfce4/a.ini", "A-current")
        self.write(".config/xfce4/b.ini", "B-current")
        real_replace = os.replace
        real_unlink = os.unlink

        def flaky_replace(src, dst):
            if str(dst).endswith("b.ini") and ".rollback-backup" not in str(src):
                raise OSError("simulated apply failure")
            return real_replace(src, dst)

        def flaky_unlink(path):
            if str(path).endswith("a.ini"):
                raise OSError("simulated rollback failure")
            return real_unlink(path)

        with patch.object(self.bk.os, "replace", side_effect=flaky_replace), \
                patch.object(self.bk.os, "unlink", side_effect=flaky_unlink):
            res, err = capture_stderr(lambda: self.bk.restore_backup(dest, home=self.home))
        self.assertFalse(res["ok"])
        self.assertEqual(res["rollbackErrors"], 1)
        self.assertIn("[backup]", err)
        self.assertIn("rollback", res["preserved"].lower())
        stage = res["preserved"].split("was in ")[-1].strip()
        self.assertTrue(os.path.isdir(stage), "staging folder with rollback copies must be kept")
        self.assertTrue(os.path.isfile(os.path.join(stage, ".rollback-backup", ".config", "xfce4", "a.ini")))

    def test_verify_backup_accepts_non_string_input(self):
        for bad in (None, 123, [], {"a": 1}):
            res = self.bk.verify_backup(bad)
            self.assertFalse(res["ok"], bad)
            self.assertIn("not found", res["error"])


class CatalogHardeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = load_lib("catalog")

    def test_corrupt_override_json_is_logged_and_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "store-verification.json"), "w", encoding="utf-8") as f:
                f.write("{broken")
            cat = {"apps": [{"id": "firefox-esr", "name": "Firefox", "pkg": "firefox-esr", "kind": "apt"}]}
            out, err = capture_stderr(lambda: self.cat.enrich_catalog(cat, tmp))
            self.assertEqual(out["apps"][0]["verification"]["publisher"], "Mozilla")
            self.assertIn("[catalog]", err)
            self.assertIn("store-verification.json", err)

    def test_enrich_catalog_ignores_malformed_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            cat = {"apps": ["not-a-dict", {"id": ["unhashable"], "name": "X", "kind": "apt"}]}
            out = self.cat.enrich_catalog(cat, tmp)
            self.assertEqual(len(out["apps"]), 1)
            self.assertEqual(out["apps"][0]["verification"]["packageType"], "APT")
            self.assertEqual(self.cat.enrich_catalog(None, tmp)["apps"], [])

    def test_compat_overview_tolerates_non_dict_compat(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = self.cat.compat_overview(None, tmp)
            self.assertTrue(out["ok"])
            self.assertEqual(out["statuses"]["linux"], "Unknown")

    def test_write_failure_returns_honest_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(self.cat, "_write_json", side_effect=OSError("read-only")):
                r, err = capture_stderr(lambda: self.cat.add_compat_profile({"name": "App", "status": "Partial"}, tmp))
                self.assertFalse(r["ok"])
                self.assertIn("Could not save", r["error"])
                self.assertIn("[catalog]", err)
                rec = {"certificationLevel": "Compatible", **{k: "x" for k in self.cat.HW_FIELDS}}
                r2, err2 = capture_stderr(lambda: self.cat.add_hw_record(rec, tmp))
                self.assertFalse(r2["ok"])
                self.assertIn("Could not save", r2["error"])
                self.assertIn("[catalog]", err2)


class PrivacyHardeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pr = load_lib("privacy")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="lumina-priv-hard-")
        self.addCleanup(self.tmp.cleanup)
        self.home = os.path.join(self.tmp.name, "home")
        self.cache = os.path.join(self.home, ".cache", "lumina")
        self.conf = os.path.join(self.home, ".config", "lumina")
        for d in (self.cache, self.conf, os.path.join(self.cache, "thumbs"),
                  os.path.join(self.cache, "wallpreviews")):
            os.makedirs(d, exist_ok=True)
        self.write(os.path.join(self.cache, "thumbs", "x.jpg"), "jpeg")
        self.write(os.path.join(self.home, "lumina-diagnostics-1.json"), "{}")
        self.write(os.path.join(self.home, "lumina-diagnostics-2.json"), "{}")
        self.write(os.path.join(self.home, ".cache", "lumina-shell.log"), "log")

    def write(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def test_corrupt_trace_json_is_logged_and_counted_zero(self):
        self.write(os.path.join(self.conf, "notifications.json"), "{broken")
        rep, err = capture_stderr(lambda: self.pr.build_report(self.home, self.cache, self.conf, {}))
        by = {i["key"]: i for i in rep["items"]}
        self.assertEqual(by["notifications"]["count"], 0)
        self.assertIn("[privacy]", err)
        self.assertIn("notifications.json", err)

    def test_clear_reports_failures_instead_of_claiming_success(self):
        real_unlink = os.unlink

        def failing_unlink(path):
            if "lumina-diagnostics-1" in str(path):
                raise PermissionError("locked")
            return real_unlink(path)

        with patch.object(self.pr.os, "unlink", side_effect=failing_unlink):
            r, err = capture_stderr(lambda: self.pr.clear_trace("diagnostics_exports", self.home, self.cache, self.conf))
        self.assertFalse(r["ok"])
        self.assertIn("Could not remove 1 of 2", r["error"])
        self.assertIn("[privacy]", err)
        # The other export was still removed.
        self.assertFalse(os.path.exists(os.path.join(self.home, "lumina-diagnostics-2.json")))

    def test_clear_thumbnails_reports_rmtree_failure(self):
        with patch.object(self.pr.shutil, "rmtree", side_effect=OSError("busy")):
            r, err = capture_stderr(lambda: self.pr.clear_trace("thumbnails", self.home, self.cache, self.conf))
        self.assertFalse(r["ok"])
        self.assertIn("Could not clear the thumbnail cache", r["error"])
        self.assertIn("[privacy]", err)

    def test_clear_crash_logs_reports_failure(self):
        real_unlink = os.unlink

        def failing_unlink(path):
            if str(path).endswith("lumina-shell.log"):
                raise PermissionError("locked")
            return real_unlink(path)

        with patch.object(self.pr.os, "unlink", side_effect=failing_unlink):
            r, err = capture_stderr(lambda: self.pr.clear_trace("crash_logs", self.home, self.cache, self.conf))
        self.assertFalse(r["ok"])
        self.assertIn("Could not remove 1 shell log", r["error"])
        self.assertIn("[privacy]", err)


class LensHardeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ln = load_lib("lens")

    def setUp(self):
        self.ln._FILE_INDEX.update(key=None, t=0.0, items=None)
        self.ln._CONTENT_INDEX.update(key=None, t=0.0, items=None)

    def test_bare_excluded_names_match_at_any_depth(self):
        with tempfile.TemporaryDirectory() as tmp:
            for rel in ("Documents/project/.git/config", "Documents/node_modules/pkg/index.js",
                        "Documents/keep.txt"):
                p = os.path.join(tmp, rel)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "w", encoding="utf-8") as f:
                    f.write("x")
            self.ln._FILE_INDEX.update(key=None, t=0.0, items=None)
            res = self.ln.query("config", home=tmp, settings={"lensFileSearch": True})
            self.assertFalse(any(r["kind"] == "file" for r in res["results"]), res["results"])
            res2 = self.ln.query("index.js", home=tmp, settings={"lensFileSearch": True})
            self.assertFalse(any(r["kind"] == "file" for r in res2["results"]), res2["results"])
            res3 = self.ln.query("keep.txt", home=tmp, settings={"lensFileSearch": True})
            self.assertTrue(any(r["kind"] == "file" for r in res3["results"]))

    def test_malformed_conversion_does_not_crash(self):
        res = self.ln.query("1.2.3 km to mi", home=tempfile.gettempdir(), settings={"lensFileSearch": False})
        self.assertTrue(res["ok"])
        self.assertFalse(any(r["kind"] == "calculate" for r in res["results"]))

    def test_callback_failures_are_logged_and_query_survives(self):
        def boom(*_a, **_k):
            raise RuntimeError("backend down")
        res, err = capture_stderr(lambda: self.ln.query(
            "firefox", home=tempfile.gettempdir(), settings={"lensFileSearch": False},
            apps_fn=boom, catalog_fn=boom, recent_fn=boom))
        self.assertTrue(res["ok"])
        self.assertIn("[lens]", err)
        self.assertIn("application list lookup failed", err)
        self.assertIn("store catalogue lookup failed", err)
        self.assertIn("recent-documents lookup failed", err)

    def test_status_and_query_validate_settings(self):
        st = self.ln.status({"lensExcludedDirs": "~/only-a-string"})
        self.assertIsInstance(st["excludedDirs"], list)
        self.assertNotIn("~", st["excludedDirs"])
        self.assertIn("~/.cache", st["excludedDirs"])
        res = self.ln.query("x" * 1000, home=tempfile.gettempdir(), settings={"lensFileSearch": False})
        self.assertEqual(len(res["query"]), self.ln.MAX_QUERY_LEN)
        self.assertTrue(self.ln.query("x", home=tempfile.gettempdir(), settings=["bad"])["ok"])


class RescueHardeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rs = load_lib("rescue")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="lumina-rescue-hard-")
        self.addCleanup(self.tmp.cleanup)
        self.home = os.path.join(self.tmp.name, "home")
        self.conf = os.path.join(self.home, ".config", "lumina")
        self.cache = os.path.join(self.home, ".cache", "lumina")
        os.makedirs(self.conf, exist_ok=True)
        os.makedirs(self.cache, exist_ok=True)

    def test_marker_write_failure_is_reported(self):
        with open(os.path.join(self.conf, "settings.json"), "w", encoding="utf-8") as f:
            json.dump({"theme": "dark"}, f)
        with patch.object(self.rs, "_atomic_write_text", side_effect=OSError("read-only")):
            rep, err = capture_stderr(lambda: self.rs.session_recovery(self.home, self.conf, self.cache))
        self.assertFalse(rep["ok"])
        self.assertFalse(rep["minimalSession"])
        self.assertIn("minimal session", rep["note"].lower())
        self.assertIn("[rescue]", err)

    def test_quarantine_failure_is_reported(self):
        with open(os.path.join(self.conf, "settings.json"), "w", encoding="utf-8") as f:
            json.dump({"theme": "dark"}, f)
        with open(os.path.join(self.conf, "settings-revisions.json"), "w", encoding="utf-8") as f:
            json.dump([{"rev": "bad"}], f)
        with patch.object(self.rs.os, "replace", side_effect=OSError("denied")):
            rep, err = capture_stderr(lambda: self.rs.session_recovery(self.home, self.conf, self.cache))
        self.assertFalse(rep["ok"])
        self.assertFalse(rep["revisionsQuarantined"])
        self.assertIn("quarantine", rep["note"].lower())
        self.assertIn("[rescue]", err)

    def test_clear_minimal_session_logs_xfconf_failure(self):
        with open(os.path.join(self.cache, "lumina-minimal-session"), "w", encoding="utf-8") as f:
            f.write("now\n")
        with patch.object(self.rs.shutil, "which", return_value="/usr/bin/xfconf-query"), \
                patch.object(self.rs.subprocess, "run", side_effect=subprocess.TimeoutExpired("xfconf-query", 5)):
            rep, err = capture_stderr(lambda: self.rs.clear_minimal_session(self.home, self.conf, self.cache))
        self.assertTrue(rep["ok"])
        self.assertFalse(rep["compositingRestored"])
        self.assertIn("[rescue]", err)
        self.assertIn("xfconf-query", err)

    def test_overview_tolerates_bad_hook_types(self):
        ov = self.rs.overview(self.home, self.conf, self.cache,
                              hooks={"backups": "nope", "drafts": 5, "privacy": [], "snapshots": 7})
        self.assertTrue(ov["ok"])
        self.assertEqual(ov["data"]["backups"], [])
        self.assertEqual(ov["data"]["draftCount"], 0)
        self.assertFalse(ov["os"]["snapshotsSupported"])


class LifecycleHardeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lc = load_lib("lifecycle")

    def test_bad_inputs_do_not_crash(self):
        self.assertEqual(self.lc.detect_states(None, {"battery": "bad", "mem": [], "temp": "hot"},
                                               idle_seconds="nope"), ["normal"])
        self.assertEqual(self.lc.detect_states([], None, idle_seconds=None), ["normal"])
        p = self.lc.compute_policy(["bad"], "bad", idle_seconds=object())
        self.assertTrue(p["ok"])
        self.assertEqual(p["state"], "normal")
        self.assertEqual(self.lc.user_motion(["bad"]), "full")

    def test_boolean_percent_is_not_a_measurement(self):
        states = self.lc.detect_states({}, {"battery": {"percent": True, "plugged": False},
                                            "mem": {"percent": True}, "temp": True})
        self.assertEqual(states, ["normal"])


class SpacesHardeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sp = load_lib("spaces")

    def test_save_space_validates_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad_cases = [
                {"performancePreset": "turbo"},
                {"focus": "yes"},
                {"pinned": ["ok.desktop", 5]},
                {"pinned": "not-a-list"},
                {"name": "   "},
                {"description": 5},
                {"wallpaper": "x" * 200},
                {"transparency": "yes"},
                {"dockMagnify": 1},
                {"perfShadows": "no"},
                {"powerMotionCap": "turbo"},
            ]
            for profile in bad_cases:
                r = self.sp.save_space("study", profile, tmp)
                self.assertFalse(r["ok"], profile)
            ok = self.sp.save_space("study", {"name": "Study", "description": "Focus",
                                              "wallpaper": "aurora.jpg", "performancePreset": "custom",
                                              "pinned": ["a.desktop"], "focus": True,
                                              "transparency": False, "dockMagnify": False,
                                              "perfShadows": True, "powerMotionCap": "subtle"}, tmp)
            self.assertTrue(ok["ok"], ok)
            study = [s for s in self.sp.get_state(tmp)["spaces"] if s["id"] == "study"][0]
            self.assertEqual(study["performancePreset"], "custom")
            self.assertEqual(study["pinned"], ["a.desktop"])
            self.assertFalse(study["transparency"])
            self.assertFalse(study["dockMagnify"])
            self.assertTrue(study["perfShadows"])
            self.assertEqual(study["powerMotionCap"], "subtle")

    def test_create_space_does_not_alias_default_pinned(self):
        with tempfile.TemporaryDirectory() as tmp:
            before = list(self.sp.DEFAULT_SPACES["personal"]["pinned"])
            cr = self.sp.create_space("Music Lab", tmp)
            self.assertTrue(cr["ok"])
            cr["entry"]["pinned"].append("mutated.desktop")
            self.assertEqual(self.sp.DEFAULT_SPACES["personal"]["pinned"], before)
            created = [s for s in self.sp.get_state(tmp)["spaces"] if s["id"] == "music-lab"][0]
            self.assertNotIn("mutated.desktop", created["pinned"])

    def test_corrupt_and_malformed_state_is_logged_and_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "spaces.json"), "w", encoding="utf-8") as f:
                f.write("{broken")
            st, err = capture_stderr(lambda: self.sp.get_state(tmp))
            self.assertEqual(st["active"], "personal")
            self.assertEqual(len(st["spaces"]), 7)
            self.assertIn("[spaces]", err)
            with open(os.path.join(tmp, "spaces.json"), "w", encoding="utf-8") as f:
                json.dump({"active": "work", "profiles": ["not", "a", "dict"]}, f)
            st2 = self.sp.get_state(tmp)
            self.assertEqual(st2["active"], "work")

    def test_write_failure_returns_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(self.sp, "_write", side_effect=OSError("read-only")):
                for fn in (lambda: self.sp.activate("study", tmp),
                           lambda: self.sp.save_space("study", {"focus": True}, tmp),
                           lambda: self.sp.create_space("New Space", tmp)):
                    r, err = capture_stderr(fn)
                    self.assertFalse(r["ok"])
                    self.assertIn("Could not", r["error"])
                    self.assertIn("[spaces]", err)


class DisplayBackendHardeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = load_lib("display_backend")

    def test_partial_tools_dict_does_not_crash(self):
        be = self.db.X11Backend(shell=None, env={"DISPLAY": ":0"}, tools={"maim": True})
        caps = be.capabilities()
        self.assertEqual(set(caps), set(self.db.CAPABILITIES))
        self.assertFalse(caps["capture_screen"])

    def test_workspace_index_validation(self):
        calls = []

        class FakeShell:
            def windows(self):
                return []

            def window_action(self, xid, action):
                calls.append((xid, action))
                return True

            def workspaces(self):
                return {"count": 4, "active": 0}

            def set_workspace(self, idx):
                calls.append(("ws", idx))
                return True

        be = self.db.X11Backend(shell=FakeShell(), env={"DISPLAY": ":0"})
        self.assertTrue(be.move_to_workspace(7, "2"))
        self.assertEqual(calls[-1], (7, "ws:2"))
        self.assertTrue(be.set_workspace(3))
        self.assertEqual(calls[-1], ("ws", 3))
        for bad in ("abc", -1, 256, True, None):
            with self.assertRaises(ValueError):
                be.move_to_workspace(7, bad)
            with self.assertRaises(ValueError):
                be.set_workspace(bad)

    def test_level_for_settings_tolerates_bad_types(self):
        self.assertIn(self.db.level_for_settings(settings=[], cmdline=123), (1, 2, 3, 4, 5))


class UpdatesHardeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.up = load_lib("updates")

    def setUp(self):
        self.up._cache.update(t=0.0, data=None)

    def test_timeout_returns_honest_error(self):
        def sh_rc(cmd, timeout=20, inp=None):
            raise subprocess.TimeoutExpired(cmd, timeout)
        r, err = capture_stderr(lambda: self.up.check_updates(lambda *a, **k: "", sh_rc, force=True))
        self.assertFalse(r["ok"])
        self.assertIn("timed out", r["error"])
        self.assertEqual(r["updates"], [])
        self.assertIn("[updates]", err)

    def test_print_uris_timeout_still_returns_updates(self):
        sim = "Inst foo [1.0] (1.1 Debian:trixie/stable [amd64])\n"

        def sh_rc(cmd, timeout=20, inp=None):
            if "--print-uris" in cmd:
                raise subprocess.TimeoutExpired(cmd, timeout)
            return 0, sim
        r, err = capture_stderr(lambda: self.up.check_updates(lambda *a, **k: "", sh_rc, force=True))
        self.assertTrue(r["ok"])
        self.assertEqual(r["count"], 1)
        self.assertIn("unknown", r["downloadSize"])
        self.assertIn("[updates]", err)

    def test_channel_info_tolerates_non_dict_settings(self):
        for bad in (None, [], "stable"):
            info = self.up.channel_info(bad)
            self.assertEqual(info["current"], "stable")


class LivePolicyHardeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lp = load_lib("live_policy")

    def test_check_installed_root_requires_a_root(self):
        for bad in ("", None):
            r = self.lp.check_installed_root(bad)
            self.assertFalse(r["ok"])
            self.assertIn("error", r)

    def test_clean_root_and_autologin_opt_in(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(self.lp.check_installed_root(tmp)["ok"])
            os.makedirs(os.path.join(tmp, "etc/lightdm/lightdm.conf.d"), exist_ok=True)
            with open(os.path.join(tmp, "etc/lightdm/lightdm.conf.d/50-autologin.conf"), "w", encoding="utf-8") as f:
                f.write("[Seat:*]\nautologin-user=furqan\n")
            r = self.lp.check_installed_root(tmp)
            self.assertFalse(r["ok"])
            self.assertTrue(any("opt-in" in v["reason"] for v in r["violations"]))
            os.makedirs(os.path.join(tmp, "etc/lumina"), exist_ok=True)
            with open(os.path.join(tmp, "etc/lumina/autologin-user"), "w", encoding="utf-8") as f:
                f.write("furqan\n")
            self.assertTrue(self.lp.check_installed_root(tmp)["ok"])


class DataSaverHardeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = load_lib("data_saver")

    def test_metered_query_failure_reports_unknown(self):
        def boom(*_a, **_k):
            raise subprocess.TimeoutExpired("nmcli", 5)
        r, err = capture_stderr(lambda: self.ds.report({"dataSaver": True}, boom))
        self.assertTrue(r["ok"])
        self.assertIsNone(r["metered"])
        self.assertFalse(r["meteredKnown"])
        self.assertEqual(r["interfaces"], [])
        self.assertIn("[data_saver]", err)

    def test_report_tolerates_non_dict_settings(self):
        r = self.ds.report(None, lambda *a, **k: "")
        self.assertFalse(r["enabled"])
        self.assertEqual(len(r["controls"]), 1)


class I18nHardeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.i18n = load_lib("i18n")

    def setUp(self):
        self._saved_cache = dict(self.i18n._CACHE)
        self.i18n._CACHE.clear()
        self.addCleanup(self._restore_cache)

    def _restore_cache(self):
        self.i18n._CACHE.clear()
        self.i18n._CACHE.update(self._saved_cache)

    def test_cache_keeps_only_newest_entry_per_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "en.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump({"hello": "Hello"}, f)
            self.assertEqual(self.i18n.translate("en", "hello", base=tmp), "Hello")
            self.assertEqual(len(self.i18n._CACHE), 1)
            with open(p, "w", encoding="utf-8") as f:
                json.dump({"hello": "Hi"}, f)
            future = time.time() + 10
            os.utime(p, (future, future))
            self.assertEqual(self.i18n.translate("en", "hello", base=tmp), "Hi")
            self.assertEqual(len(self.i18n._CACHE), 1)

    def test_corrupt_catalogue_is_logged_and_falls_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "en.json"), "w", encoding="utf-8") as f:
                f.write("{broken")
            data, err = capture_stderr(lambda: self.i18n.load("en", tmp))
            self.assertEqual(data, {})
            self.assertIn("[i18n]", err)
            self.assertIn("en.json", err)
            tr, err2 = capture_stderr(lambda: self.i18n.translate("en", "missing.key", "Fallback", base=tmp))
            self.assertEqual(tr, "Fallback")
            self.assertIn("[i18n]", err2)

    def test_missing_catalogue_is_quiet_and_values_are_strings(self):
        with tempfile.TemporaryDirectory() as tmp:
            data, err = capture_stderr(lambda: self.i18n.load("en", tmp))
            self.assertEqual(data, {})
            self.assertNotIn("[i18n]", err)
            with open(os.path.join(tmp, "en.json"), "w", encoding="utf-8") as f:
                json.dump({"num": 5, "greet": "Hi {name}"}, f)
            self.assertEqual(self.i18n.translate("en", "num", base=tmp), "5")
            self.assertEqual(self.i18n.translate("en", "greet", vars={"name": "Ali"}, base=tmp), "Hi Ali")
            self.assertEqual(self.i18n.translate("en", "greet", vars="not-a-dict", base=tmp), "Hi {name}")


class LuminaBenchHardeningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lb = load_lib("luminabench")

    def test_parse_proc_stat_skips_malformed_lines(self):
        out = self.lb.parse_proc_stat("cpu 1 2 x 4\ncpu0 10 0 5 85 0 0 0 0 0 0\ncpuX bad\n")
        self.assertIsNone(out["cpu"])
        self.assertEqual(len(out["cpus"]), 1)
        self.assertEqual(out["cpus"][0]["index"], 0)

    def test_read_machine_info_tolerates_malformed_cpuinfo(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "cpuinfo"), "w", encoding="utf-8") as f:
                f.write("processor\nmodel name\t: Test CPU\nprocessor\t: 0\nprocessor\t: 1\n")
            with open(os.path.join(tmp, "meminfo"), "w", encoding="utf-8") as f:
                f.write("MemTotal: 1024 kB\n")
            info = self.lb.read_machine_info(tmp)
            self.assertEqual(info["cpuModel"], "Test CPU")
            self.assertEqual(info["cores"], 2)
            self.assertEqual(info["memoryBytes"], 1024 * 1024)

    def test_pss_accepts_string_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.lb.pss_for_processes("lumina-shell", proc_root=tmp), [])

    def test_run_rejects_non_http_api_url_and_logs_probe_failures(self):
        now = [0.0]

        def clock():
            return now[0]

        def fake_sleep(dt):
            now[0] += dt

        with tempfile.TemporaryDirectory() as tmp:
            rep = self.lb.run(profile="1.1-balanced", quick=True, proc_root=tmp, duration=0.1,
                              sleep=fake_sleep, clock=clock, api_url="file:///etc/passwd")
            self.assertEqual(rep["benchmarks"]["launch"]["status"], "pending")
            self.assertIn("http(s)", rep["benchmarks"]["launch"]["reason"])
            with patch("urllib.request.urlopen", side_effect=OSError("connection refused")):
                rep2, err = capture_stderr(lambda: self.lb.run(
                    profile="1.1-balanced", quick=True, proc_root=tmp, duration=0.1,
                    sleep=fake_sleep, clock=clock, api_url="http://127.0.0.1:9/?token=supersecret"))
            self.assertEqual(rep2["benchmarks"]["launch"]["status"], "pending")
            self.assertIn("[luminabench]", err)
            self.assertNotIn("supersecret", err)
            self.assertNotIn("supersecret", json.dumps(rep2))


if __name__ == "__main__":
    unittest.main(verbosity=2)
