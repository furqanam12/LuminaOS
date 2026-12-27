#!/usr/bin/env python3
"""Tests for the static code-quality scanner and the fixes it drove (LUMI-113).

Covers the scanner's detection rules on synthetic files, the repository-wide
regression contract (no bare excepts, no silent except-pass in tools/, no
marker comments, no stray print() in tools/), and the logged fallbacks that
replaced the silent except-pass blocks in tools/.
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCANNER = ROOT / "tools" / "code-quality-scan.py"
# LUMI-90's pending commit 36b8dc6 uses these imports in new test bodies; keep
# them so merging that branch does not leave a NameError.
PENDING_LUMI90_IMPORTS = {
    ("tools/test-journeys.py", "os"),
    ("tools/test-stage4.py", "os"),
    ("tools/test-stage5.py", "sys"),
}
KNOWN_DEAD_TOOLS_FUNCTIONS = {("tools/brand-render.py", "render_orbit")}


def load_tool(name):
    spec = importlib.util.spec_from_file_location("lumina_tool_" + name, ROOT / "tools" / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def load_scanner():
    spec = importlib.util.spec_from_file_location("lumina_code_quality_scan", SCANNER)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class ScannerUnitTests(unittest.TestCase):
    def setUp(self):
        self.scanner = load_scanner()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "src" / "lib").mkdir(parents=True)
        (self.root / "tools").mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, relpath, text):
        path = self.root / relpath
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text).lstrip("\n"), encoding="utf-8")
        return path

    def scan_text(self, relpath, text, category=None):
        path = self.write(relpath, text)
        found = self.scanner.scan([path], root=self.root)
        if category is not None:
            found = [f for f in found if f["category"] == category]
        return found

    def test_bare_except_is_flagged(self):
        found = self.scan_text("tools/a.py", """
            def f():
                try:
                    return 1
                except:
                    return 2
        """, "bare-except")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["line"], 4)
        self.assertEqual(found[0]["name"], "except:")

    def test_except_exception_pass_is_flagged_but_logged_and_narrow_excepts_are_not(self):
        found = self.scan_text("tools/a.py", """
            import logging
            log = logging.getLogger("x")

            def silent():
                try:
                    return 1
                except Exception:
                    pass

            def silent_base():
                try:
                    return 1
                except BaseException:
                    pass

            def logged():
                try:
                    return 1
                except Exception as exc:
                    log.debug("failed: %s", exc)

            def narrow():
                try:
                    return 1
                except ValueError:
                    pass
        """, "except-pass")
        self.assertEqual([f["line"] for f in found], [7, 13])

    def test_unused_imports_and_usage_detection(self):
        found = self.scan_text("tools/a.py", """
            from __future__ import annotations
            import os
            import sys as system
            import json
            import base64  # noqa: F401
            from pathlib import Path
            from collections import OrderedDict
            from typing import List
            from os.path import *

            __all__ = ["Path"]

            def f(x: "OrderedDict") -> List[int]:
                return [len(system.argv), x]
        """, "unused-import")
        self.assertEqual({f["name"] for f in found}, {"os", "json"})

    def test_marker_comments_only(self):
        found = self.scan_text("tools/a.py", """
            # TODO: remove this
            # fixme lowercase is not a marker
            TEXT = "FIXME in a string is not a comment"
            # XXX old hack
        """, "marker")
        self.assertEqual([(f["line"], f["name"]) for f in found], [(1, "TODO"), (4, "XXX")])

    def test_unused_function_detection_and_framework_skips(self):
        found = self.scan_text("tools/a.py", """
            import unittest
            from html.parser import HTMLParser

            def used():
                return 1

            def dead():
                return 2

            def caller():
                return used()

            class MyTests(unittest.TestCase):
                def test_something(self):
                    pass

            class Parser(HTMLParser):
                def handle_starttag(self, tag, attrs):
                    pass

            class Http:
                def do_POST(self):
                    pass

            if __name__ == "__main__":
                caller()
        """, "unused-function")
        self.assertEqual([f["name"] for f in found], ["dead"])

    def test_cross_file_and_string_references_count(self):
        first = self.write("tools/a.py", "def shared():\n    return 1\n\ndef other():\n    return 2\n")
        second = self.write("tools/b.py", "import a\n\n\ndef use():\n    return getattr(a, 'other')() + a.shared()\n\n\nif __name__ == '__main__':\n    use()\n")
        found = self.scanner.scan([first, second], root=self.root)
        self.assertEqual([f for f in found if f["category"] == "unused-function"], [])

    def test_print_flagged_only_in_library_code(self):
        lib = self.scan_text("src/lib/lumina/mod.py", """
            def debug():
                print("library debug")
        """, "print-in-library")
        self.assertEqual(len(lib), 1)
        self.assertEqual(lib[0]["file"], "src/lib/lumina/mod.py")
        tools = self.scan_text("tools/cli.py", """
            print("cli output")
        """, "print-in-library")
        self.assertEqual(tools, [])

    def test_clean_module_has_no_findings(self):
        found = self.scan_text("src/lib/lumina/clean.py", '''
            """Clean module."""
            import os


            def join(a, b):
                return os.path.join(a, b)
        ''')
        self.assertEqual(found, [])


class RepositoryQualityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scanner = load_scanner()
        cls.paths = cls.scanner.default_paths(ROOT)
        cls.findings = cls.scanner.scan(root=ROOT)
        cls.tools = [f for f in cls.findings if f["file"].startswith("tools/")]

    def test_scanner_covers_src_and_tools(self):
        self.assertGreaterEqual(len(self.paths), 55)
        names = {p.name for p in self.paths}
        self.assertIn("api.py", names)
        self.assertIn("release-gate.py", names)
        self.assertIn("code-quality-scan.py", names)

    def test_no_syntax_or_read_errors(self):
        bad = [f for f in self.findings if f["category"] in ("syntax-error", "read-error")]
        self.assertEqual(bad, [])

    def test_no_bare_except_or_marker_comments_repo_wide(self):
        bad = [f for f in self.findings if f["category"] in ("bare-except", "marker")]
        self.assertEqual(bad, [])

    def test_tools_have_no_silent_except_pass(self):
        bad = [f for f in self.tools if f["category"] == "except-pass"]
        self.assertEqual(bad, [])

    def test_tools_unused_imports_are_only_pending_lumi90(self):
        found = {(f["file"], f["name"]) for f in self.tools if f["category"] == "unused-import"}
        self.assertEqual(found - PENDING_LUMI90_IMPORTS, set())

    def test_tools_unused_functions_are_only_known_dead_code(self):
        found = {(f["file"], f["name"]) for f in self.tools if f["category"] == "unused-function"}
        self.assertEqual(found - KNOWN_DEAD_TOOLS_FUNCTIONS, set())


class LoggedExceptTests(unittest.TestCase):
    def test_build_manifest_git_revision_logs_and_returns_none(self):
        tool = load_tool("build-manifest")
        with patch.object(tool.subprocess, "run", side_effect=OSError("git missing")):
            with self.assertLogs("lumina.build-manifest", level="DEBUG") as logs:
                self.assertIsNone(tool.git_revision("."))
        self.assertIn("git missing", "\n".join(logs.output))

    def test_evidence_git_helpers_log_and_fall_back(self):
        tool = load_tool("evidence")
        with patch.object(tool.subprocess, "run", side_effect=OSError("git missing")):
            with self.assertLogs("lumina.evidence", level="DEBUG") as logs:
                self.assertIsNone(tool.git_head("."))
                self.assertFalse(tool.git_tree_dirty("."))
                self.assertIsNone(tool.git_changed_paths(".", "a", "b"))
        joined = "\n".join(logs.output)
        self.assertIn("git rev-parse HEAD failed", joined)
        self.assertIn("git status failed", joined)
        self.assertIn("git diff a..b failed", joined)

    def test_ux_evidence_wait_for_logs_probe_failure(self):
        tool = load_tool("ux-evidence")

        def boom():
            raise RuntimeError("probe boom")

        with self.assertLogs("lumina.ux-evidence", level="DEBUG") as logs:
            self.assertIsNone(tool.wait_for(boom, timeout=0.02, interval=0.01))
        self.assertIn("probe boom", "\n".join(logs.output))

    def test_ux_evidence_close_app_windows_logs_failure(self):
        tool = load_tool("ux-evidence")
        with patch.object(tool, "app_windows", return_value=[{"xid": 42}]), \
                patch.object(tool, "close_window", side_effect=RuntimeError("gone")), \
                patch.object(tool.time, "sleep"):
            with self.assertLogs("lumina.ux-evidence", level="DEBUG") as logs:
                tool.close_app_windows()
        self.assertIn("closing window 42 failed", "\n".join(logs.output))

    def test_endurance_sample_logs_file_nr_failure(self):
        tool = load_tool("endurance")
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "sys" / "fs" / "file-nr").mkdir(parents=True)
            (Path(tmp) / "stat").write_text("cpu 1 0 1 8 0 0 0 0 0 0\n", encoding="utf-8")
            (Path(tmp) / "meminfo").write_text("MemTotal: 1000 kB\nMemAvailable: 500 kB\n", encoding="utf-8")
            (Path(tmp) / "net").mkdir()
            (Path(tmp) / "net" / "dev").write_text(
                "Inter-|   Receive\n face |bytes\n  eth0: 1 2 3 4 5 6 7 8 9 10\n", encoding="utf-8")
            with self.assertLogs("lumina.endurance", level="DEBUG") as logs:
                sample = tool.sample(proc_root=tmp, home=tmp)
        self.assertIsNotNone(sample)
        self.assertEqual(sample["fd_count"], 0)
        self.assertIn("could not read file-nr", "\n".join(logs.output))

    def test_ui_harness_send_logs_client_disconnect(self):
        tool = load_tool("ui-harness")

        class BrokenWFile:
            def write(self, body):
                raise BrokenPipeError("client gone")

        class FakeHandler:
            wfile = BrokenWFile()

            def send_response(self, code):
                pass

            def send_header(self, key, value):
                pass

            def end_headers(self):
                pass

        with self.assertLogs("lumina.ui-harness", level="DEBUG") as logs:
            tool.H._send(FakeHandler(), 200, "text/plain", "hello")
        self.assertIn("client disconnected", "\n".join(logs.output))


class CliTests(unittest.TestCase):
    def test_cli_json_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            clean = Path(tmp) / "clean.py"
            clean.write_text("import os\n\n\ndef f():\n    return os.getcwd()\n\n\nif __name__ == '__main__':\n    f()\n", encoding="utf-8")
            dirty = Path(tmp) / "dirty.py"
            dirty.write_text("def f():\n    try:\n        return 1\n    except:\n        return 2\n\n\nif __name__ == '__main__':\n    f()\n", encoding="utf-8")
            ok = subprocess.run([sys.executable, str(SCANNER), "--json", "--root", tmp, str(clean)],
                                capture_output=True, text=True, timeout=60)
            self.assertEqual(ok.returncode, 0, ok.stderr)
            self.assertEqual(json.loads(ok.stdout)["findings"], [])
            bad = subprocess.run([sys.executable, str(SCANNER), "--json", "--root", tmp, str(dirty)],
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(bad.returncode, 1, bad.stderr)
            cats = [f["category"] for f in json.loads(bad.stdout)["findings"]]
            self.assertEqual(cats, ["bare-except"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
