#!/usr/bin/env python3
"""Static accessibility audit for the LuminaOS UI (LUMI-45, extended LUMI-95).

Parses every shell and app page for unlabeled interactive elements, images
without alt text and documents without a language, checks the keyboard /
screen-reader wiring in lumina.js, window.js, api.py and lumina-session, and
audits the parts a markup scan alone misses: icon-only buttons that only have
a tooltip, JS-generated controls and dialogs, modal semantics, positive
tabindex, light-theme text contrast, decorative icons, and the Cairo-drawn
greeter's AT-SPI accessible tree.  Runs as a unittest suite so
tools/run-tests.sh counts it like every other suite.
"""
import ast
import glob
import html
import os
import re
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UI = os.path.join(ROOT, "src", "ui")
PAGES = sorted(glob.glob(os.path.join(UI, "*.html")) + glob.glob(os.path.join(UI, "apps", "*.html")))
GREETER = os.path.join(ROOT, "system", "usr", "libexec", "lumina", "lumina-greeter.py")

NAME_ATTRS = re.compile(r"\b(aria-label|aria-labelledby|title|data-i18n-aria|data-i18n-title)\s*=")
FIELD_NAME_ATTRS = re.compile(r"\b(aria-label|aria-labelledby|title|placeholder|data-i18n-aria|data-i18n-placeholder)\s*=")
ARIA_NAME_ATTRS = re.compile(r"\b(aria-label|aria-labelledby)\s*=")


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


def role_button_elements(source):
    """Yield (start, attrs, inner) for role=button elements, balancing nested tags."""
    for m in re.finditer(r"<([a-z][a-z0-9]*)\b([^>]*\brole\s*=\s*[\"']button[\"'][^>]*)>", source):
        tag, attrs = m.group(1), m.group(2)
        open_re = re.compile(r"<%s\b" % tag)
        close_re = re.compile(r"</%s\s*>" % tag)
        depth, pos, end = 1, m.end(), None
        while depth and pos < len(source):
            om = open_re.search(source, pos)
            cm = close_re.search(source, pos)
            if not cm:
                break
            if om and om.start() < cm.start():
                depth += 1
                pos = om.end()
            else:
                depth -= 1
                if depth == 0:
                    end = cm.start()
                pos = cm.end()
        inner = source[m.end():end] if end is not None else source[m.end():pos]
        yield m.start(), attrs, inner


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

    for start, attrs, inner in role_button_elements(source):
        if NAME_ATTRS.search(attrs):
            continue
        if visible_text(inner) or "${" in inner:
            continue
        issues.append((rel, "role=button", source[start:start + 100].replace("\n", " ")))

    return issues


def audit_all():
    issues = []
    for page in PAGES:
        issues.extend(audit_page(page))
    return issues


def title_only_controls():
    """Icon-only buttons/role=button elements whose only name is a tooltip."""
    bad = []
    for page in PAGES:
        source = read(page)
        rel = os.path.relpath(page, ROOT).replace("\\", "/")
        for m in re.finditer(r"<button\b([^>]*)>(.*?)</button>", source, re.S):
            attrs, inner = m.group(1), m.group(2)
            if visible_text(inner) or "${" in inner:
                continue
            if not ARIA_NAME_ATTRS.search(attrs):
                bad.append((rel, "button", m.group(0)[:100].replace("\n", " ")))
        for start, attrs, inner in role_button_elements(source):
            if visible_text(inner) or "${" in inner:
                continue
            if not ARIA_NAME_ATTRS.search(attrs):
                bad.append((rel, "role=button", source[start:start + 100].replace("\n", " ")))
    return bad


# ---------------------------------------------------------------- contrast
DARK_BASE = (0x16, 0x16, 0x1C)
LIGHT_BASE = (0xF6, 0xF6, 0xF9)
TOKENS = {
    "dark": {
        "--fg": (0xF2, 0xF2, 0xF7, 1.0),
        "--fg-2": (242, 242, 247, 0.72),
        "--fg-3": (242, 242, 247, 0.56),
        "--fg-4": (242, 242, 247, 0.36),
    },
    "light": {
        "--fg": (0x1C, 0x1C, 0x22, 1.0),
        "--fg-2": (28, 28, 34, 0.78),
        "--fg-3": (28, 28, 34, 0.72),
        "--fg-4": (28, 28, 34, 0.5),
    },
}
# Text that intentionally sits on an accent fill, a dark-only overlay or the
# wallpaper; the literal colour is not measured against the page surface.
ON_ACCENT_OR_DARK = {
    ".message.user .bubble", ".send", ".k.eq", ".tab.active", ".lvl .num", ".av", ".acct-av",
    ".rail .badge", ".slide .tx", ".chip.on", ".chip.on svg",
    ".btn.primary", ".row .ri", ".quick .ri", ".badge", ".skip-link",
    ".avatar", ".tile.on .tc", ".desks .d i.on", ".desks .d.spaces i.on", ".cal .grid span.t", ".sres .ai .gl",
    ".sres .ai.sel", ".sres .ai.sel .sub", "#launchpad .search", "#launchpad .search input",
    "#launchpad .search input::placeholder", ".lpi", ".tw", "#tvhint", ".tvd", ".tvempty",
    ".pb", "#power .note", ".caps button", ".nav .ni", ".di span", ".cal-grid span.t",
    "#boot .bw", "#boot .bs", "#boot .bf", "#bell .n", ".empty", "#hint",
}


def parse_color(value):
    c = value.strip().lower()
    m = re.match(r"#([0-9a-f]{3})$", c)
    if m:
        h = m.group(1)
        return tuple(int(x * 2, 16) for x in h) + (1.0,)
    m = re.match(r"#([0-9a-f]{6})$", c)
    if m:
        h = m.group(1)
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (1.0,)
    m = re.match(r"rgba?\(([^)]+)\)", c)
    if m:
        parts = [p.strip() for p in m.group(1).split(",")]
        r, g, b = [float(x) for x in parts[:3]]
        a = float(parts[3]) if len(parts) > 3 else 1.0
        return (r, g, b, a)
    return None


def resolve_color(value, theme):
    """Literal colour or a theme token; None means runtime-checked (accent-text)."""
    v = value.strip()
    if v.startswith("var("):
        if "--accent-text" in v:
            return None
        m = re.match(r"var\((--[a-z0-9-]+)", v)
        if m and m.group(1) in TOKENS[theme]:
            return TOKENS[theme][m.group(1)]
        return None
    return parse_color(v)


def srgb_lum(rgb):
    def f(v):
        v = v / 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = rgb[:3]
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def over(fg, bg):
    a = fg[3]
    return tuple(fg[i] * a + bg[i] * (1 - a) for i in range(3))


def contrast_ratio(fg, bg):
    l1, l2 = srgb_lum(fg), srgb_lum(bg)
    if l1 < l2:
        l1, l2 = l2, l1
    return (l1 + 0.05) / (l2 + 0.05)


def css_rules():
    """Yield (relpath, selector, declarations) for every page style and CSS file."""
    files = sorted(glob.glob(os.path.join(UI, "*.html")) + glob.glob(os.path.join(UI, "apps", "*.html")) +
                   glob.glob(os.path.join(UI, "css", "*.css")))
    for path in files:
        source = read(path)
        rel = os.path.relpath(path, ROOT).replace("\\", "/")
        blocks = re.findall(r"<style[^>]*>(.*?)</style>", source, re.S) if path.endswith(".html") else [source]
        css = re.sub(r"/\*.*?\*/", "", "\n".join(blocks), flags=re.S)
        for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
            sel = " ".join(m.group(1).split())
            body = m.group(2)
            for one in sel.split(","):
                one = one.strip()
                if one:
                    yield rel, one, body


def contrast_findings():
    rules = list(css_rules())
    light_overrides = {}
    for rel, sel, body in rules:
        if sel.startswith(".light "):
            cm = re.search(r"(?<![-\w])color\s*:\s*([^;]+)", body)
            if cm:
                bm = re.search(r"(?<![-\w])background(?:-color)?\s*:\s*([^;]+)", body)
                bg = parse_color(bm.group(1).split()[0]) if bm else None
                light_overrides[sel[len(".light "):].strip()] = (cm.group(1).strip(), bg)
    bad = []
    for rel, sel, body in rules:
        if re.search(r":(hover|active|focus|disabled|focus-visible)", sel):
            continue
        if sel.startswith(".light "):
            base_sel = sel[len(".light "):].strip()
            themes = ["light"]
        else:
            base_sel = sel
            themes = ["dark", "light"]
        if base_sel in ON_ACCENT_OR_DARK or ".high-contrast" in sel:
            continue
        cm = re.search(r"(?<![-\w])color\s*:\s*([^;]+)", body)
        if not cm:
            continue
        raw = cm.group(1).strip()
        bg_lit = None
        bm = re.search(r"(?<![-\w])background(?:-color)?\s*:\s*([^;]+)", body)
        if bm:
            bg_lit = parse_color(bm.group(1).split()[0])
        is_icon = base_sel.endswith("svg") or base_sel.endswith("img")
        fm = re.search(r"font-size\s*:\s*([0-9.]+)px", body)
        large = bool(fm and float(fm.group(1)) >= 24)
        threshold = 3.0 if (is_icon or large) else 4.5
        for theme in themes:
            base = DARK_BASE if theme == "dark" else LIGHT_BASE
            if theme == "light" and not sel.startswith(".light ") and base_sel in light_overrides:
                raw_eff, bg_lit = light_overrides[base_sel]
            else:
                raw_eff = raw
            col = resolve_color(raw_eff, theme)
            if col is None:
                continue
            bg = over(bg_lit, base) if bg_lit else base
            ratio = contrast_ratio(over(col, bg), bg)
            if ratio < threshold:
                bad.append((rel, sel, raw_eff, theme, round(ratio, 2)))
    return bad


# ---------------------------------------------------------------- greeter
def greeter_ast():
    source = read(GREETER)
    tree = ast.parse(source, filename=GREETER)
    labels = None
    cls_src = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "A11Y_LABELS" for t in node.targets):
            labels = ast.literal_eval(node.value)
        if isinstance(node, ast.ClassDef) and node.name == "GreeterA11y":
            cls_src = ast.get_source_segment(source, node)
    return source, labels, cls_src


def load_greeter_a11y():
    """Exec GreeterA11y against stub GTK/Atk/Gdk widgets (no display needed)."""
    source, labels, cls_src = greeter_ast()
    if labels is None or cls_src is None:
        raise AssertionError("greeter A11Y_LABELS / GreeterA11y missing")

    class Acc:
        def __init__(self):
            self.name = ""
            self.description = ""
            self.role = None

        def set_name(self, v):
            self.name = v

        def set_description(self, v):
            self.description = v

        def set_role(self, v):
            self.role = v

    class Widget:
        def __init__(self, kind):
            self.kind = kind
            self.acc = Acc()
            self.visible = False
            self.opacity = 1.0
            self.can_focus = True
            self.focus_on_click = True
            self.handlers = {}
            self.pos = (0, 0)
            self.size = (0, 0)
            self.text = ""
            self.props = {}
            self.destroyed = False

        def get_accessible(self):
            return self.acc

        def set_opacity(self, v):
            self.opacity = v

        def set_can_focus(self, v):
            self.can_focus = v

        def set_focus_on_click(self, v):
            self.focus_on_click = v

        def set_visibility(self, v):
            self.props["visibility"] = v

        def set_editable(self, v):
            self.props["editable"] = v

        def set_relief(self, v):
            self.props["relief"] = v

        def set_text(self, v):
            self.text = v

        def get_text(self):
            return self.text

        def connect(self, sig, cb, *args):
            self.handlers.setdefault(sig, []).append((cb, args))

        def emit(self, sig, *ev):
            for cb, args in self.handlers.get(sig, []):
                cb(self, *ev, *args)

        def show(self):
            self.visible = True

        def hide(self):
            self.visible = False

        def get_visible(self):
            return self.visible

        def set_size_request(self, w, h):
            self.size = (w, h)

        def destroy(self):
            self.destroyed = True

        def set_halign(self, v):
            pass

        def set_valign(self, v):
            pass

        def set_hexpand(self, v):
            pass

        def set_vexpand(self, v):
            pass

    class StyleCtx:
        def add_class(self, c):
            pass

    class Fixed(Widget):
        def __init__(self):
            super().__init__("fixed")
            self.children = []

        def put(self, w, x, y):
            w.pos = (x, y)
            self.children.append(w)

        def move(self, w, x, y):
            w.pos = (x, y)

        def remove(self, w):
            if w in self.children:
                self.children.remove(w)

        def get_style_context(self):
            return StyleCtx()

    class CssProvider:
        def load_from_data(self, data):
            self.data = data

    class StyleContext:
        @staticmethod
        def add_provider_for_screen(screen, provider, prio):
            pass

    class Align:
        FILL = "fill"

    class ReliefStyle:
        NONE = "none"

    class Role:
        PASSWORD_TEXT = "password text"
        ALERT = "alert"

    class Screen:
        @staticmethod
        def get_default():
            return object()

    FixedCls, CssProviderCls, StyleContextCls = Fixed, CssProvider, StyleContext
    AlignCls, ReliefStyleCls, RoleCls, ScreenCls = Align, ReliefStyle, Role, Screen

    class Gtk:
        Fixed = FixedCls
        CssProvider = CssProviderCls
        StyleContext = StyleContextCls
        Align = AlignCls
        ReliefStyle = ReliefStyleCls
        STYLE_PROVIDER_PRIORITY_APPLICATION = 600
        Entry = staticmethod(lambda: Widget("entry"))
        Button = staticmethod(lambda: Widget("button"))
        Label = staticmethod(lambda label="": Widget("label"))

    class Atk:
        Role = RoleCls

    class Gdk:
        Screen = ScreenCls

    ns = {"Gtk": Gtk, "Atk": Atk, "Gdk": Gdk, "time": time, "A11Y_LABELS": labels}
    exec(compile(cls_src, GREETER, "exec"), ns)
    return ns["GreeterA11y"], labels, Widget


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

    def test_icon_only_buttons_have_aria_label_not_just_title(self):
        bad = title_only_controls()
        self.assertEqual(bad, [], "icon-only controls with only a tooltip: %s" % bad[:10])

    def test_no_positive_tabindex(self):
        bad = []
        for path in PAGES + [os.path.join(UI, "js", "lumina.js"), os.path.join(UI, "js", "window.js")]:
            source = read(path)
            rel = os.path.relpath(path, ROOT).replace("\\", "/")
            for m in re.finditer(r"tabindex\s*=\s*[\"']?([1-9][0-9]*)", source):
                bad.append((rel, m.group(0)))
        self.assertEqual(bad, [], "positive tabindex breaks natural focus order: %s" % bad[:8])

    def test_modal_dialogs_declare_aria_modal(self):
        overlay = read(os.path.join(UI, "overlay.html"))
        for marker in ('role="dialog" aria-label="Start" aria-modal="true"',
                       'role="dialog" aria-label="Control Centre" aria-modal="true"',
                       'role="dialog" aria-label="Search" aria-modal="true"',
                       'role="dialog" aria-label="Command palette" aria-modal="true"',
                       'role="dialog" aria-label="Launchpad" aria-modal="true"',
                       'role="dialog" aria-label="Task view" aria-modal="true"',
                       'role="dialog" aria-label="Power" aria-modal="true"'):
            self.assertIn(marker, overlay, marker)
        self.assertIn('role="dialog" aria-label="Task view" aria-modal="true"', read(os.path.join(UI, "taskview.html")))
        js = read(os.path.join(UI, "js", "lumina.js"))
        self.assertIn('class="modal" role="dialog" aria-modal="true" aria-labelledby="${titleId}"', js)
        self.assertIn("aria-label=\"${L.esc(title || '')}\"", js)

    def test_js_generated_controls_have_accessible_names(self):
        js = read(os.path.join(UI, "js", "lumina.js"))
        for marker in ("const prevFocus = document.activeElement;",
                       "if (e.key === 'Tab') {",
                       "if (prevFocus && typeof prevFocus.focus === 'function')",
                       "L._menuPrev = document.activeElement;",
                       "const prev = L._menuPrev; L._menuPrev = null;",
                       "aria-hidden=\"true\" focusable=\"false\""):
            self.assertIn(marker, js, marker)
        desktop = read(os.path.join(UI, "desktop.html"))
        for marker in ("el.setAttribute('role', 'button');", "el.setAttribute('tabindex', '0');",
                       "el.setAttribute('aria-label', it.name);", 'role="group" aria-label="Desktop icons"',
                       'role="region" aria-label="Desktop widgets"'):
            self.assertIn(marker, desktop, marker)
        overlay = read(os.path.join(UI, "overlay.html"))
        for marker in ("d.setAttribute('role', 'group');", "d.setAttribute('tabindex', '0');",
                       "d.setAttribute('aria-label', x.title || tr('common.window', 'Window'));",
                       "d.setAttribute('aria-label', tr('cc.desktop_n', 'Desktop {n}', { n: i + 1 }));",
                       'role="progressbar" aria-valuemin="0" aria-valuemax="100"',
                       'id="nl" role="button" tabindex="0"',
                       'id="t-net" role="button" tabindex="0"', 'id="b-pow" role="button" tabindex="0"',
                       'data-a="lock" role="button" tabindex="0"', 'data-a="shutdown" role="button" tabindex="0"'):
            self.assertIn(marker, overlay, marker)
        taskview = read(os.path.join(UI, "taskview.html"))
        for marker in ('role="group" tabindex="0" aria-label=', "el.onkeydown = e =>"):
            self.assertIn(marker, taskview, marker)
        dock = read(os.path.join(UI, "dock.html"))
        self.assertIn("el.setAttribute('tabindex', '0');", dock)
        topbar = read(os.path.join(UI, "topbar.html"))
        for marker in ('id="logo" title="Start" aria-label="Start"', 'role="button" tabindex="0"',
                       'id="tray" title="Control Centre"'):
            self.assertIn(marker, topbar, marker)
        self.assertGreaterEqual(topbar.count('role="button" tabindex="0"'), 7)

    def test_light_theme_text_contrast(self):
        bad = contrast_findings()
        self.assertEqual(bad, [], "text below WCAG AA contrast: %s" % bad[:12])
        for path in PAGES + glob.glob(os.path.join(UI, "css", "*.css")):
            source = read(path)
            self.assertNotIn("color: var(--fg-4)", source, os.path.basename(path))
        css = read(os.path.join(UI, "css", "lumina.css"))
        self.assertIn("--accent-text: var(--accent);", css)
        self.assertIn(".light .menu .mi.danger { color: #c81e3a; }", css)
        js = read(os.path.join(UI, "js", "lumina.js"))
        self.assertIn("function readableAccent(rgb, bgRgb, target)", js)
        self.assertIn("h.style.setProperty('--accent-text', readableAccent(rgb, bgRgb, 4.5));", js)
        for rel in ("apps/rescue.html", "apps/settings.html", "apps/store.html"):
            self.assertIn("var(--accent-text, var(--accent))", read(os.path.join(UI, rel)), rel)
        self.assertIn("var(--accent-text, var(--accent))", read(os.path.join(UI, "css", "overlay.css")))

    def test_greeter_exposes_atspi_names(self):
        source, labels, cls_src = greeter_ast()
        self.assertIsNotNone(labels, "A11Y_LABELS missing from greeter")
        self.assertIsNotNone(cls_src, "GreeterA11y class missing from greeter")
        for key in ("window", "controls", "clock", "user", "field", "submit", "restart", "shutdown",
                    "layout", "switch_user", "current_user", "cancel", "status"):
            self.assertIn(key, labels, key)
            name, desc = labels[key]
            self.assertTrue(name.strip() and desc.strip(), key)
        for key in ("restart", "suspend", "shutdown"):
            self.assertTrue(labels["modal"][key].strip(), key)
        self.assertLess(source.index('os.environ["NO_AT_BRIDGE"] = "0"'), source.index("import gi"),
                        "AT-SPI bridge must be enabled before GTK is imported")
        self.assertIn("from gi.repository import Atk,", source)
        for marker in ("get_accessible().set_name(", "set_description(",
                       "Atk.Role.PASSWORD_TEXT", "Atk.Role.ALERT", "Gtk.Fixed()",
                       "set_can_focus(False)", "set_focus_on_click(False)", "set_opacity(0.0)",
                       "self._a11y.sync()", "self._a11y = GreeterA11y(self, self.ui)",
                       "acc.set_name(A11Y_LABELS[\"window\"][0])",
                       "def status_line(self)", "def _modal_activate(self, ok)"):
            self.assertIn(marker, source, marker)
        compile(source, GREETER, "exec")

    def test_greeter_a11y_tree_logic(self):
        GreeterA11y, labels, Widget = load_greeter_a11y()

        class UI:
            def __init__(self):
                self.s = 1.0
                self.users = [{"name": "furqan", "display": "Muhammad Furqan"}]
                self.user_index = 0
                self.layouts = [{"name": "us", "short": "us"}]
                self.layout_index = 0
                self.modal = None
                self.auth_state = "ready"
                self.prompt_text = "Password"
                self.password = ""
                self.caps_on = False
                self.status_kind = None
                self.status_text = ""
                self.hit = {}
                self.hover = None
                self.press = (None, 0.0)
                self.invalidated = []

            def _layout(self, W, H):
                return {"cx": W / 2.0, "clock_y": H * 0.215, "name_y": H * 0.5, "status_y": H * 0.6,
                        "field": (W / 2.0 - 200, H * 0.5, 400, 60), "fy": H * 0.5 + 30,
                        "bottom_y": H - 40, "chips_y": H * 0.3}

            def status_line(self):
                if self.auth_state == "auth":
                    return "busy", "Unlocking\u2026"
                if self.auth_state == "success":
                    return "ok", "Welcome"
                if self.status_kind == "error":
                    return "error", self.status_text
                if self.status_kind == "info":
                    return "info", self.status_text
                if self.caps_on:
                    return "warn", "Caps Lock is on"
                return "hint", "Press Enter to unlock"

            def display_name(self):
                return self.users[self.user_index]["display"]

            def clock_text(self):
                return "14:05"

            def date_text(self):
                return "Sunday, 27 December"

            def greeting(self):
                return "Good afternoon"

            def layout_label(self):
                return "US"

            def invalidate(self, *names):
                self.invalidated.extend(names)

        class Win:
            def __init__(self):
                self.actions = []
                self.modal_actions = []
                self.cursor = []

            def get_allocated_width(self):
                return 1920

            def get_allocated_height(self):
                return 1080

            def _activate(self, key):
                self.actions.append(key)

            def _modal_activate(self, ok):
                self.modal_actions.append(ok)

            def _set_cursor(self, hand):
                self.cursor.append(hand)

        ui, win = UI(), Win()
        a11y = GreeterA11y(win, ui)
        a11y.sync(force=True)
        self.assertEqual(a11y.buttons["submit"].acc.name, "Sign in")
        self.assertEqual(a11y.buttons["power_restart"].acc.name, "Restart")
        self.assertEqual(a11y.buttons["power_shutdown"].acc.name, "Shut down")
        self.assertEqual(a11y.field.acc.name, "Password")
        self.assertEqual(a11y.field.acc.role, "password text")
        self.assertIs(a11y.field.props["visibility"], False)
        self.assertIs(a11y.field.props["editable"], False)
        self.assertEqual(a11y.status.acc.role, "alert")
        self.assertEqual(a11y.status.acc.name, "Press Enter to unlock")
        self.assertEqual(a11y.clock.acc.name, "14:05, Sunday, 27 December")
        self.assertEqual(a11y.user.acc.name, "Muhammad Furqan")
        self.assertIs(a11y.buttons["layout"].visible, False)
        self.assertIs(a11y.buttons["submit"].visible, True)
        self.assertIs(a11y.buttons["submit"].can_focus, False)
        self.assertEqual(a11y.buttons["submit"].opacity, 0.0)
        for w in a11y.fixed.children:
            self.assertIs(w.can_focus, False)
            self.assertEqual(w.opacity, 0.0)
            self.assertTrue(w.acc.name.strip(), w.kind)
        a11y.buttons["submit"].emit("clicked")
        a11y.buttons["power_restart"].emit("clicked")
        self.assertEqual(win.actions, ["submit", "power_restart"])
        a11y.buttons["submit"].emit("enter-notify-event", object())
        self.assertEqual(ui.hover, "submit")
        self.assertIs(win.cursor[-1], True)
        a11y.buttons["submit"].emit("leave-notify-event", object())
        self.assertIsNone(ui.hover)
        self.assertIs(win.cursor[-1], False)
        a11y.field.emit("button-press-event", object())
        self.assertIn("field", win.actions)
        ui.modal = "restart"
        a11y.sync(force=True)
        self.assertIs(a11y.buttons["submit"].visible, False)
        self.assertIs(a11y.buttons["modal_cancel"].visible, True)
        self.assertIs(a11y.buttons["modal_ok"].visible, True)
        self.assertEqual(a11y.buttons["modal_ok"].acc.name, "Restart")
        a11y.buttons["modal_ok"].emit("clicked")
        a11y.buttons["modal_cancel"].emit("clicked")
        self.assertEqual(win.modal_actions, [True, False])
        ui.modal = None
        ui.users = [{"name": "furqan", "display": "Muhammad Furqan"},
                    {"name": "ayesha", "display": "Ayesha Khan"}]
        ui.user_index = 1
        ui.layouts = [{"name": "us", "short": "us"}, {"name": "de", "short": "de"}]
        ui.password = "secret"
        ui.status_kind = "error"
        ui.status_text = "Incorrect password. Try again."
        a11y.sync(force=True)
        self.assertEqual(a11y.field.text, "secret")
        self.assertEqual(a11y.status.acc.name, "Incorrect password. Try again.")
        self.assertIs(a11y.buttons["layout"].visible, True)
        self.assertEqual(a11y.buttons["layout"].acc.name, "Keyboard layout: US")
        self.assertEqual(len(a11y._user_buttons), 2)
        self.assertEqual(a11y._user_buttons[0].acc.name, "Muhammad Furqan")
        self.assertEqual(a11y._user_buttons[0].acc.description, "Switch to this account")
        self.assertEqual(a11y._user_buttons[1].acc.name, "Ayesha Khan")
        self.assertEqual(a11y._user_buttons[1].acc.description, "This account is selected")
        self.assertIs(a11y._user_buttons[0].visible, True)
        a11y._user_buttons[0].emit("clicked")
        self.assertIn("user:furqan", win.actions)
        self.assertEqual(labels["window"][0], "LuminaOS Lock Screen")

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
    title_only = title_only_controls()
    print("a11y-audit: %d icon-only controls with only a tooltip" % len(title_only))
    for issue in title_only[:40]:
        print("  %s [%s] %s" % issue)
    contrast = contrast_findings()
    print("a11y-audit: %d text colours below WCAG AA" % len(contrast))
    for issue in contrast[:40]:
        print("  %s %s color=%s theme=%s ratio=%s" % issue)
    unittest.main(verbosity=2)
