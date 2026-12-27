#!/usr/bin/env python3
"""CLI tool error-handling tests (LUMI-118).

Exercises src/bin/lumina-ctl, lumina-install, lumina-android, lumina-terminal
and lumina-app with fake helper binaries on PATH, plus static checks for
lumina-session.  Shell tests are skipped when sh/bash are unavailable.
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "src/bin"
SH = shutil.which("sh")
BASH = shutil.which("bash")

CURL_FAKE = """#!/bin/sh
printf '%s\\n' "$@" > "$FAKE_DIR/args"
cat > "$FAKE_DIR/stdin"
printf '%s\\n' "$*" >> "$FAKE_DIR/calls"
if [ -f "$FAKE_DIR/curl-stderr" ]; then cat "$FAKE_DIR/curl-stderr" >&2; fi
if [ -f "$FAKE_DIR/curl-response" ]; then cat "$FAKE_DIR/curl-response"; fi
rc=0
if [ -f "$FAKE_DIR/curl-rc" ]; then read -r rc < "$FAKE_DIR/curl-rc"; fi
exit "$rc"
"""

RECORD_ARGS = """#!/bin/sh
printf '%s\\n' "$@" > "$FAKE_DIR/@OUT@"
"""

RECORD_ARGS_APPEND = """#!/bin/sh
printf '%s\\n' "$@" >> "$FAKE_DIR/@OUT@"
"""

RC_FAKE = """#!/bin/sh
printf '%s\\n' "$@" > "$FAKE_DIR/@OUT@"
rc=0
if [ -f "$FAKE_DIR/@RC@" ]; then read -r rc < "$FAKE_DIR/@RC@"; fi
exit "$rc"
"""


def load_app_module():
    loader = importlib.machinery.SourceFileLoader("lumina_app_cli_mod", str(BIN / "lumina-app"))
    spec = importlib.util.spec_from_loader("lumina_app_cli_mod", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class CliCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="lumina-cli-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.fakebin = self.tmp / "bin"
        self.fakebin.mkdir()
        self.home = self.tmp / "home"
        self.home.mkdir()

    def write_fake(self, name, body):
        path = self.fakebin / name
        path.write_bytes(body.encode("utf-8"))
        path.chmod(0o755)
        return path

    def env(self, path=None, extra=None):
        env = dict(os.environ)
        env["HOME"] = self.home.as_posix()
        env["FAKE_DIR"] = self.tmp.as_posix()
        env.pop("LUMINA_PORT", None)
        if path is None:
            path = self.fakebin.as_posix() + os.pathsep + env.get("PATH", "")
        env["PATH"] = path
        if extra:
            for k, v in extra.items():
                if v is None:
                    env.pop(k, None)
                else:
                    env[k] = v
        return env

    def run_sh(self, script, *args, path=None, extra=None):
        self.assertIsNotNone(SH, "sh is required for CLI tests")
        return subprocess.run([SH, (BIN / script).as_posix(), *args],
                              capture_output=True, text=True, env=self.env(path, extra), timeout=30)

    def run_bash(self, script, *args, path=None, extra=None):
        self.assertIsNotNone(BASH, "bash is required for CLI tests")
        return subprocess.run([BASH, (BIN / script).as_posix(), *args],
                              capture_output=True, text=True, env=self.env(path, extra), timeout=30)

    def run_wrapper(self, shell, command, path=None, extra=None):
        self.assertIsNotNone(shell, "shell is required for CLI tests")
        wrapper = self.tmp / "wrapper.sh"
        wrapper.write_bytes((command + "\n").encode("utf-8"))
        return subprocess.run([shell, wrapper.as_posix()],
                              capture_output=True, text=True, env=self.env(path, extra), timeout=30)

    def read_lines(self, name):
        path = self.tmp / name
        if not path.exists():
            return []
        return path.read_text(encoding="utf-8").splitlines()


class CtlTests(CliCase):
    def setUp(self):
        super().setUp()
        cache = self.home / ".cache" / "lumina"
        cache.mkdir(parents=True)
        (cache / "api-token").write_text("tok123\n", encoding="utf-8")
        (cache / "api-port").write_text("7711\n", encoding="utf-8")
        self.write_fake("curl", CURL_FAKE)
        self.set_curl('{"ok": true}')

    def set_curl(self, response, rc=0, stderr=""):
        (self.tmp / "curl-response").write_text(response, encoding="utf-8")
        (self.tmp / "curl-rc").write_text(str(rc), encoding="utf-8")
        if stderr:
            (self.tmp / "curl-stderr").write_text(stderr, encoding="utf-8")

    def test_help_prints_usage_and_skips_api(self):
        r = self.run_sh("lumina-ctl", "--help")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("usage: lumina-ctl", r.stdout)
        self.assertEqual(self.read_lines("calls"), [])

    def test_unknown_command_is_rejected(self):
        r = self.run_sh("lumina-ctl", "bogus")
        self.assertEqual(r.returncode, 2)
        self.assertIn("unknown command: bogus", r.stderr)
        self.assertEqual(self.read_lines("calls"), [])

    def test_ui_command_sends_token_and_escapes_arg(self):
        ctl = (BIN / "lumina-ctl").as_posix()
        r = self.run_wrapper(SH, "sh '%s' search 'a\"b\\c'" % ctl)
        self.assertEqual(r.returncode, 0, r.stderr)
        args = self.read_lines("args")
        self.assertIn("-K", args)
        self.assertIn("-", args)
        self.assertEqual(args[-1], "http://127.0.0.1:7711/api/ui")
        payload = json.loads(args[args.index("-d") + 1])
        self.assertEqual(payload, {"cmd": "search", "arg": 'a"b\\c'})
        self.assertIn('header = "X-Lumina-Token: tok123"', (self.tmp / "stdin").read_text(encoding="utf-8"))

    def test_snip_posts_once_to_snip_endpoint(self):
        r = self.run_sh("lumina-ctl", "snip", "region")
        self.assertEqual(r.returncode, 0, r.stderr)
        calls = self.read_lines("calls")
        self.assertEqual(len(calls), 1, calls)
        self.assertIn("/api/snip", calls[0])
        self.assertNotIn("/api/ui", calls[0])
        args = self.read_lines("args")
        self.assertEqual(json.loads(args[args.index("-d") + 1]), {"mode": "region"})

    def test_snip_default_mode_is_region(self):
        r = self.run_sh("lumina-ctl", "snip")
        self.assertEqual(r.returncode, 0, r.stderr)
        args = self.read_lines("args")
        self.assertEqual(json.loads(args[args.index("-d") + 1]), {"mode": "region"})

    def test_snip_invalid_mode_is_rejected(self):
        r = self.run_sh("lumina-ctl", "snip", "bogus")
        self.assertEqual(r.returncode, 2)
        self.assertIn("invalid snip mode: bogus", r.stderr)
        self.assertEqual(self.read_lines("calls"), [])

    def test_api_error_body_is_reported(self):
        self.set_curl('{"ok": false, "error": "The desktop shell is not running."}')
        r = self.run_sh("lumina-ctl", "snip", "full")
        self.assertEqual(r.returncode, 1)
        self.assertIn("reported an error", r.stderr)
        self.assertIn("The desktop shell is not running.", r.stderr)

    def test_curl_failure_is_reported(self):
        self.set_curl("", rc=7, stderr="curl: (7) Failed to connect")
        r = self.run_sh("lumina-ctl", "start")
        self.assertEqual(r.returncode, 7)
        self.assertIn("failed", r.stderr)
        self.assertIn("Failed to connect", r.stderr)

    def test_app_commands_exec_lumina_app(self):
        self.write_fake("lumina-app", RECORD_ARGS.replace("@OUT@", "app-args"))
        r = self.run_sh("lumina-ctl", "settings")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.read_lines("app-args"), ["settings"])

    def test_missing_lumina_app_reports_error(self):
        r = self.run_sh("lumina-ctl", "settings", path=self.fakebin.as_posix())
        self.assertEqual(r.returncode, 1)
        self.assertIn("lumina-app is not installed", r.stderr)

    def test_terminal_execs_x_terminal_emulator(self):
        self.write_fake("x-terminal-emulator", RECORD_ARGS.replace("@OUT@", "term-args"))
        r = self.run_sh("lumina-ctl", "terminal")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([a for a in self.read_lines("term-args") if a], [])

    def test_missing_terminal_reports_error(self):
        r = self.run_sh("lumina-ctl", "terminal", path=self.fakebin.as_posix())
        self.assertEqual(r.returncode, 1)
        self.assertIn("no terminal emulator found", r.stderr)

    def test_lock_without_locker_reports_error(self):
        r = self.run_sh("lumina-ctl", "lock", path=self.fakebin.as_posix())
        self.assertEqual(r.returncode, 1)
        self.assertIn("No trusted session locker", r.stderr)

    def test_lock_uses_light_locker(self):
        self.write_fake("light-locker-command", RECORD_ARGS.replace("@OUT@", "locker-args"))
        r = self.run_sh("lumina-ctl", "lock")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.read_lines("locker-args"), ["--lock"])


class InstallTests(CliCase):
    def test_help_prints_usage(self):
        r = self.run_sh("lumina-install", "--help", path=self.fakebin.as_posix())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("usage: lumina-install", r.stdout)

    def test_missing_calamares_reports_error_and_zenity(self):
        self.write_fake("zenity", RECORD_ARGS.replace("@OUT@", "zenity-args"))
        r = self.run_sh("lumina-install", path=self.fakebin.as_posix())
        self.assertEqual(r.returncode, 1)
        self.assertIn("Calamares is not installed", r.stderr)
        zenity = self.read_lines("zenity-args")
        self.assertIn("--error", zenity)
        self.assertTrue(any("Calamares is not installed" in a for a in zenity), zenity)

    def test_pkexec_runs_calamares(self):
        self.write_fake("calamares", RECORD_ARGS.replace("@OUT@", "calamares-args"))
        self.write_fake("pkexec", RC_FAKE.replace("@OUT@", "pkexec-args").replace("@RC@", "pkexec-rc"))
        self.write_fake("sudo", "#!/bin/sh\nexit 1\n")
        r = self.run_sh("lumina-install", path=self.fakebin.as_posix())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.read_lines("pkexec-args"), ["calamares"])
        self.assertEqual(self.read_lines("calamares-args"), [])

    def test_pkexec_no_agent_reports_error(self):
        self.write_fake("calamares", RECORD_ARGS.replace("@OUT@", "calamares-args"))
        self.write_fake("pkexec", RC_FAKE.replace("@OUT@", "pkexec-args").replace("@RC@", "pkexec-rc"))
        self.write_fake("zenity", RECORD_ARGS.replace("@OUT@", "zenity-args"))
        (self.tmp / "pkexec-rc").write_text("127", encoding="utf-8")
        r = self.run_sh("lumina-install", path=self.fakebin.as_posix())
        self.assertEqual(r.returncode, 127)
        self.assertIn("no authentication agent", r.stderr)
        self.assertTrue(any("no authentication agent" in a for a in self.read_lines("zenity-args")))

    def test_pkexec_dismissed_is_quiet(self):
        self.write_fake("calamares", RECORD_ARGS.replace("@OUT@", "calamares-args"))
        self.write_fake("pkexec", RC_FAKE.replace("@OUT@", "pkexec-args").replace("@RC@", "pkexec-rc"))
        self.write_fake("zenity", RECORD_ARGS.replace("@OUT@", "zenity-args"))
        (self.tmp / "pkexec-rc").write_text("126", encoding="utf-8")
        r = self.run_sh("lumina-install", path=self.fakebin.as_posix())
        self.assertEqual(r.returncode, 126)
        self.assertEqual(self.read_lines("zenity-args"), [])
        self.assertNotIn("no authentication agent", r.stderr)

    def test_pkexec_calamares_failure_is_reported(self):
        self.write_fake("calamares", RECORD_ARGS.replace("@OUT@", "calamares-args"))
        self.write_fake("pkexec", RC_FAKE.replace("@OUT@", "pkexec-args").replace("@RC@", "pkexec-rc"))
        self.write_fake("zenity", RECORD_ARGS.replace("@OUT@", "zenity-args"))
        (self.tmp / "pkexec-rc").write_text("3", encoding="utf-8")
        r = self.run_sh("lumina-install", path=self.fakebin.as_posix())
        self.assertEqual(r.returncode, 3)
        self.assertIn("exited with status 3", r.stderr)
        self.assertTrue(any("exited with status 3" in a for a in self.read_lines("zenity-args")))

    def test_no_helper_reports_error(self):
        self.write_fake("calamares", RECORD_ARGS.replace("@OUT@", "calamares-args"))
        self.write_fake("zenity", RECORD_ARGS.replace("@OUT@", "zenity-args"))
        r = self.run_sh("lumina-install", path=self.fakebin.as_posix())
        self.assertEqual(r.returncode, 1)
        self.assertIn("no authentication helper", r.stderr)
        self.assertTrue(any("no authentication helper" in a for a in self.read_lines("zenity-args")))


class AndroidTests(CliCase):
    def test_help_prints_usage(self):
        r = self.run_sh("lumina-android", "--help", path=self.fakebin.as_posix())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("usage: lumina-android", r.stdout)

    def test_unknown_subcommand_prints_usage(self):
        r = self.run_sh("lumina-android", "bogus", path=self.fakebin.as_posix())
        self.assertEqual(r.returncode, 2)
        self.assertIn("usage: lumina-android", r.stderr)

    def test_install_without_file_prints_usage(self):
        r = self.run_sh("lumina-android", "install", path=self.fakebin.as_posix())
        self.assertEqual(r.returncode, 2)
        self.assertIn("usage: lumina-android", r.stderr)

    def test_install_missing_apk_reports_path(self):
        r = self.run_sh("lumina-android", "install", "missing.apk", path=self.fakebin.as_posix())
        self.assertEqual(r.returncode, 2)
        self.assertIn("APK not found: missing.apk", r.stderr)

    def test_ui_without_waydroid_reports_not_installed(self):
        self.write_fake("notify-send", RECORD_ARGS_APPEND.replace("@OUT@", "notify-args"))
        r = self.run_sh("lumina-android", "ui", path=self.fakebin.as_posix())
        self.assertEqual(r.returncode, 1)
        self.assertIn("Android support is not installed", r.stderr)
        self.assertTrue(any("Android support is not installed" in a for a in self.read_lines("notify-args")))

    def test_signal_traps_clean_up_and_exit(self):
        src = (BIN / "lumina-android").read_text(encoding="utf-8")
        self.assertIn("trap cleanup EXIT", src)
        self.assertIn("trap 'exit 130' INT", src)
        self.assertIn("trap 'exit 143' TERM", src)

    def test_nested_weston_uses_unique_socket_and_log(self):
        src = (BIN / "lumina-android").read_text(encoding="utf-8")
        self.assertIn('SOCK="wayland-lumina-android-$$"', src)
        self.assertIn('WESTON_LOG="$RUNTIME/lumina-android-weston.log"', src)
        self.assertIn('>"$WESTON_LOG" 2>&1 &', src)
        self.assertIn('kill -0 "$NESTED_PID" 2>/dev/null || break', src)

    def test_waydroid_failures_are_reported(self):
        src = (BIN / "lumina-android").read_text(encoding="utf-8")
        self.assertIn("APK installed, but Android did not start", src)
        self.assertIn('waydroid app list || { say "Could not list Android apps"', src)

    def test_live_session_and_binder_nodes_are_checked(self):
        src = (BIN / "lumina-android").read_text(encoding="utf-8")
        self.assertIn("/run/live/medium", src)
        self.assertIn("Android is unavailable in the live session", src)
        self.assertIn("/dev/vndbinder", src)
        self.assertIn("/dev/hwbinder", src)
        self.assertIn("grep -qw binder /proc/filesystems", src)

    def test_phone_profile_sizes_weston_and_sets_waydroid_props(self):
        src = (BIN / "lumina-android").read_text(encoding="utf-8")
        self.assertIn('PROFILE="default"', src)
        self.assertIn('androidProfile', src)
        self.assertIn('s25ultra', src)
        self.assertNotIn('iphone18promax', src)
        self.assertIn('WESTON_W=1280', src)
        self.assertIn('WESTON_H=800', src)
        self.assertIn('--width="$WESTON_W" --height="$WESTON_H"', src)
        self.assertIn('persist.waydroid.width', src)
        self.assertIn('persist.waydroid.height', src)
        self.assertIn('persist.waydroid.width_padding 0', src)
        self.assertIn('persist.waydroid.height_padding 0', src)
        self.assertIn('waydroid session stop', src)
        self.assertIn('wait_session', src)
        # No Weston panel: the maximized Waydroid window must match the full
        # output size or Weston rejects the geometry and Android crashes.
        self.assertIn('panel-position=none', src)
        self.assertIn('--config="$WESTON_INI"', src)
        self.assertIn('session_display', src)
        self.assertIn('WINDOW_TITLE="Samsung Galaxy S25 Ultra"', src)
        self.assertIn('_NET_WM_NAME', src)


class TerminalTests(CliCase):
    def test_help_prints_usage(self):
        r = self.run_bash("lumina-terminal", "--help", path=self.fakebin.as_posix())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("usage: lumina-terminal", r.stdout)

    def test_unknown_option_is_rejected(self):
        r = self.run_bash("lumina-terminal", "--bogus", path=self.fakebin.as_posix())
        self.assertEqual(r.returncode, 2)
        self.assertIn("unknown option: --bogus", r.stderr)

    def test_title_missing_value_is_rejected(self):
        r = self.run_bash("lumina-terminal", "--title", path=self.fakebin.as_posix())
        self.assertEqual(r.returncode, 2)
        self.assertIn("requires a title", r.stderr)

    def test_exec_missing_command_is_rejected(self):
        r = self.run_bash("lumina-terminal", "-e", path=self.fakebin.as_posix())
        self.assertEqual(r.returncode, 2)
        self.assertIn("requires a command", r.stderr)

    def test_exec_command_is_passed_to_xfce4_terminal(self):
        self.write_fake("xfce4-terminal", RECORD_ARGS.replace("@OUT@", "term-args"))
        r = self.run_bash("lumina-terminal", "-e", "/usr/libexec/lumina/lumina-rescue",
                          path=self.fakebin.as_posix())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.read_lines("term-args"),
                         ["--title=Terminal", "--execute", "/usr/libexec/lumina/lumina-rescue"])

    def test_title_with_spaces_and_quotes_stays_one_argument(self):
        self.write_fake("xfce4-terminal", RECORD_ARGS.replace("@OUT@", "term-args"))
        term = (BIN / "lumina-terminal").as_posix()
        r = self.run_wrapper(BASH, "'%s' '%s' --title='My \"Cool\" Terminal' -e echo hi" % (BASH, term),
                             path=self.fakebin.as_posix())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.read_lines("term-args"),
                         ['--title=My "Cool" Terminal', "--execute", "echo", "hi"])

    def test_xterm_fallback_receives_command(self):
        self.write_fake("xterm", RECORD_ARGS.replace("@OUT@", "term-args"))
        r = self.run_bash("lumina-terminal", "-e", "echo", "hi", path=self.fakebin.as_posix())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.read_lines("term-args"),
                         ["-title", "Terminal", "-bg", "black", "-fg", "white", "-e", "echo", "hi"])

    def test_kali_mode_creates_profile_and_uses_rcfile(self):
        self.write_fake("xfce4-terminal", RECORD_ARGS.replace("@OUT@", "term-args"))
        r = self.run_bash("lumina-terminal", "--kali")
        self.assertEqual(r.returncode, 0, r.stderr)
        args = self.read_lines("term-args")
        self.assertEqual(args[:4], ["--title=Kali Linux Terminal (Security Suite)", "--execute",
                                    "bash", "--rcfile"])
        self.assertTrue(args[4].endswith("/.lumina-kali-profile"), args[4])
        self.assertEqual(args[5:], ["-i"])
        self.assertIn("KALI_ENV=1", (self.home / ".lumina-kali-profile").read_text(encoding="utf-8"))
        tools = self.home / ".local" / "bin" / "kali-tools"
        self.assertTrue(tools.is_file())
        self.assertTrue(os.access(tools, os.X_OK))

    def test_kali_mode_write_failures_are_reported(self):
        self.write_fake("xfce4-terminal", RECORD_ARGS.replace("@OUT@", "term-args"))
        not_a_dir = self.tmp / "notadir"
        not_a_dir.write_text("x", encoding="utf-8")
        r = self.run_bash("lumina-terminal", "--kali", extra={"HOME": not_a_dir.as_posix()})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("could not create", r.stderr)
        self.assertIn("could not write", r.stderr)
        self.assertEqual(self.read_lines("term-args"),
                         ["--title=Kali Linux Terminal (Security Suite)"])

    def test_kali_mode_guards_unset_home(self):
        src = (BIN / "lumina-terminal").read_text(encoding="utf-8")
        self.assertIn('if [ -z "${HOME:-}" ]; then', src)
        self.assertIn("HOME is not set", src)

    def test_no_terminal_found_reports_error(self):
        r = self.run_bash("lumina-terminal", "-e", "echo", path=self.fakebin.as_posix())
        self.assertEqual(r.returncode, 1)
        self.assertIn("No graphical terminal emulator found", r.stderr)

    def test_self_referential_x_terminal_emulator_is_skipped(self):
        self.assertIsNotNone(BASH, "bash is required for CLI tests")
        bindir = self.tmp / "selfbin"
        bindir.mkdir()
        target = bindir / "lumina-terminal"
        target.write_bytes((BIN / "lumina-terminal").read_bytes())
        target.chmod(0o755)
        try:
            os.symlink("lumina-terminal", bindir / "x-terminal-emulator")
        except (OSError, NotImplementedError):
            self.skipTest("symlinks are not available on this host")
        self.write_fake("xterm", RECORD_ARGS.replace("@OUT@", "term-args"))
        readlink = bindir / "readlink"
        readlink.write_bytes(b"#!/bin/sh\nexec /usr/bin/readlink \"$@\"\n")
        readlink.chmod(0o755)
        r = subprocess.run([BASH, "./lumina-terminal", "-e", "echo", "hi"],
                           capture_output=True, text=True, cwd=bindir.as_posix(),
                           env=self.env(path=bindir.as_posix() + os.pathsep + self.fakebin.as_posix()),
                           timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.read_lines("term-args"),
                         ["-title", "Terminal", "-bg", "black", "-fg", "white", "-e", "echo", "hi"])


class AppTests(CliCase):
    def run_app(self, *args):
        return subprocess.run([sys.executable, (BIN / "lumina-app").as_posix(), *args],
                              capture_output=True, text=True, env=self.env(), timeout=30)

    def test_help_exits_zero(self):
        r = self.run_app("--help")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Usage: lumina-app", r.stdout)

    def test_no_args_prints_usage_and_exits_one(self):
        r = self.run_app()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Usage: lumina-app", r.stdout)

    def test_invalid_app_id_is_rejected(self):
        for bad in ("../etc", "BadName", "a b", "-x"):
            r = self.run_app(bad)
            self.assertEqual(r.returncode, 2, (bad, r.stderr))
            self.assertIn("invalid app id", r.stderr)
        r = self.run_app("--no-zygote", "../etc")
        self.assertEqual(r.returncode, 2)
        self.assertIn("invalid app id", r.stderr)

    def test_load_gui_failure_is_logged_and_reported(self):
        mod = load_app_module()
        logged = []
        err = io.StringIO()
        with patch.object(mod, "_load_gui", side_effect=ImportError("no gi")), \
             patch.object(mod, "_send_to_zygote", return_value=False), \
             patch.object(mod, "_log_exception", side_effect=lambda aid: logged.append(aid)), \
             patch.object(sys, "argv", ["lumina-app", "notepad"]), \
             contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as cm:
                mod.main()
        self.assertEqual(cm.exception.code, 1)
        self.assertEqual(logged, ["notepad"])
        self.assertIn("could not load the GTK/WebKit2 libraries", err.getvalue())
        self.assertIn("no gi", err.getvalue())

    def test_zygote_load_gui_failure_logs_zygote(self):
        mod = load_app_module()
        logged = []
        err = io.StringIO()
        with patch.object(mod, "_load_gui", side_effect=ImportError("no webkit")), \
             patch.object(mod, "_log_exception", side_effect=lambda aid: logged.append(aid)), \
             patch.object(sys, "argv", ["lumina-app", "--zygote"]), \
             contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as cm:
                mod.main()
        self.assertEqual(cm.exception.code, 1)
        self.assertEqual(logged, ["zygote"])
        self.assertIn("could not load the GTK/WebKit2 libraries", err.getvalue())

    def test_zygote_validates_requests_and_survives_fork_errors(self):
        src = (BIN / "lumina-app").read_text(encoding="utf-8")
        for marker in ("if not isinstance(req, dict):", "if not isinstance(env, dict):",
                       "except OSError as e:", "zygote could not fork for %s",
                       "zygote could not bind %s", '_log_exception("zygote")'):
            self.assertIn(marker, src, marker)

    def test_page_messages_and_send_failures_are_guarded(self):
        src = (BIN / "lumina-app").read_text(encoding="utf-8")
        for marker in ("if not isinstance(m, dict):", "invalid size request: %s",
                       "could not send %s to page: %s", "could not schedule reload: %s",
                       "web crash handler failed: %s", "load-changed handler failed: %s"):
            self.assertIn(marker, src, marker)


class SessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = (BIN / "lumina-session").read_text(encoding="utf-8")

    def test_dbus_run_session_missing_is_reported(self):
        self.assertIn("command -v dbus-run-session", self.src)
        self.assertIn("dbus-run-session is not installed", self.src)

    def test_vbox_running_quotes_display_and_suppresses_environ_errors(self):
        self.assertIn('[ -n "${DISPLAY:-}" ] && [ "$d" = "$DISPLAY" ] && return 0', self.src)
        self.assertIn("{ tr '\\0' '\\n' < \"/proc/$p/environ\"; } 2>/dev/null", self.src)

    def test_wm_supervisor_is_guarded(self):
        self.assertIn("if command -v xfwm4 >/dev/null 2>&1; then", self.src)
        self.assertIn("xfwm4 could not be executed (rc=$rc); not restarting", self.src)
        self.assertIn("xfwm4 is not installed; window manager supervisor skipped", self.src)

    def test_autostart_early_guards_mkdir(self):
        self.assertIn('mkdir -p "$early/autostart" 2>/dev/null || return 0', self.src)

    def test_zygote_output_is_logged(self):
        self.assertIn('>>"$HOME/.cache/lumina-zygote.log" 2>&1 &', self.src)

    def test_accessibility_failures_are_logged(self):
        for marker in ("gsettings toolkit-accessibility failed",
                       "gsettings screen-reader-enabled failed",
                       "a11y bus IsEnabled failed",
                       "a11y bus ScreenReaderEnabled failed",
                       "orca exited rc=$?"):
            self.assertIn(marker, self.src, marker)

    def test_welcomed_touch_failure_is_logged(self):
        self.assertIn('touch "$CONF/welcomed" 2>/dev/null || slog "could not write $CONF/welcomed"', self.src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
