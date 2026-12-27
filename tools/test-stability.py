#!/usr/bin/env python3
"""Stability / error-handling regression tests (LUMI-49, from the LUMI-24 audit).

Covers: session cache dir + xfwm4 supervision + crash tails, WebKit crash
recovery in the shell and app windows, guarded shell startup (settings, D-Bus,
chrome creation), API error paths (power, launch, missing files, bad settings),
the minimal-session exit, and UI failure surfacing.
"""
import ast
import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "src/lib/lumina"
API = (LIB / "api.py").read_text(encoding="utf-8")
RESCUE = (LIB / "rescue.py").read_text(encoding="utf-8")
SHELL = (ROOT / "src/bin/lumina-shell").read_text(encoding="utf-8")
GREETER = (ROOT / "system/usr/libexec/lumina/lumina-greeter.py").read_text(encoding="utf-8")
APP = (ROOT / "src/bin/lumina-app").read_text(encoding="utf-8")
SESSION = (ROOT / "src/bin/lumina-session").read_text(encoding="utf-8")
JS = (ROOT / "src/ui/js/lumina.js").read_text(encoding="utf-8")
OVERLAY = (ROOT / "src/ui/overlay.html").read_text(encoding="utf-8")
DOCK = (ROOT / "src/ui/dock.html").read_text(encoding="utf-8")
SETTINGS = (ROOT / "src/ui/apps/settings.html").read_text(encoding="utf-8")
UPDATES = (ROOT / "src/ui/apps/updates.html").read_text(encoding="utf-8")
STORE = (ROOT / "src/ui/apps/store.html").read_text(encoding="utf-8")
FILES = (ROOT / "src/ui/apps/files.html").read_text(encoding="utf-8")
DESKTOP = (ROOT / "src/ui/desktop.html").read_text(encoding="utf-8")
SNIP = (ROOT / "src/ui/apps/snip.html").read_text(encoding="utf-8")
RESCUE_HTML = (ROOT / "src/ui/apps/rescue.html").read_text(encoding="utf-8")


def load_lib(name):
    spec = importlib.util.spec_from_file_location(name, LIB / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


class SessionSupervisorTests(unittest.TestCase):
    def test_cache_dir_created_before_any_log_redirect(self):
        mk = SESSION.index('mkdir -p "$HOME/.cache"')
        self.assertLess(mk, SESSION.index('SLOG="$HOME/.cache/lumina-session.log"'))
        self.assertLess(mk, SESSION.index('lumina-shell >>"$HOME/.cache/lumina-shell.log"'))

    def test_xfwm4_is_supervised_with_backoff(self):
        self.assertIn("wm_supervise()", SESSION)
        self.assertIn("xfwm4 --compositor=on --replace\n    rc=$?", SESSION)
        self.assertIn("kill -0 $$", SESSION)
        self.assertIn("sleep 2", SESSION)
        self.assertIn("wm_supervise >/dev/null 2>&1 &", SESSION)

    def test_every_crash_keeps_its_tail_and_log_appends(self):
        self.assertIn('lumina-shell >>"$HOME/.cache/lumina-shell.log" 2>&1', SESSION)
        self.assertIn('=== lumina-shell exit $rc at $(date)', SESSION)
        self.assertIn('tail -n 40 "$HOME/.cache/lumina-shell.log"', SESSION)
        self.assertIn('lumina-shell.log.1', SESSION)

    def test_fallback_retries_shell_and_shows_message_without_notify_daemon(self):
        self.assertIn("xmessage -center", SESSION)
        self.assertIn("crashes=0\n      sleep 2\n      continue", SESSION)
        self.assertIn("! pgrep -x xfwm4", SESSION)


class ShellResilienceTests(unittest.TestCase):
    def test_webkit_crash_and_load_failure_recovery(self):
        for marker in ('"web-process-terminated", self.on_web_crash',
                       '"load-failed", self.on_load_failed',
                       '"load-changed", self.on_load_changed',
                       "def _schedule_reload(self, why):",
                       "def on_web_crash(self, view, reason):",
                       "def on_load_failed(self, view, event, uri, error):",
                       "self._crash_retries = 0",
                       "GLib.timeout_add(int(delay * 1000), _do)"):
            self.assertIn(marker, SHELL, marker)

    def test_apply_initial_and_notification_daemon_are_guarded(self):
        self.assertIn("apply_initial: settings unavailable", SHELL)
        self.assertIn("s = dict(api.DEFAULTS)", SHELL)
        self.assertIn("def start_notification_daemon(self):", SHELL)
        self.assertIn("self._start_notification_daemon()", SHELL)
        self.assertIn("notifications unavailable:", SHELL)

    def test_wnck_handlers_connected_once_per_window(self):
        self.assertIn("self._watched = set()", SHELL)
        self.assertIn("if xid in watched:\n            return", SHELL)
        self.assertIn("watched.add(xid)", SHELL)
        self.assertIn("getattr(self, \"_watched\", set()).discard(xid)", SHELL)

    def test_chrome_creation_and_handlers_survive_missing_views(self):
        self.assertIn("chrome window %s failed", SHELL)
        self.assertIn("if self.overlay is None:\n                return", SHELL)
        self.assertIn("if self.overlay is None:\n            return", SHELL)
        self.assertIn("if self.perf is not None:", SHELL)
        self.assertIn("if self.dock is not None:", SHELL)
        self.assertIn("toast window failed", SHELL)

    def test_snip_reports_failures(self):
        self.assertIn('api.HUB.emit("snip", {"error": err})', SHELL)
        self.assertIn("notif.backend.screenshot_failed.title", SHELL)
        self.assertIn("subprocess.run(argv, timeout=30)", SHELL)

    def test_crash_recovery_notifies_and_counts(self):
        self.assertIn("self._crash_count = 0", SHELL)
        self.assertIn("self._crash_count = int(getattr(self, \"_crash_count\", 0)) + 1", SHELL)
        self.assertIn("self._notify_recovery = True", SHELL)
        self.assertIn('notif.backend.view_crashed.title', SHELL)
        self.assertIn('notif.backend.view_crashed.body', SHELL)
        self.assertIn("A view crashed and was restored", SHELL)
        self.assertIn("crash #%d", SHELL)

    def test_lock_request_does_not_block_main_thread(self):
        self.assertIn("Runs in a worker thread", SHELL)
        self.assertIn("threading.Thread(target=_do, daemon=True).start()", SHELL)


class ShellApiSupervisionTests(unittest.TestCase):
    """LUMI-87: the shell supervises the API server thread and names its timeout."""

    @classmethod
    def setUpClass(cls):
        tree = ast.parse(SHELL, filename="lumina-shell")
        wanted = {"api_server_thread_alive", "ApiSupervisor"}
        nodes = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in wanted]
        cls.ns = {"threading": threading, "time": time,
                  "API_SUPERVISOR_POLL": 0.01, "API_RESTART_BACKOFF": (0.01, 0.02)}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "lumina-shell", "exec"), cls.ns)

    def test_named_timeout_replaces_magic_five_seconds(self):
        self.assertIn("RUN_MAIN_TIMEOUT = 5.0", SHELL)
        self.assertIn("def run_main(fn, *a, timeout=RUN_MAIN_TIMEOUT):", SHELL)
        self.assertIn("SAFE_MODE_CMD_TIMEOUT = 5", SHELL)
        self.assertNotIn("timeout=5)", SHELL)
        self.assertNotIn("timeout=5,", SHELL)
        self.assertIn("run_main callers time out at\n        RUN_MAIN_TIMEOUT", SHELL)

    def test_run_main_logs_when_the_main_thread_does_not_answer(self):
        tree = ast.parse(SHELL, filename="lumina-shell")
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "run_main")
        self.assertEqual(fn.args.kwonlyargs[0].arg, "timeout")
        self.assertEqual(fn.args.kw_defaults[0].id, "RUN_MAIN_TIMEOUT")
        ns = {"threading": threading, "RUN_MAIN_TIMEOUT": 5.0,
              "GLib": types.SimpleNamespace(idle_add=lambda cb: None)}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), "lumina-shell", "exec"), ns)
        out = io.StringIO()
        result = {}

        def call():
            with contextlib.redirect_stdout(out):
                result["r"] = ns["run_main"](lambda: 42, timeout=0.05)

        t = threading.Thread(target=call)
        t.start()
        t.join(2)
        self.assertIsNone(result.get("r"))
        self.assertIn("run_main timed out", out.getvalue())

    def test_api_server_thread_alive_detects_dead_and_live_threads(self):
        alive = self.ns["api_server_thread_alive"]

        class FakeThread:
            def __init__(self, up):
                self.up = up

            def is_alive(self):
                return self.up

        srv = types.SimpleNamespace(thread=FakeThread(True))
        self.assertTrue(alive(srv))
        srv.thread = FakeThread(False)
        self.assertFalse(alive(srv))

        stop = threading.Event()
        srv2 = types.SimpleNamespace()
        srv2.serve_forever = lambda: stop.wait(5)
        self.assertFalse(alive(srv2))
        t = threading.Thread(target=srv2.serve_forever, daemon=True)
        t.start()
        try:
            self.assertTrue(alive(srv2))
        finally:
            stop.set()
            t.join(2)
        self.assertFalse(alive(srv2))

    def test_supervisor_restarts_dead_server_thread_with_backoff(self):
        ApiSupervisor = self.ns["ApiSupervisor"]
        logs = []

        class FakeSrv:
            def __init__(self):
                self.server_address = ("127.0.0.1", 7700)
                self.starts = 0
                self._stop = threading.Event()

            def serve_forever(self):
                self.starts += 1
                self._stop.wait(5)

        srv = FakeSrv()
        sup = ApiSupervisor(None, srv, poll=0.01, backoff=(0.01, 0.02), log=logs.append)
        self.assertFalse(self.ns["api_server_thread_alive"](srv))
        self.assertTrue(sup.check_once())
        self.assertEqual(srv.starts, 1)
        self.assertTrue(self.ns["api_server_thread_alive"](srv))
        self.assertEqual(sup.restarts, 1)
        sup.restarts = 1
        self.assertEqual(sup._delay(), 0.01)
        sup.restarts = 2
        self.assertEqual(sup._delay(), 0.02)
        sup.restarts = 50
        self.assertEqual(sup._delay(), 0.02)
        self.assertTrue(any("API server thread died (restart #1)" in m for m in logs), logs)
        self.assertTrue(any("restarted on port 7700" in m for m in logs), logs)
        sup.restarts = 1
        self.assertFalse(sup.check_once())
        self.assertEqual(sup.restarts, 0)
        self.assertTrue(any("healthy again after 1 restart" in m for m in logs), logs)
        srv._stop.set()

    def test_supervisor_falls_back_to_fresh_server_when_in_place_restart_fails(self):
        ApiSupervisor = self.ns["ApiSupervisor"]
        logs = []

        class BrokenSrv:
            def __init__(self):
                self.server_address = ("127.0.0.1", 7700)

            def serve_forever(self):
                return

        class FakeThread:
            def is_alive(self):
                return True

        new_srv = types.SimpleNamespace(server_address=("127.0.0.1", 7701), thread=FakeThread())
        calls = []

        def serve_fn(shell, port):
            calls.append((shell, port))
            return new_srv

        sup = ApiSupervisor("shell", BrokenSrv(), serve_fn=serve_fn, poll=0.01,
                            backoff=(0.01,), log=logs.append)
        self.assertTrue(sup.check_once())
        self.assertEqual(calls, [("shell", 7700)])
        self.assertIs(sup.srv, new_srv)
        self.assertTrue(any("in-place API server restart failed" in m for m in logs), logs)
        self.assertTrue(any("re-created on port 7701" in m for m in logs), logs)

    def test_supervisor_thread_detects_death_and_restarts(self):
        ApiSupervisor = self.ns["ApiSupervisor"]
        logs = []
        stop = threading.Event()

        class FakeSrv:
            def __init__(self):
                self.server_address = ("127.0.0.1", 7700)
                self.starts = 0

            def serve_forever(self):
                self.starts += 1
                stop.wait(5)

        srv = FakeSrv()
        sup = ApiSupervisor(None, srv, poll=0.01, backoff=(0.01,), log=logs.append).start()
        try:
            deadline = time.time() + 2
            while time.time() < deadline and srv.starts < 1:
                time.sleep(0.01)
            self.assertEqual(srv.starts, 1)
            self.assertTrue(any("API server thread died" in m for m in logs), logs)
        finally:
            sup.stop()
            stop.set()


class GreeterHardeningTests(unittest.TestCase):
    """LUMI-87: greeter errors are logged and the window exposes accessible names."""

    @classmethod
    def setUpClass(cls):
        cls.tree = ast.parse(GREETER, filename="lumina-greeter.py")

    def test_no_silent_exception_handlers(self):
        silent = []
        for node in ast.walk(self.tree):
            if isinstance(node, ast.ExceptHandler):
                if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                    silent.append(node.lineno)
        self.assertEqual(silent, [], "bare except: pass remains at lines %s" % silent)
        for marker in ("backdrop draw failed", "logo load failed", "avatar load failed",
                       "session list failed", "layout switch failed", "passwd user scan failed",
                       "focus failed", "cursor setup failed", "cursor blank failed",
                       "cursor set failed", "clipboard paste failed", "signal setup failed",
                       "GError read failed", "g_error_free failed", "string decode failed"):
            self.assertIn(marker, GREETER, marker)

    def test_log_falls_back_to_stdout_when_file_unwritable(self):
        fn = next(n for n in self.tree.body if isinstance(n, ast.FunctionDef) and n.name == "log")
        with tempfile.TemporaryDirectory(prefix="lumina-greeter-") as tmp:
            log_path = os.path.join(tmp, "greeter.log")
            ns = {"time": time, "sys": sys, "LOG_PATH": log_path}
            exec(compile(ast.Module(body=[fn], type_ignores=[]), "lumina-greeter.py", "exec"), ns)
            ns["log"]("hello greeter")
            with open(log_path, encoding="utf-8") as f:
                self.assertIn("hello greeter", f.read())
            ns["LOG_PATH"] = tmp
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                ns["log"]("fallback line")
            self.assertIn("greeter log write failed", out.getvalue())
            self.assertIn("fallback line", out.getvalue())

    def test_accessible_names_and_state_updates(self):
        cls = next(n for n in self.tree.body if isinstance(n, ast.ClassDef) and n.name == "GreeterWindow")
        names = {"_focus_label", "_accessible_state", "_sync_accessible"}
        methods = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in names]
        self.assertEqual({m.name for m in methods}, names)
        logs = []
        ns = {"log": logs.append}
        exec(compile(ast.Module(body=methods, type_ignores=[]), "lumina-greeter.py", "exec"), ns)

        class Acc:
            def __init__(self):
                self.name = None
                self.desc = None

            def set_name(self, v):
                self.name = v

            def set_description(self, v):
                self.desc = v

        class FakeWin:
            def __init__(self):
                self.ui = types.SimpleNamespace(
                    modal=None, display_name=lambda: "Muhammad Furqan",
                    prompt_text="Enter password", status_kind=None, status_text="",
                    auth_state="ready", kb_focus=None, users=[{"name": "furqan"}])
                self.acc = Acc()

            def get_accessible(self):
                return self.acc

        for name in names:
            setattr(FakeWin, name, ns[name])
        win = FakeWin()
        win._sync_accessible()
        self.assertEqual(win.acc.name, "LuminaOS sign-in for Muhammad Furqan")
        self.assertIn("Enter password", win.acc.desc)
        win.ui.status_kind = "error"
        win.ui.status_text = "Incorrect password. Try again."
        win._sync_accessible()
        self.assertIn("Incorrect password. Try again.", win.acc.desc)
        win.ui.kb_focus = "submit"
        win._sync_accessible()
        self.assertIn("Selected control: sign in", win.acc.desc)
        win.ui.modal = "restart"
        win._sync_accessible()
        self.assertEqual(win.acc.name, "LuminaOS power confirmation")
        self.assertIn("Restart", win.acc.desc)
        self.assertEqual(logs, [])

    def test_window_sets_accessible_name_and_syncs_on_tick(self):
        self.assertIn('acc.set_name("LuminaOS sign-in")', GREETER)
        self.assertIn("self._sync_accessible()", GREETER)
        self.assertIn('acc.set_name("LuminaOS power confirmation")', GREETER)


class AppResilienceTests(unittest.TestCase):
    def test_app_webkit_recovery_and_error_page(self):
        for marker in ('"web-process-terminated", self.on_web_crash',
                       '"load-failed", self.on_load_failed',
                       "def _show_error_page(self, msg):",
                       "This app could not be loaded.",
                       "cmd:'reload'",
                       'elif c == "reload":',
                       "self._load_failed = True"):
            self.assertIn(marker, APP, marker)

    def test_app_logs_and_link_guard(self):
        self.assertIn("def _redirect_logs(aid):", APP)
        self.assertIn("_redirect_logs(aid)", APP)
        self.assertIn("app-%s.log", APP)
        self.assertIn("could not open link", APP)

    def test_app_crash_notification_is_localized(self):
        self.assertIn("def _t(key, default=None, **vars):", APP)
        self.assertIn("def _notify(title, body", APP)
        self.assertIn("notif.backend.view_crashed.title", APP)
        self.assertIn("notif.backend.view_crashed.body", APP)
        self.assertIn("self._crash_count = int(getattr(self, \"_crash_count\", 0)) + 1", APP)
        self.assertIn("self._notify_recovery = True", APP)


class ApiErrorHandlingTests(unittest.TestCase):
    def test_power_actions_report_spawn_failures(self):
        self.assertIn("def _power_failed(action, err):", API)
        self.assertIn('"Could not shut down: %s" % e', API)
        self.assertIn('"Could not restart: %s" % e', API)
        self.assertIn('spawn(["systemctl", "hibernate"])', API)
        self.assertIn('_power_failed("hibernate", e)', API)
        self.assertIn('_power_failed("suspend", e)', API)

    def test_launch_and_app_open_report_errors(self):
        self.assertIn('"error": "App not found or could not be started"', API)
        self.assertIn('"Could not start %s: %s" % (aid, e)', API)
        self.assertIn("(S.apps() if S else []) or []", API)
        self.assertIn("(S.windows() if S else []) or []", API)
        self.assertIn('(S.workspaces() if S else None) or {"count": 1, "active": 0}', API)

    def test_missing_files_return_404_and_reset_errors_are_caught(self):
        self.assertIn('if not os.path.isfile(path):\n                    return self._send(404, {"error": "not found"})', API)
        self.assertIn('if not bp or not os.path.isfile(bp):\n                return self._send(404, {"error": "not found"})', API)
        self.assertIn('if not sp or not os.path.isfile(sp):\n                return self._send(404, {"error": "not found"})', API)
        self.assertEqual(API.count("except (BrokenPipeError, ConnectionResetError):"), 2)
        self.assertEqual(API.count('return self._send(500, {"ok": False, "error": str(e)})'), 2)

    def test_rescue_clear_and_snip_errors(self):
        self.assertIn('if str(b.get("action") or "") == "clear":', API)
        self.assertIn("_rescue.clear_minimal_session(HOME, CONF_DIR, CACHE)", API)
        self.assertIn('"The desktop shell is not running."', API)
        self.assertIn('"Could not start the screenshot: %s" % e', API)

    def test_blocking_tools_have_timeouts(self):
        self.assertIn('_sp.run([ufw_bin, "status"], capture_output=True, text=True, timeout=5)', API)
        self.assertIn('sh_rc(["cpupower", "frequency-set", "-g", gov], 10)', API)
        self.assertIn('sh(["pactl", "get-sink-volume", "@DEFAULT_SINK@"], 4)', API)

    def test_power_failed_notifies_and_swallows_errors(self):
        tree = ast.parse(API)
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_power_failed")
        calls = []
        ns = {"_t": lambda key, default=None, **vars: (default or key).replace("{action}", vars.get("action", "")),
              "notify": lambda *a, **k: calls.append(a)}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), "api.py", "exec"), ns)
        ns["_power_failed"]("suspend", "boom")
        self.assertEqual(len(calls), 1)
        self.assertIn("Could not suspend", calls[0][0])
        self.assertEqual(calls[0][1], "boom")
        def boom(*a, **k):
            raise RuntimeError("notify failed")
        ns["notify"] = boom
        ns["_power_failed"]("hibernate", "boom")

    def test_prune_store_jobs_keeps_newest_and_never_drops_running(self):
        tree = ast.parse(API)
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_prune_store_jobs")
        jobs = {}
        for i in range(5):
            jobs[f"run{i}"] = {"id": f"run{i}", "state": "running", "started": i}
        for i in range(55):
            jobs[f"done{i}"] = {"id": f"done{i}", "state": "done", "started": 100 + i}
        ns = {"STORE_JOBS": jobs}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), "api.py", "exec"), ns)
        ns["_prune_store_jobs"](keep=50)
        self.assertEqual(len(jobs), 50)
        for i in range(5):
            self.assertIn(f"run{i}", jobs)
        for i in range(10):
            self.assertNotIn(f"done{i}", jobs)
        for i in range(10, 55):
            self.assertIn(f"done{i}", jobs)
        before = dict(jobs)
        ns["_prune_store_jobs"](keep=50)
        self.assertEqual(jobs, before)

    def test_offline_update_check_and_bounded_jobs(self):
        pkg = (ROOT / "src/libexec/lumina-pkg").read_text(encoding="utf-8")
        self.assertIn('echo "WARN: You appear to be offline; showing cached package information." >&2', pkg)
        self.assertIn("if ! online; then", pkg)
        self.assertIn("def _prune_store_jobs(keep=50):", API)
        self.assertGreaterEqual(API.count("_prune_store_jobs()"), 3)
        self.assertIn('job["warning"] = warn', API)
        self.assertIn('job["offline"] = "offline" in warn.lower()', API)
        self.assertIn("j.warning ? j.warning + ' ' : ''", SETTINGS)

    def _load_settings(self, tmp):
        tree = ast.parse(API)
        names = {"read_json", "write_json", "_load_revisions", "_current_revision",
                 "_effective_motion", "get_settings", "DEFAULTS", "MOTION_LEVELS",
                 "SETTINGS_FILE", "SETTINGS_REV_FILE", "REVISION_MAX", "_MOTION_RANK"}
        body = [n for n in tree.body
                if (isinstance(n, ast.FunctionDef) and n.name in names)
                or (isinstance(n, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id in names for t in n.targets))]
        ns = {"os": os, "json": json, "time": time, "shutil": __import__("shutil"), "CONF_DIR": tmp}
        exec(compile(ast.Module(body=body, type_ignores=[]), "api.py", "exec"), ns)
        ns["SETTINGS_FILE"] = os.path.join(tmp, "settings.json")
        ns["SETTINGS_REV_FILE"] = os.path.join(tmp, "settings-revisions.json")
        return ns

    def test_get_settings_coerces_bad_types(self):
        with tempfile.TemporaryDirectory() as tmp:
            ns = self._load_settings(tmp)
            with open(ns["SETTINGS_FILE"], "w", encoding="utf-8") as f:
                json.dump({"notificationRules": "x", "pinned": "x", "focusUntil": "abc",
                           "quietStart": 5, "quietEnd": None, "brightness": "bright",
                           "language": "xx", "theme": "neon", "powerMotionCap": "warp",
                           "dockSize": "44"}, f)
            s = ns["get_settings"]()
            self.assertEqual(s["notificationRules"], {})
            self.assertIsInstance(s["pinned"], list)
            self.assertEqual(s["focusUntil"], 0)
            self.assertEqual(s["quietStart"], "")
            self.assertEqual(s["quietEnd"], "")
            self.assertEqual(s["brightness"], 100)
            self.assertEqual(s["language"], "en")
            self.assertEqual(s["theme"], "dark")
            self.assertEqual(s["powerMotionCap"], "full")
            self.assertEqual(s["dockSize"], 44)

    def test_corrupt_settings_moved_aside_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            ns = self._load_settings(tmp)
            with open(ns["SETTINGS_FILE"], "w", encoding="utf-8") as f:
                f.write("{ broken")
            s1 = ns["get_settings"]()
            self.assertEqual(s1["theme"], "dark")
            self.assertFalse(os.path.exists(ns["SETTINGS_FILE"]), "bad file must be moved aside")
            corrupt = [n for n in os.listdir(tmp) if n.startswith("settings.json.corrupt-")]
            self.assertEqual(len(corrupt), 1)
            ns["get_settings"]()
            ns["get_settings"]()
            corrupt2 = [n for n in os.listdir(tmp) if n.startswith("settings.json.corrupt-")]
            self.assertEqual(len(corrupt2), 1, "must not create a new copy on every call")


class MinimalSessionExitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rs = load_lib("rescue")

    def test_clear_minimal_session_removes_marker_restores_autostart_and_compositing(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = os.path.join(tmp, "home")
            conf = os.path.join(home, ".config", "lumina")
            cache = os.path.join(home, ".cache", "lumina")
            os.makedirs(os.path.join(conf, "autostart"), exist_ok=True)
            os.makedirs(cache, exist_ok=True)
            with open(os.path.join(conf, "autostart", "app.desktop"), "w", encoding="utf-8") as f:
                f.write("[Desktop Entry]\nExec=true\n")
            with open(os.path.join(conf, "autostart", "keep.desktop"), "w", encoding="utf-8") as f:
                f.write("[Desktop Entry]\nExec=true\n")
            rep = self.rs.session_recovery(home, conf, cache)
            self.assertTrue(rep["minimalSession"])
            self.assertTrue(os.path.isfile(os.path.join(cache, "lumina-minimal-session")))
            # A newer entry with the same name must not be overwritten.
            with open(os.path.join(conf, "autostart", "keep.desktop"), "w", encoding="utf-8") as f:
                f.write("[Desktop Entry]\nExec=new\n")
            out = self.rs.clear_minimal_session(home, conf, cache)
            self.assertTrue(out["ok"])
            self.assertFalse(out["minimalSession"])
            self.assertFalse(os.path.exists(os.path.join(cache, "lumina-minimal-session")))
            self.assertIn("app.desktop", out["autostartRestored"])
            self.assertNotIn("keep.desktop", out["autostartRestored"])
            self.assertTrue(os.path.isfile(os.path.join(conf, "autostart", "app.desktop")))
            self.assertIn("Exec=new", open(os.path.join(conf, "autostart", "keep.desktop"), encoding="utf-8").read())
            self.assertIn("Minimal session cleared", out["note"])

    def test_clear_is_idempotent_when_nothing_is_active(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = os.path.join(tmp, "home")
            conf = os.path.join(home, ".config", "lumina")
            cache = os.path.join(home, ".cache", "lumina")
            os.makedirs(conf, exist_ok=True)
            os.makedirs(cache, exist_ok=True)
            out = self.rs.clear_minimal_session(home, conf, cache)
            self.assertTrue(out["ok"])
            self.assertEqual(out["autostartRestored"], [])

    def test_session_recovery_note_points_to_the_exit(self):
        self.assertIn("Leave minimal session", RESCUE)
        self.assertIn("clear_minimal_session", RESCUE)
        self.assertIn("minimalSessionMarker", RESCUE)
        self.assertIn("l2clear", RESCUE_HTML)
        self.assertIn("action: 'clear'", RESCUE_HTML)
        self.assertIn("rescue.leave_minimal_session", RESCUE_HTML)


class UiErrorSurfacingTests(unittest.TestCase):
    def test_fetch_timeout_runop_deadline_and_init_banner(self):
        self.assertIn("_fetch(url, opts, ms)", JS)
        self.assertIn("new AbortController()", JS)
        self.assertIn("this._fetch(u, { headers: h", JS)
        self.assertIn("this._fetch(path, { method: 'POST'", JS)
        # The old 401 -> /api/auth/token retry is gone: the shell/app host
        # injects the token, so the client never bootstraps over HTTP.
        self.assertNotIn("/api/auth/token", JS)
        self.assertIn("window.__LUMINA_TOKEN__", JS)
        self.assertIn("const ms = opts && opts.timeoutMs;", JS)
        self.assertIn("opts && opts.timeoutMs", JS)
        self.assertIn("{ timeoutMs: 90000 }", UPDATES)
        ai = (ROOT / "src/ui/apps/ai-assistant.html").read_text(encoding="utf-8")
        self.assertIn("{ timeoutMs: 120000 }", ai)
        self.assertIn("{ timeoutMs: 60000 }", ai)
        self.assertIn("const deadline = Date.now() + (opts.timeoutMs || 30 * 60 * 1000);", JS)
        self.assertIn("if (misses >= 5) return { ok: false, error: 'Lost track of the operation', opId };", JS)
        self.assertIn("api-down-banner", JS)
        self.assertIn("Lumina services are not responding", JS)

    def test_set_settings_surfaces_failure_and_launch_notifies(self):
        self.assertIn("async setSettings(patch)", JS)
        self.assertIn("const opts = arguments[1];", JS)
        self.assertIn("Could not save settings", JS)
        self.assertIn("if (!(opts && opts.silent))", JS)
        self.assertIn("Could not open the app", JS)
        self.assertIn("this.post('/api/launch', { id, args: args || [] }).then(r => {", JS)
        self.assertIn("this.post('/api/app/open', { id: name, args: args || [] }).then(r => {", JS)

    def test_power_actions_check_result(self):
        self.assertIn("const r = await L.post('/api/power', { action: a });", OVERLAY)
        self.assertIn("if (!r || !r.ok) {", OVERLAY)
        self.assertIn("power.action_failed", OVERLAY)
        self.assertIn("L.post('/api/power', { action: 'lock' })", OVERLAY)
        # Failure is shown as a dialog while the overlay is still open; the
        # overlay only closes after /api/power accepted the action.
        self.assertIn("await L.dialog({", OVERLAY)
        self.assertIn("buttons: [tr('ok', 'OK')], parent: document.body,", OVERLAY)
        self.assertLess(OVERLAY.index("const r = await L.post('/api/power', { action: a });"),
                        OVERLAY.index("document.querySelectorAll('.pb').forEach(b => b.onclick"))
        self.assertIn("  close();\n}\ndocument.querySelectorAll('.pb').forEach(b => b.onclick", OVERLAY)

    def test_app_list_and_workspace_guards(self):
        self.assertIn("apps = Array.isArray(list) ? list : []", OVERLAY)
        self.assertIn("apps = Array.isArray(list) ? list : []", DOCK)
        self.assertIn("if (w && typeof w === 'object') ws = w;", OVERLAY)

    def test_update_poll_stops_when_job_is_gone(self):
        self.assertIn("if (misses >= 3 || Date.now() - started > 2 * 60 * 60 * 1000)", UPDATES)
        self.assertIn("updates.job_lost", UPDATES)
        self.assertIn("if (jobs === null) return;", UPDATES)
        self.assertIn("if (j.kind !== 'update') {", SETTINGS)
        self.assertIn("if (!j) return;", SETTINGS)
        self.assertIn("updMode = 'check'; try {", SETTINGS)

    def test_store_files_desktop_snip_errors(self):
        self.assertIn("const jobs0 = await L.get('/api/store/jobs').catch(() => []);", STORE)
        self.assertIn("if (!j || !j.id) return;", STORE)
        self.assertIn("files.cant_create_folder", FILES)
        self.assertIn("files.cant_delete", FILES)
        self.assertIn("files.cant_empty_trash", FILES)
        self.assertIn("files.cant_rename", DESKTOP)
        self.assertIn("files.cant_create_folder", DESKTOP)
        self.assertIn("snip.failed", SNIP)
        self.assertIn("if (!d || d.error || !d.path)", SNIP)


if __name__ == "__main__":
    unittest.main(verbosity=2)
