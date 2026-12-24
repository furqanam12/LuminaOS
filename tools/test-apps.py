#!/usr/bin/env python3
"""Regression checks for the LUMI-21 built-in app page audit (P1/P2)."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "src/lib/lumina/api.py"


class AppPageAuditTests(unittest.TestCase):
    def read(self, rel):
        return (ROOT / rel).read_text(encoding="utf-8")

    def test_inline_javascript_syntax_all_app_pages(self):
        node = shutil.which("node")
        self.assertIsNotNone(node, "node is required for inline JavaScript validation")
        pages = sorted((ROOT / "src/ui/apps").glob("*.html"))
        self.assertEqual(len(pages), 19)
        for path in pages:
            blocks = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)</script>", path.read_text(encoding="utf-8"))
            self.assertTrue(blocks, path.name)
            for block in blocks:
                result = subprocess.run([node, "--check"], input=block, capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(result.returncode, 0, path.name + ": " + result.stderr)

    def test_settings_apps_page_does_not_crash(self):
        settings = self.read("src/ui/apps/settings.html")
        self.assertNotIn("querySelector('[data-go=\"\"]')", settings)
        self.assertIn("id: 'open-store'", settings)
        self.assertIn("on('open-store', 'click', () => L.app('store'))", settings)
        self.assertIn("if (e.dataset.go) e.onclick = () => go(e.dataset.go)", settings)
        self.assertIn("const apps = await L.get('/api/apps');", settings)

    def test_settings_p2_fixes(self):
        settings = self.read("src/ui/apps/settings.html")
        for marker in ("closest('.row')", "querySelector('.rt small')", "backup: 'backup'",
                       "const msg = (t, err) =>", "data-lens=", "async function lensAction(x)",
                       "Device specifications copied to the clipboard.", "Could not load this page.",
                       "updMode === 'install'", "slider('br', s.brightness ?? 100, 5, 100)",
                       "slider('brt', s.brightness||100, 5, 100)", "Brightness not changed",
                       "Couldn't open network settings", "power('lock', tr('settings.lock', 'Lock'))",
                       "power('suspend', tr('settings.sleep', 'Sleep'))", "power('hibernate', tr('settings.hibernate', 'Hibernate'))",
                       "Could not save that Data Saver setting.", "Could not change this startup app.",
                       "id=\"uinfo\"", "Default settings restored. Your previous configuration was saved as a revision."):
            self.assertIn(marker, settings, "settings.html missing " + marker)

    def test_settings_backup_deep_link_resolves(self):
        node = shutil.which("node")
        self.assertIsNotNone(node)
        settings = self.read("src/ui/apps/settings.html")
        m = re.search(r"const PAGE_ARG = \{[\s\S]*?\};", settings)
        fn = re.search(r"function resolvePage\(args\) \{[\s\S]*?\n\}", settings)
        self.assertTrue(m and fn)
        script = (m.group(0) + "\n" + fn.group(0) + "\n"
                  "console.log(JSON.stringify([resolvePage(['backup']), resolvePage(['--page','backup']), resolvePage(['backup-restore'])]));")
        out = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), ["backup", "backup", "backup"])

    def test_rescue_kernels_accepts_top_level_array(self):
        node = shutil.which("node")
        self.assertIsNotNone(node)
        rescue = self.read("src/ui/apps/rescue.html")
        m = re.search(r"const ks = ([^;]+);", rescue)
        self.assertTrue(m)
        script = ("const r = {ok:true, kernels:[{version:'6.12', current:true}]};"
                  "const ks = " + m.group(1) + ";console.log(JSON.stringify(ks));")
        out = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out)[0]["version"], "6.12")
        for marker in ("failPills(tr('rescue.status_unavailable', 'Status unavailable'))", "r.note || r.message"):
            self.assertIn(marker, rescue)

    def test_compat_wizard_handles_open_path_arguments(self):
        compat = self.read("src/ui/apps/compat.html")
        api = API.read_text(encoding="utf-8")
        for flag in ("--setup-wine", "--setup-android", "--mac-file"):
            self.assertIn(flag, api)
            self.assertIn(flag, compat)
        for marker in ("inspectMac(", "onArgs: handleArgs", "handleArgs(LWin.args)",
                       "if (!r || !r.ok) return error((r && r.error) || tr('compat.term_open_failed', 'Could not open a terminal.'))",
                       "if (!r || !r.ok) return error((r && r.error) || tr('compat.kali_open_failed', 'Could not open the Kali terminal.'))"):
            self.assertIn(marker, compat)

    def test_store_detail_install_and_errors(self):
        store = self.read("src/ui/apps/store.html")
        for marker in ("if ($('#dget')) $('#dget').onclick = () => install([a.id]);",
                       "compatibility === 'Unsupported'", "compatibility === 'Experimental'",
                       "backTo = page || 'home'", "go(backTo || 'home')", "is a command-line app",
                       "Could not start installation", "Could not uninstall"):
            self.assertIn(marker, store)

    def test_files_performance_updates_welcome_photos_fixes(self):
        files = self.read("src/ui/apps/files.html")
        self.assertNotIn("e.key.length > 8", files)
        for marker in ("e.key === 'ArrowLeft' || e.key === 'ArrowRight'", "L.esc(tr('files.folder_suffix', '{name} folder', { name: q.name }))",
                       "if (!e) return; redoStack.push(e)"):
            self.assertIn(marker, files)
        self.assertIn("s.cpu == null ? NaN : Number(s.cpu)", self.read("src/ui/apps/performance.html"))
        updates = self.read("src/ui/apps/updates.html")
        for marker in ("Could not reach the update service.", "dataSaver = !!info.dataSaver"):
            self.assertIn(marker, updates)
        welcome = self.read("src/ui/apps/welcome.html")
        for marker in ("Installer unavailable", "if (!r || !r.ok)"):
            self.assertIn(marker, welcome)
        self.assertIn("Could not load your photos.", self.read("src/ui/apps/photos.html"))

    def test_notepad_snip_calculator_taskmgr_fixes(self):
        notepad = self.read("src/ui/apps/notepad.html")
        for marker in ("syncIn(); renderTabs(); find(1); scheduleDraft();", "newDoc(it.path || null, it.text)"):
            self.assertIn(marker, notepad)
        snip = self.read("src/ui/apps/snip.html")
        for marker in ("Screenshot copied to the clipboard.", "Could not copy"):
            self.assertIn(marker, snip)
        self.assertIn("localStorage.calcMem", self.read("src/ui/apps/calculator.html"))
        taskmgr = self.read("src/ui/apps/taskmgr.html")
        for marker in ("Run in Terminal?", "L.post('/api/launch', { id: m.id })"):
            self.assertIn(marker, taskmgr)

    def test_i18n_wired_into_app_pages(self):
        for rel in ("src/ui/apps/settings.html", "src/ui/apps/rescue.html", "src/ui/apps/store.html",
                    "src/ui/apps/files.html", "src/ui/apps/updates.html", "src/ui/apps/security.html",
                    "src/ui/apps/maintenance.html", "src/ui/apps/about.html", "src/ui/apps/welcome.html",
                    "src/ui/apps/notepad.html", "src/ui/apps/calculator.html", "src/ui/apps/photos.html",
                    "src/ui/apps/snip.html", "src/ui/apps/taskmgr.html", "src/ui/apps/performance.html",
                    "src/ui/apps/ai-assistant.html"):
            src = self.read(rel)
            self.assertTrue("L.t(k)" in src or "L.tr(k" in src, rel)
            self.assertIn("L.on('i18n'", src, rel)


if __name__ == "__main__":
    unittest.main(verbosity=2)
