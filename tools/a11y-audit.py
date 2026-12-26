#!/usr/bin/env python3
"""Static accessibility audit for the LuminaOS UI (LUMI-45).

Parses every shell and app page for unlabeled interactive elements, images
without alt text and documents without a language, and checks the keyboard /
screen-reader wiring in lumina.js, window.js, api.py and lumina-session.
Target: zero unlabeled interactive elements.  Runs as a unittest suite so
tools/run-tests.sh counts it like every other suite.
"""
import glob
import html
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UI = os.path.join(ROOT, "src", "ui")
PAGES = sorted(glob.glob(os.path.join(UI, "*.html")) + glob.glob(os.path.join(UI, "apps", "*.html")))

NAME_ATTRS = re.compile(r"\b(aria-label|aria-labelledby|title|data-i18n-aria|data-i18n-title)\s*=")
FIELD_NAME_ATTRS = re.compile(r"\b(aria-label|aria-labelledby|title|placeholder|data-i18n-aria|data-i18n-placeholder)\s*=")


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def visible_text(fragment):
    text = re.sub(r"<svg\b.*?</svg>", "", fragment, flags=re.S)
    text = re.sub(r"<[^>]+>", "", text)
    return html.unescape(text).strip()


def wrapped_in_label(source, start):
    """True when the tag at `start` sits inside a <label> with text."""
    before = source[:start]
    open_at = before.rfind("<label")
    close_at = before.rfind("</label>")
    if open_at < 0 or open_at < close_at:
        return False
    end = source.find("</label>", start)
    if end < 0:
        return False
    return bool(visible_text(source[open_at:end]))


def audit_page(path):
    source = read(path)
    rel = os.path.relpath(path, ROOT).replace("\\", "/")
    issues = []

    m = re.search(r"<html\b([^>]*)>", source)
    if not m or not re.search(r"\blang\s*=", m.group(1)):
        issues.append((rel, "html", "missing lang attribute"))
    if m and not re.search(r"\bdir\s*=", m.group(1)):
        issues.append((rel, "html", "missing dir attribute"))

    for m in re.finditer(r"<img\b([^>]*)>", source):
        if not re.search(r"\balt\s*=", m.group(1)):
            issues.append((rel, "img", m.group(0)[:90].replace("\n", " ")))

    for m in re.finditer(r"<button\b([^>]*)>(.*?)</button>", source, re.S):
        attrs, inner = m.group(1), m.group(2)
        if NAME_ATTRS.search(attrs):
            continue
        if visible_text(inner) or "${" in inner:
            continue
        issues.append((rel, "button", m.group(0)[:100].replace("\n", " ")))

    for tag in ("input", "select", "textarea"):
        for m in re.finditer(r"<%s\b([^>]*)>" % tag, source):
            attrs = m.group(1)
            if tag == "input" and re.search(r"type\s*=\s*[\"']?hidden", attrs):
                continue
            if FIELD_NAME_ATTRS.search(attrs):
                continue
            idm = re.search(r"\bid\s*=\s*[\"']([^\"']+)[\"']", attrs)
            if idm and re.search(r"<label[^>]*\bfor\s*=\s*[\"']%s[\"']" % re.escape(idm.group(1)), source):
                continue
            if wrapped_in_label(source, m.start()):
                continue
            if "${" in attrs:
                continue
            issues.append((rel, tag, m.group(0)[:100].replace("\n", " ")))

    for m in re.finditer(r"<([a-z]+)\b([^>]*\brole\s*=\s*[\"']button[\"'][^>]*)>(.*?)</\1>", source, re.S):
        attrs, inner = m.group(2), m.group(3)
        if NAME_ATTRS.search(attrs):
            continue
        if visible_text(inner) or "${" in inner:
            continue
        issues.append((rel, "role=button", m.group(0)[:100].replace("\n", " ")))

    return issues


def audit_all():
    issues = []
    for page in PAGES:
        issues.extend(audit_page(page))
    return issues


class StaticAccessibilityAudit(unittest.TestCase):
    def test_pages_are_discovered(self):
        self.assertGreaterEqual(len(PAGES), 26, "expected shell + app pages")

    def test_every_page_declares_language_and_direction(self):
        bad = [i for i in audit_all() if i[1] == "html"]
        self.assertEqual(bad, [], "pages missing lang/dir: %s" % bad[:8])

    def test_every_image_has_alt_text(self):
        bad = [i for i in audit_all() if i[1] == "img"]
        self.assertEqual(bad, [], "images without alt: %s" % bad[:8])

    def test_every_button_has_an_accessible_name(self):
        bad = [i for i in audit_all() if i[1] == "button"]
        self.assertEqual(bad, [], "unlabeled buttons: %s" % bad[:8])

    def test_every_form_control_has_an_accessible_name(self):
        bad = [i for i in audit_all() if i[1] in ("input", "select", "textarea")]
        self.assertEqual(bad, [], "unlabeled form controls: %s" % bad[:8])

    def test_role_button_elements_have_names(self):
        bad = [i for i in audit_all() if i[1] == "role=button"]
        self.assertEqual(bad, [], "unlabeled role=button: %s" % bad[:8])

    def test_zero_unlabeled_interactive_elements(self):
        issues = audit_all()
        self.assertEqual(len(issues), 0, "unlabeled interactive elements: %s" % issues[:10])

    def test_live_regions_for_toasts_and_notifications(self):
        toasts = read(os.path.join(UI, "toasts.html"))
        overlay = read(os.path.join(UI, "overlay.html"))
        self.assertIn('role="region" aria-live="polite"', toasts)
        self.assertIn("t.setAttribute('role', 'status')", toasts)
        self.assertIn('id="nlist" aria-live="polite"', overlay)

    def test_window_caption_buttons_are_labeled(self):
        js = read(os.path.join(UI, "js", "window.js"))
        for marker in ("aria-label=\"${tr('win.minimise', 'Minimise')}\"",
                       "aria-label=\"${tr('win.maximise', 'Maximise')}\"",
                       "aria-label=\"${tr('win.close', 'Close')}\"",
                       "mx.setAttribute('aria-label', mx.title)",
                       "aria-label=\"${ZONE_NAMES[c[0]] || 'Snap window'}\""):
            self.assertIn(marker, js)

    def test_keyboard_layer_covers_roving_arrows_skip_link_and_tabs(self):
        js = read(os.path.join(UI, "js", "lumina.js"))
        for marker in ("const ROVING_GROUPS =", "function arrowNav(e)", "function addSkipLink()",
                       "function syncRoving(group)", "data-roving", "aria-selected", "aria-current",
                       "aria-pressed", "role', cls === 'tab' ? 'tab' : 'button'",
                       "'.tab .tx'", "'.hdots i'", "'#strip img'", "'#gal [data-g]'", "'th[data-k]'",
                       "tr[data-pid], tr[data-n]", "e.key === 'Enter' && typeof el.ondblclick === 'function'"):
            self.assertIn(marker, js, marker)

    def test_skip_link_and_high_contrast_wallpaper_css(self):
        css = read(os.path.join(UI, "css", "lumina.css"))
        for marker in (".skip-link {", "html.high-contrast .wall, html.high-contrast .bgw",
                       "html.high-contrast.light .wall", ".light .pill.ok, .light .ok",
                       ".light .pill.no, .light .pill.warn, .light .bad"):
            self.assertIn(marker, css, marker)

    def test_welcome_enter_does_not_double_activate_buttons(self):
        welcome = read(os.path.join(UI, "apps", "welcome.html"))
        self.assertIn("t.closest('button, input, select, textarea, a, [contenteditable]')", welcome)

    def test_settings_rows_label_their_controls(self):
        settings = read(os.path.join(UI, "apps", "settings.html"))
        self.assertIn("Give every control inside a settings row an accessible name", settings)
        self.assertIn("c.setAttribute('aria-label', c.getAttribute('title') || label)", settings)
        for marker in ("'Sticky keys'", "'Slow keys'", "'Mouse keys'", "'Bounce keys'",
                       "/api/accessibility/keys", "AT-SPI bridge"):
            self.assertIn(marker, settings, marker)

    def test_orca_bridge_wiring(self):
        api = read(os.path.join(ROOT, "src", "lib", "lumina", "api.py"))
        session = read(os.path.join(ROOT, "src", "bin", "lumina-session"))
        for marker in ("def _a11y_bus_set", "org.a11y.Status", "toolkit-accessibility",
                       "screen-reader-enabled", "def apply_xkbset_feature", "_xkbset_state",
                       "def _a11y_bus_get", "text-scaling-factor", "enable-animations",
                       "HighContrast"):
            self.assertIn(marker, api, marker)
        for marker in ("export NO_AT_BRIDGE=0", "atk-bridge", "toolkit-accessibility",
                       "org.a11y.Status", "ScreenReaderEnabled", "orca --replace"):
            self.assertIn(marker, session, marker)
        self.assertNotIn("export NO_AT_BRIDGE=1", session)
        packages = read(os.path.join(ROOT, "packages.list"))
        for pkg in ("xkbset", "x11-apps", "gnome-themes-extra", "orca", "at-spi2-core"):
            self.assertIn(pkg, packages, pkg)

    def test_high_contrast_widget_glass_and_accent_solid(self):
        desktop = read(os.path.join(UI, "desktop.html"))
        self.assertIn(".wg.glass { --glass: rgba(14,14,20,.55);", desktop)
        self.assertIn(".light .wg.glass { --glass: rgba(250,250,252,.6);", desktop)
        self.assertIn(".high-contrast .wg.glass { --glass: rgba(0,0,0,.9); }", desktop)
        self.assertIn(".high-contrast.light .wg.glass { --glass: rgba(255,255,255,.96); }", desktop)
        for page in ("apps/store.html", "apps/check.html", "apps/compat.html", "apps/calculator.html",
                     "apps/ai-assistant.html", "apps/rescue.html"):
            source = read(os.path.join(UI, page))
            self.assertNotIn("background: var(--accent); color: #fff", source, page)


if __name__ == "__main__":
    issues = audit_all()
    print("a11y-audit: %d pages scanned, %d unlabeled interactive elements" % (len(PAGES), len(issues)))
    for issue in issues[:40]:
        print("  %s [%s] %s" % issue)
    unittest.main(verbosity=2)
