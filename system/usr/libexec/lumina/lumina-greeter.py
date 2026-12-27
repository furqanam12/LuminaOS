#!/usr/bin/env python3
"""LuminaOS lock screen — LightDM greeter ("Aurora").

One Cairo-drawn window carries the LuminaOS language from the boot splash
into sign-in: a frosted Aurora backdrop with slow drifting blooms, a large
Inter clock and date, a glass sign-in card with the account's avatar and a
breathing halo, a glass password pill with a rose focus ring, caps-lock
hint, error shake, power controls with a confirm sheet, keyboard navigation
and a staggered entrance.

LightDM is driven through liblightdm-gobject (ctypes) so the greeter needs
no extra packages.  Any failure exits non-zero and the wrapper
(/usr/libexec/lumina/lumina-greeter) falls back to slick-greeter.
"""

import ctypes
import math
import os
import signal
import sys
import time
import traceback

# Keep the AT-SPI bridge enabled so Orca and other assistive technology can
# read the greeter's accessible tree (see GreeterA11y).
os.environ["NO_AT_BRIDGE"] = "0"

import gi
gi.require_version("Atk", "1.0")
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Atk, Gdk, GdkPixbuf, GLib, Gtk, Pango, PangoCairo
import cairo

UI_DIR = "/usr/share/lumina/ui"
LOCK_DIR = "/usr/share/lumina/lock"
BACKDROP = os.path.join(LOCK_DIR, "aurora-lock.jpg")
LOGO = os.path.join(UI_DIR, "img", "apps", "logo.svg")
LOG_PATH = "/tmp/lumina-greeter.log"
VERSION_LINE = "1.1 \u00b7 Aurora"

INK = (247 / 255.0, 247 / 255.0, 251 / 255.0)
ROSE = (1.0, 0.216, 0.373)
ROSE2 = (1.0, 0.42, 0.557)
VIOLET = (0.545, 0.361, 0.965)
TEAL = (0.176, 0.831, 0.749)
MINT = (0.36, 0.86, 0.58)
AMBER = (0.984, 0.749, 0.141)
ERR = (1.0, 0.30, 0.36)
DARK = (0.07, 0.075, 0.12)

ENTRANCE_END = 1.30
BG_REFRESH = 0.9

# Accessible names and descriptions exposed through AT-SPI.  Kept as plain
# data so the a11y audit can verify every control has a non-empty name.
A11Y_LABELS = {
    "window": ("LuminaOS Lock Screen", "Sign in to LuminaOS"),
    "controls": ("Lock screen controls", "Sign-in controls for LuminaOS"),
    "clock": ("Clock", "Current time and date"),
    "user": ("Account", "Signed-in account"),
    "field": ("Password", "Password field. Type your password and press Enter to sign in."),
    "submit": ("Sign in", "Submit password and unlock"),
    "restart": ("Restart", "Restart the computer"),
    "shutdown": ("Shut down", "Shut down the computer"),
    "layout": ("Keyboard layout", "Switch keyboard layout"),
    "switch_user": ("Switch user", "Switch to this account"),
    "current_user": ("Current user", "This account is selected"),
    "cancel": ("Cancel", "Close this dialog"),
    "status": ("Status", "Sign-in status and messages"),
    "modal": {"restart": "Restart", "suspend": "Suspend", "shutdown": "Shut down"},
}


def log(msg):
    line = "%s %s\n" % (time.strftime("%H:%M:%S"), msg)
    try:
        with open(LOG_PATH, "a") as f:
            f.write(line)
    except Exception as e:
        line = "greeter log write failed: %s | %s" % (e, line)
    try:
        sys.stdout.write(line)
        sys.stdout.flush()
    except Exception:
        try:
            sys.stderr.write(line)
        except Exception:
            return


def clamp01(x):
    return 0.0 if x < 0.0 else (1.0 if x > 1.0 else x)


def ease_out(x):
    x = clamp01(x)
    return 1.0 - (1.0 - x) ** 3


def ease_out_back(x, c1=1.15):
    x = clamp01(x)
    c3 = c1 + 1.0
    return 1.0 + c3 * (x - 1.0) ** 3 + c1 * (x - 1.0) ** 2


def seg(t, start, dur):
    return ease_out((t - start) / dur)


def rounded_rect(cr, x, y, w, h, r):
    r = min(r, w / 2.0, h / 2.0)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def radial_sprite(size, stops):
    size = max(2, int(size))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    cr = cairo.Context(surf)
    rg = cairo.RadialGradient(size / 2.0, size / 2.0, 0, size / 2.0, size / 2.0, size / 2.0)
    for off, rgba in stops:
        rg.add_color_stop_rgba(off, *rgba)
    cr.set_source(rg)
    cr.paint()
    return surf


def icon_lock(cr, x, y, z, rgba):
    cr.save()
    cr.set_source_rgba(*rgba)
    bw, bh = z * 0.80, z * 0.56
    bx, by = x - bw / 2.0, y - bh / 2.0 + z * 0.15
    rounded_rect(cr, bx, by, bw, bh, z * 0.14)
    cr.fill()
    cr.set_line_width(z * 0.13)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.arc(x, by, z * 0.25, math.pi, 2 * math.pi)
    cr.stroke()
    cr.set_source_rgba(0.05, 0.05, 0.09, rgba[3])
    cr.arc(x, by + bh * 0.46, z * 0.075, 0, math.tau)
    cr.fill()
    cr.restore()


def icon_arrow(cr, x, y, z, rgba):
    cr.save()
    cr.set_source_rgba(*rgba)
    cr.set_line_width(z * 0.12)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.move_to(x - z * 0.28, y)
    cr.line_to(x + z * 0.26, y)
    cr.stroke()
    cr.move_to(x + z * 0.06, y - z * 0.20)
    cr.line_to(x + z * 0.27, y)
    cr.line_to(x + z * 0.06, y + z * 0.20)
    cr.stroke()
    cr.restore()


def icon_restart(cr, x, y, z, rgba):
    cr.save()
    cr.set_source_rgba(*rgba)
    cr.set_line_width(z * 0.11)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    r = z * 0.30
    a0 = -math.pi * 0.30
    a1 = a0 + math.pi * 1.52
    cr.arc(x, y, r, a0, a1)
    cr.stroke()
    tx, ty = -math.sin(a1), math.cos(a1)
    ex, ey = x + r * math.cos(a1), y + r * math.sin(a1)
    nx, ny = math.cos(a1), math.sin(a1)
    cr.move_to(ex + tx * z * 0.16, ey + ty * z * 0.16)
    cr.line_to(ex + nx * z * 0.13, ey + ny * z * 0.13)
    cr.line_to(ex - nx * z * 0.13, ey - ny * z * 0.13)
    cr.close_path()
    cr.fill()
    cr.restore()


def icon_power(cr, x, y, z, rgba):
    cr.save()
    cr.set_source_rgba(*rgba)
    cr.set_line_width(z * 0.11)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    r = z * 0.30
    cr.arc(x, y, r, -math.pi * 0.28, math.pi * 1.28)
    cr.stroke()
    cr.move_to(x, y - z * 0.44)
    cr.line_to(x, y - z * 0.06)
    cr.stroke()
    cr.restore()


def icon_suspend(cr, x, y, z, rgba):
    cr.save()
    cr.set_source_rgba(*rgba)
    r = z * 0.34
    cr.arc(x - z * 0.04, y, r, 0, math.tau)
    cr.fill()
    cr.set_operator(cairo.OPERATOR_CLEAR)
    cr.arc(x + z * 0.16, y - z * 0.10, r * 0.86, 0, math.tau)
    cr.fill()
    cr.restore()


def icon_caps(cr, x, y, z, rgba):
    cr.save()
    cr.set_source_rgba(*rgba)
    cr.set_line_width(z * 0.10)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.move_to(x, y - z * 0.34)
    cr.line_to(x + z * 0.32, y + z * 0.04)
    cr.line_to(x + z * 0.14, y + z * 0.04)
    cr.line_to(x + z * 0.14, y + z * 0.30)
    cr.line_to(x - z * 0.14, y + z * 0.30)
    cr.line_to(x - z * 0.14, y + z * 0.04)
    cr.line_to(x - z * 0.32, y + z * 0.04)
    cr.close_path()
    cr.stroke()
    cr.restore()


class LockUI:
    """All visual state and Cairo drawing for the lock screen."""

    def __init__(self):
        self.bridge = None
        self.W = 0
        self.H = 0
        self.s = 1.0
        self.t0 = None
        self.now = 0.0
        self.t = 0.0
        self.users = []
        self.user_index = 0
        self.layouts = []
        self.layout_index = 0
        self.sessions = []
        self.session_index = 0
        self.password = ""
        self.auth_state = "ready"          # ready | auth | success
        self.status_kind = None            # None | error | info | ok | warn
        self.status_text = ""
        self.status_t0 = 0.0
        self.caps_on = False
        self.focus = True
        self.prompt_text = "Enter password"
        self.prompt_secret = True
        self.shake_t0 = None
        self.success_t0 = None
        self.dot_t0 = 0.0
        self.dot_len = 0
        self.caret_t0 = time.monotonic()
        self.modal = None
        self.modal_t0 = 0.0
        self.hover = None
        self.press = (None, 0.0)
        self.kb_focus = None
        self.mouse = (-1, -1)
        self.hit = {}
        self._dirty = set()
        self._bg_t = -1e9
        self._caret_on = True
        self._last_min = None
        self._probe = None
        self._backdrop = None
        self._bg = None
        self._blooms = {}
        self._bloom_surf = None
        self._bloom_scale = 4
        self._logo = None
        self._logo_px = 0
        self._glow = None
        self._glow_key = None
        self._card_shadow = None
        self._card_shadow_key = None
        self._avatar_img = None
        self._avatar_img_key = None
        self._tc = {}
        self._clock = None
        self._clock_key = None
        self._fo = cairo.FontOptions()
        self._fo.set_antialias(cairo.ANTIALIAS_GRAY)
        self._fo.set_hint_style(cairo.HINT_STYLE_NONE)
        self._fo.set_hint_metrics(cairo.HINT_METRICS_OFF)

    # ------------------------------------------------------------ state
    def invalidate(self, *names):
        for n in names:
            self._dirty.add(n)

    def set_users(self, users, select=None):
        self.users = list(users or [])
        if select:
            for i, u in enumerate(self.users):
                if u["name"] == select:
                    self.user_index = i
                    break
        if self.user_index >= len(self.users):
            self.user_index = 0
        self._avatar_img_key = None
        self.invalidate("full")

    def select_user_index(self, idx):
        if 0 <= idx < len(self.users):
            self.user_index = idx
            self._avatar_img_key = None
            self.invalidate("full")

    def set_layouts(self, layouts, index):
        self.layouts = list(layouts or [])
        self.layout_index = index if 0 <= index < len(self.layouts) else 0
        self.invalidate("full")

    def set_sessions(self, sessions, index):
        self.sessions = list(sessions or [])
        self.session_index = index if 0 <= index < len(self.sessions) else 0
        self.invalidate("full")

    def current_user(self):
        if not self.users:
            return {"name": "", "display": "LuminaOS", "logged_in": False}
        return self.users[self.user_index]

    def display_name(self):
        return self.current_user().get("display") or self.current_user().get("name") or "LuminaOS"

    def initial(self):
        name = self.display_name().strip()
        return name[:1].upper() if name else "L"

    def greeting(self):
        h = time.localtime().tm_hour
        if h < 5:
            return "Good night"
        if h < 12:
            return "Good morning"
        if h < 17:
            return "Good afternoon"
        if h < 22:
            return "Good evening"
        return "Good night"

    def date_text(self):
        lt = time.localtime()
        return "%s, %d %s" % (time.strftime("%A", lt), lt.tm_mday, time.strftime("%B", lt))

    def clock_text(self):
        lt = time.localtime()
        return "%02d:%02d" % (lt.tm_hour, lt.tm_min)

    def layout_label(self):
        if not self.layouts:
            return ""
        l = self.layouts[self.layout_index]
        return (l.get("short") or l.get("name") or "").upper()

    def set_status(self, kind, text):
        self.status_kind = kind
        self.status_text = text or ""
        self.status_t0 = time.monotonic()
        self.invalidate("status")

    def clear_status(self):
        if self.status_kind in ("error", "info"):
            self.status_kind = None
            self.status_text = ""
            self.invalidate("status")

    def on_prompt(self, text, secret):
        self.prompt_text = (text or "").strip() or "Enter password"
        if self.prompt_text.endswith(":"):
            self.prompt_text = self.prompt_text[:-1]
        self.prompt_secret = secret
        self.invalidate("field")

    def on_auth_start(self):
        self.auth_state = "auth"
        self.status_kind = None
        self.status_text = ""
        self.success_t0 = None
        self.invalidate("status", "field")

    def on_auth_ok(self):
        self.auth_state = "success"
        self.success_t0 = time.monotonic()
        self.status_kind = None
        self.invalidate("full")

    def on_auth_fail(self, text=None):
        self.auth_state = "ready"
        self.set_status("error", text or "Incorrect password. Try again.")
        self.shake_t0 = time.monotonic()
        self.password = ""
        self.dot_len = 0
        self.invalidate("field", "status")

    def on_message(self, text, is_error):
        if is_error:
            self.set_status("error", text)
            self.shake_t0 = time.monotonic()
            self.invalidate("field")
        else:
            self.set_status("info", text)

    def on_reset(self):
        self.auth_state = "ready"
        self.status_kind = None
        self.status_text = ""
        self.password = ""
        self.dot_len = 0
        self.invalidate("full")

    def on_power_failed(self, action, msg):
        self.modal = None
        self.set_status("error", "Could not %s: %s" % (action, msg or "not permitted"))
        self.invalidate("full")

    def open_modal(self, which):
        self.modal = which
        self.modal_t0 = time.monotonic()
        self.hover = None
        self.kb_focus = None
        self.invalidate("full")

    def close_modal(self):
        self.modal = None
        self.hover = None
        self.invalidate("full")

    def animating(self, now):
        if self.t0 is None:
            return True
        if (now - self.t0) < ENTRANCE_END:
            return True
        if self.auth_state == "success":
            return True
        if self.modal and (now - self.modal_t0) < 0.32:
            return True
        if self.shake_t0 is not None and (now - self.shake_t0) < 0.6:
            return True
        return False

    def dirty_rects(self, now):
        """Regions to repaint this tick; None means the whole window."""
        if self.W < 16 or self.t0 is None:
            return None
        if self.animating(now):
            self._dirty.clear()
            return None
        if self.modal:
            if self._dirty:
                self._dirty.clear()
                return None
            return []
        if "full" in self._dirty:
            self._dirty.clear()
            return None
        if self.clock_text() != self._last_min:
            self._dirty.clear()
            return None
        L = self._layout(self.W, self.H)
        rects = []
        dirty = self._dirty
        if "field" in dirty or self.focus:
            rects.append(L["field_rect"])
        if "status" in dirty or self.auth_state == "auth":
            rects.append(L["status_rect"])
        if "avatar" in dirty:
            rects.append(L["halo_rect"])
        if "clock" in dirty:
            rects.append(L["colon_rect"])
        if "bottom" in dirty:
            rects.append(L["bottom_rect"])
        if "chips" in dirty:
            rects.append(L["chips_rect"])
        caret_on = ((now - self.caret_t0) % 1.1) < 0.55
        if caret_on != self._caret_on or "caret" in dirty:
            self._caret_on = caret_on
            rects.append(L["caret_rect"])
        dirty.clear()
        rects.append(L["colon_rect"])
        rects.append(L["halo_rect"])
        if now - self._bg_t > BG_REFRESH:
            return None
        return rects

    # ------------------------------------------------------------ layout
    def _layout(self, W, H):
        s = self.s
        cx = W * 0.5
        cw = min(0.32 * W, 520.0 * s)
        ch = 0.325 * H
        ctop = 0.505 * H
        card = (cx - cw / 2.0, ctop, cw, ch)
        R = 0.050 * H
        fw = min(0.27 * W, 420.0 * s)
        fh = 0.060 * H
        fy = ctop + 0.215 * H
        field = (cx - fw / 2.0, fy - fh / 2.0, fw, fh)
        status_y = ctop + 0.278 * H
        return {
            "cx": cx,
            "date_y": H * 0.105,
            "clock_y": H * 0.215,
            "clock_px": 0.155 * H,
            "card": card,
            "avatar": (cx, ctop, R),
            "name_y": ctop + 0.105 * H,
            "sub_y": ctop + 0.137 * H,
            "field": field,
            "fy": fy,
            "status_y": status_y,
            "bottom_y": H - 0.045 * H,
            "chips_y": ctop - 0.135 * H,
            "field_rect": (field[0] - 48 * s, field[1] - 48 * s, fw + 96 * s, fh + 96 * s),
            "status_rect": (cx - 0.25 * W, status_y - 26 * s, 0.5 * W, 52 * s),
            "halo_rect": (cx - R * 2.7, ctop - R * 2.7, R * 5.4, R * 5.4),
            "colon_rect": (cx - 0.05 * W, H * 0.215 - 0.085 * H, 0.10 * W, 0.17 * H),
            "caret_rect": (field[0] + 50 * s, fy - 18 * s, fw - 60 * s, 36 * s),
            "bottom_rect": (0, H - 0.095 * H, W, 0.095 * H),
            "chips_rect": (cx - 0.2 * W, ctop - 0.135 * H - 0.035 * H, 0.4 * W, 0.07 * H),
        }

    # ------------------------------------------------------------ assets
    def _resize(self, W, H):
        self.W, self.H = W, H
        self.s = H / 1080.0
        self._probe = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 8, 8))
        self._probe.set_font_options(self._fo)
        self._tc = {}
        self._clock = None
        self._clock_key = None
        self._glow = None
        self._glow_key = None
        self._card_shadow = None
        self._card_shadow_key = None
        self._avatar_img = None
        self._avatar_img_key = None
        self._build_backdrop(W, H)
        self._build_blooms(W, H)
        self._build_bg(0.0)
        self._build_logo(H)
        self._dirty.add("full")

    def _build_backdrop(self, W, H):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        cr = cairo.Context(surf)
        cr.set_source_rgb(0.024, 0.026, 0.045)
        cr.paint()
        try:
            pix = GdkPixbuf.Pixbuf.new_from_file(BACKDROP)
            iw, ih = pix.get_width(), pix.get_height()
            sc = max(W / float(iw), H / float(ih))
            dw, dh = iw * sc, ih * sc
            ox, oy = (W - dw) / 2.0, (H - dh) / 2.0
            cr.save()
            cr.translate(ox, oy)
            cr.scale(sc, sc)
            Gdk.cairo_set_source_pixbuf(cr, pix, 0, 0)
            pat = cr.get_source()
            pat.set_filter(cairo.FILTER_GOOD)
            cr.set_source(pat)
            cr.paint()
            cr.restore()
        except Exception:
            log("backdrop draw failed: " + traceback.format_exc().replace("\n", " | "))
        g = cairo.LinearGradient(0, 0, 0, H)
        g.add_color_stop_rgba(0.0, 0.02, 0.025, 0.05, 0.50)
        g.add_color_stop_rgba(0.28, 0.02, 0.025, 0.05, 0.12)
        g.add_color_stop_rgba(0.60, 0.02, 0.025, 0.05, 0.06)
        g.add_color_stop_rgba(1.0, 0.02, 0.025, 0.05, 0.58)
        cr.set_source(g)
        cr.paint()
        vx, vy = W * 0.5, H * 0.46
        vr = math.hypot(W * 0.5, H * 0.56) * 1.04
        vg = cairo.RadialGradient(vx, vy, 0, vx, vy, vr)
        vg.add_color_stop_rgba(0.0, 0, 0, 0, 0.0)
        vg.add_color_stop_rgba(0.45, 0, 0, 0, 0.0)
        vg.add_color_stop_rgba(0.75, 0, 0, 0, 0.16)
        vg.add_color_stop_rgba(0.92, 0, 0, 0, 0.40)
        vg.add_color_stop_rgba(1.0, 0, 0, 0, 0.60)
        cr.set_source(vg)
        cr.paint()
        tile_n = 128
        tile = cairo.ImageSurface(cairo.FORMAT_ARGB32, tile_n, tile_n)
        data = bytearray(tile.get_stride() * tile_n)
        rnd = (0x5EED1234 * 1103515245 + 12345) & 0x7FFFFFFF
        for yy in range(tile_n):
            row = yy * tile.get_stride()
            for xx in range(tile_n):
                rnd = (rnd * 1103515245 + 12345) & 0x7FFFFFFF
                a = (rnd >> 8) % 9
                if a:
                    i = row + xx * 4
                    if (rnd >> 4) & 1:
                        data[i] = a
                        data[i + 1] = a
                        data[i + 2] = a
                        data[i + 3] = a
                    else:
                        data[i + 3] = a
        tile.flush()
        tile = cairo.ImageSurface.create_for_data(data, cairo.FORMAT_ARGB32, tile_n, tile_n, tile.get_stride())
        pat = cairo.SurfacePattern(tile)
        pat.set_extend(cairo.EXTEND_REPEAT)
        cr.set_source(pat)
        cr.paint()
        self._backdrop = surf

    def _build_blooms(self, W, H):
        k = self._bloom_scale
        self._blooms = {
            "rose": radial_sprite(H * 1.15 / k, [
                (0.0, (1.0, 0.26, 0.44, 1.0)),
                (0.24, (0.98, 0.22, 0.40, 0.60)),
                (0.50, (0.92, 0.18, 0.38, 0.26)),
                (0.76, (0.80, 0.13, 0.36, 0.08)),
                (1.0, (0.70, 0.10, 0.32, 0.0)),
            ]),
            "violet": radial_sprite(H * 0.95 / k, [
                (0.0, (0.52, 0.38, 1.0, 1.0)),
                (0.30, (0.44, 0.32, 0.95, 0.40)),
                (0.62, (0.36, 0.26, 0.86, 0.11)),
                (1.0, (0.30, 0.20, 0.80, 0.0)),
            ]),
            "teal": radial_sprite(H * 0.85 / k, [
                (0.0, (0.16, 0.74, 0.66, 1.0)),
                (0.30, (0.14, 0.66, 0.62, 0.34)),
                (0.64, (0.12, 0.55, 0.58, 0.09)),
                (1.0, (0.10, 0.50, 0.55, 0.0)),
            ]),
            "halo": radial_sprite(H * 0.36, [
                (0.0, (1.0, 0.36, 0.54, 0.90)),
                (0.26, (1.0, 0.28, 0.46, 0.46)),
                (0.56, (1.0, 0.22, 0.42, 0.14)),
                (1.0, (1.0, 0.18, 0.40, 0.0)),
            ]),
        }
        self._bloom_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(W / k) + 2, int(H / k) + 2)

    def _build_bg(self, t):
        W, H = self.W, self.H
        if self._bg is None or self._bg.get_width() != W or self._bg.get_height() != H:
            self._bg = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        cr = cairo.Context(self._bg)
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_surface(self._backdrop, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        k = self._bloom_scale
        bc = cairo.Context(self._bloom_surf)
        bc.set_operator(cairo.OPERATOR_SOURCE)
        bc.set_source_rgba(0, 0, 0, 0)
        bc.paint()
        bc.set_operator(cairo.OPERATOR_OVER)
        breath = 0.5 + 0.5 * math.sin(t * 0.5)
        self._sprite(bc, self._blooms["rose"], W * 0.5 / k, H * 0.56 / k,
                     H * 1.15 / k, H * 1.15 / k, 0.11 + 0.03 * breath)
        self._sprite(bc, self._blooms["violet"],
                     W * (0.84 + 0.012 * math.sin(t * 0.11)) / k,
                     H * (0.10 + 0.015 * math.cos(t * 0.09)) / k,
                     H * 0.95 / k, H * 0.95 / k, 0.13)
        self._sprite(bc, self._blooms["teal"],
                     W * (0.13 + 0.014 * math.cos(t * 0.08)) / k,
                     H * (0.88 + 0.012 * math.sin(t * 0.10)) / k,
                     H * 0.85 / k, H * 0.85 / k, 0.11)
        cr.save()
        cr.scale(k, k)
        pat = cairo.SurfacePattern(self._bloom_surf)
        pat.set_filter(cairo.FILTER_BILINEAR)
        cr.set_source(pat)
        cr.paint()
        cr.restore()
        self._bg_t = time.monotonic()

    def _build_logo(self, H):
        px = max(12, int(round(0.024 * H)))
        if self._logo is not None and self._logo_px == px:
            return
        self._logo_px = px
        self._logo = None
        try:
            need = int(max(48, px * 3))
            pix = GdkPixbuf.Pixbuf.new_from_file_at_size(LOGO, need, need)
            if max(pix.get_width(), pix.get_height()) > need * 1.6:
                pix = pix.scale_simple(need, need, GdkPixbuf.InterpType.BILINEAR)
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, px, px)
            sc = cairo.Context(surf)
            sc.save()
            sc.scale(px / float(pix.get_width()), px / float(pix.get_height()))
            Gdk.cairo_set_source_pixbuf(sc, pix, 0, 0)
            sc.paint()
            sc.restore()
            self._logo = surf
        except Exception:
            self._logo = None
            log("logo load failed: " + traceback.format_exc().replace("\n", " | "))

    def _build_glow(self, fw, fh, col):
        key = (int(fw), int(fh), col)
        if self._glow is not None and self._glow_key == key:
            return
        self._glow_key = key
        s = self.s
        pad = int(34 * s)
        w = int(fw) + pad * 2
        h = int(fh) + pad * 2
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        cr = cairo.Context(surf)
        layers = 22
        for i in range(layers):
            q = i / float(layers - 1)
            grow = pad * (1.0 - q)
            a = 0.016 * (0.35 + 0.65 * q)
            rounded_rect(cr, pad - grow, pad - grow, fw + grow * 2, fh + grow * 2, fh / 2.0 + grow)
            cr.set_source_rgba(col[0], col[1], col[2], a)
            cr.fill()
        self._glow = surf

    def _build_card_shadow(self, cw, ch):
        key = (int(cw), int(ch))
        if self._card_shadow is not None and self._card_shadow_key == key:
            return
        self._card_shadow_key = key
        s = self.s
        pad = int(46 * s)
        w = int(cw) + pad * 2
        h = int(ch) + pad * 2
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        cr = cairo.Context(surf)
        layers = 16
        r = 28.0 * s
        for i in range(layers):
            q = i / float(layers - 1)
            grow = pad * (1.0 - q)
            a = 0.028 * (0.30 + 0.70 * q)
            rounded_rect(cr, pad - grow, pad - grow, cw + grow * 2, ch + grow * 2, r + grow)
            cr.set_source_rgba(0, 0, 0, a)
            cr.fill()
        self._card_shadow = surf

    def _build_avatar_img(self, path, R):
        key = (path, int(R))
        if self._avatar_img_key == key:
            return
        self._avatar_img_key = key
        self._avatar_img = None
        if not path or not os.path.exists(path):
            return
        try:
            px = int(max(32, R * 4))
            pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, px, px, False)
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, px, px)
            sc = cairo.Context(surf)
            sc.save()
            sc.scale(px / float(pix.get_width()), px / float(pix.get_height()))
            Gdk.cairo_set_source_pixbuf(sc, pix, 0, 0)
            sc.paint()
            sc.restore()
            self._avatar_img = surf
        except Exception:
            self._avatar_img = None
            log("avatar load failed: " + traceback.format_exc().replace("\n", " | "))

    # ------------------------------------------------------------ text
    def _make_text(self, text, px, weight, rgba, tracking=0.0, shadow=False):
        fd = Pango.FontDescription()
        fd.set_family("Inter")
        fd.set_weight(weight)
        fd.set_absolute_size(px * Pango.SCALE)
        lay = PangoCairo.create_layout(self._probe)
        lay.set_font_description(fd)
        lay.set_text(text, -1)
        if tracking:
            attrs = Pango.AttrList()
            attrs.insert(Pango.attr_letter_spacing_new(int(tracking * px * Pango.SCALE)))
            lay.set_attributes(attrs)
        ink, logical = lay.get_pixel_extents()
        w = max(1, logical.width)
        h = max(1, logical.height)
        pad = int(px * 0.35) + 4
        sh = int(round(3.0 * self.s)) if shadow else 0
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w + pad * 2, h + pad * 2 + sh)
        cr = cairo.Context(surf)
        if shadow:
            cr.set_source_rgba(0, 0, 0, 0.42)
            cr.move_to(pad, pad + sh)
            PangoCairo.show_layout(cr, lay)
        cr.set_source_rgba(*rgba)
        cr.move_to(pad, pad)
        PangoCairo.show_layout(cr, lay)
        return {"surf": surf, "w": w, "h": h, "pad": pad}

    def _text(self, key, text, px, weight, rgba, tracking=0.0, shadow=False):
        sig = (text, round(px, 2), weight, rgba, tracking, shadow)
        c = self._tc.get(key)
        if c is not None and c["sig"] == sig:
            return c
        c = self._make_text(text, px, weight, rgba, tracking, shadow)
        c["sig"] = sig
        self._tc[key] = c
        return c

    def _blit(self, cr, c, x, y, alpha=1.0):
        if alpha <= 0.002:
            return
        cr.set_source_surface(c["surf"], x - c["pad"], y - c["pad"])
        cr.paint_with_alpha(alpha)

    def _draw_text(self, cr, c, cx, cy, alpha=1.0, dy=0.0):
        x = cx - c["w"] / 2.0
        y = cy - c["h"] / 2.0 + dy
        self._blit(cr, c, x, y, alpha)

    def _draw_text_left(self, cr, c, x, cy, alpha=1.0):
        y = cy - c["h"] / 2.0
        self._blit(cr, c, x, y, alpha)

    def _sprite(self, cr, surf, cx, cy, w, h, alpha):
        if alpha <= 0.002:
            return
        cr.save()
        cr.translate(cx - w / 2.0, cy - h / 2.0)
        cr.scale(w / float(surf.get_width()), h / float(surf.get_height()))
        cr.set_source_surface(surf, 0, 0)
        cr.paint_with_alpha(alpha)
        cr.restore()

    # ------------------------------------------------------------ render
    def render(self, cr, W, H, now):
        if W < 16 or H < 16:
            return
        if (W, H) != (self.W, self.H):
            self._resize(W, H)
        if self.t0 is None:
            self.t0 = now
        self.now = now
        t = now - self.t0
        self.t = t
        self.hit = {}
        s = self.s
        L = self._layout(W, H)
        cx = L["cx"]
        breath = 0.5 + 0.5 * math.sin(t * 0.8)
        self._last_min = self.clock_text()

        a_bg = seg(t, 0.0, 0.50)
        a_date = seg(t, 0.16, 0.55)
        a_clock = seg(t, 0.22, 0.65)
        a_card = seg(t, 0.34, 0.60)
        a_avatar = seg(t, 0.40, 0.60)
        a_name = seg(t, 0.48, 0.50)
        a_sub = seg(t, 0.53, 0.50)
        a_field = seg(t, 0.58, 0.55)
        a_hint = seg(t, 0.70, 0.45)
        a_bar = seg(t, 0.64, 0.50)
        a_chip = seg(t, 0.70, 0.50)

        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgb(0.02, 0.02, 0.035)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        if self._bg is not None:
            cr.set_source_surface(self._bg, 0, 0)
            cr.paint_with_alpha(a_bg)

        # ---- clock block
        if a_date > 0.002:
            c = self._text("date", self.date_text(), 0.0195 * H, Pango.Weight.MEDIUM,
                           INK + (0.82,), tracking=0.02, shadow=True)
            self._draw_text(cr, c, cx, L["date_y"] + (1.0 - a_date) * 12.0 * s, a_date)
        if a_clock > 0.002:
            self._draw_clock(cr, cx, L["clock_y"] + (1.0 - a_clock) * 16.0 * s, H, t, a_clock)

        # ---- sign-in card
        if a_card > 0.002:
            self._draw_card(cr, L, a_card, t)

        # ---- avatar
        ax, ay, R = L["avatar"]
        if a_avatar > 0.002:
            self._build_avatar_img(self.current_user().get("image", ""), R)
            self._draw_avatar(cr, L, a_avatar, breath)

        if a_name > 0.002:
            c = self._text("name", self.display_name(), 0.030 * H, Pango.Weight.SEMIBOLD,
                           INK + (0.97,), tracking=-0.005, shadow=True)
            self._draw_text(cr, c, cx, L["name_y"] + (1.0 - a_name) * 10.0 * s, a_name)
        if a_sub > 0.002:
            c = self._text("sub", self.greeting(), 0.0165 * H, Pango.Weight.NORMAL,
                           INK + (0.50,), tracking=0.01)
            self._draw_text(cr, c, cx, L["sub_y"] + (1.0 - a_sub) * 8.0 * s, a_sub)

        # ---- user switcher (only when there is a choice)
        if len(self.users) > 1 and a_avatar > 0.002:
            self._draw_user_chips(cr, cx, L["chips_y"], H, a_avatar)

        # ---- password field
        fx, ftop, fw, fh = L["field"]
        fy = L["fy"]
        dx = 0.0
        if self.shake_t0 is not None:
            dt = now - self.shake_t0
            if dt < 0.55:
                dx = -math.sin(dt * 42.0) * 11.0 * s * math.exp(-dt * 6.5)
            else:
                self.shake_t0 = None
        if a_field > 0.002:
            cr.save()
            cr.translate(dx, (1.0 - a_field) * 12.0 * s)
            self._draw_field(cr, fx, ftop, fw, fh, fy, H, now, a_field, breath)
            cr.restore()

        # ---- status line
        if a_hint > 0.002:
            self._draw_status(cr, cx, L["status_y"], H, now, a_hint)

        # ---- bottom bar
        if a_bar > 0.002:
            self._draw_bottom(cr, W, H, L, now, a_bar)
        if a_chip > 0.002:
            self._draw_top_chips(cr, W, H, L, now, a_chip)

        # ---- modal
        if self.modal:
            self._draw_modal(cr, W, H, now)

        # ---- unlock fade
        if self.auth_state == "success" and self.success_t0 is not None:
            p = clamp01((now - self.success_t0) / 0.34)
            cr.set_source_rgba(0.01, 0.01, 0.02, ease_out(p) * 0.94)
            cr.paint()

    def _draw_clock(self, cr, cx, cy, H, t, alpha):
        minute = self.clock_text()
        px = 0.155 * H
        key = (minute, round(px, 2))
        if self._clock is None or self._clock_key != key:
            hh, mm = minute.split(":")
            self._clock = {
                "hh": self._make_text(hh, px, Pango.Weight.LIGHT, INK + (0.97,), tracking=-0.015, shadow=True),
                "mm": self._make_text(mm, px, Pango.Weight.LIGHT, INK + (0.97,), tracking=-0.015, shadow=True),
                "colon": self._make_text(":", px, Pango.Weight.LIGHT, INK + (0.97,), shadow=True),
            }
            self._clock_key = key
        cl = self._clock
        w_hh = cl["hh"]["w"]
        w_col = cl["colon"]["w"]
        w_mm = cl["mm"]["w"]
        total = w_hh + w_col + w_mm
        x0 = cx - total / 2.0
        y = cy - cl["hh"]["h"] / 2.0
        pulse = 0.60 + 0.40 * (0.5 + 0.5 * math.cos((t % 2.0) / 2.0 * math.tau))
        self._blit(cr, cl["hh"], x0, y, alpha)
        self._blit(cr, cl["colon"], x0 + w_hh, y, alpha * pulse)
        self._blit(cr, cl["mm"], x0 + w_hh + w_col, y, alpha)

    def _draw_card(self, cr, L, alpha, t):
        s = self.s
        x, y, cw, ch = L["card"]
        self._build_card_shadow(cw, ch)
        if self._card_shadow is not None:
            pad = int(46 * s)
            cr.set_source_surface(self._card_shadow, x - pad, y - pad + 10.0 * s)
            cr.paint_with_alpha(alpha)
        r = 28.0 * s
        rounded_rect(cr, x, y, cw, ch, r)
        g = cairo.LinearGradient(0, y, 0, y + ch)
        g.add_color_stop_rgba(0.0, 1, 1, 1, 0.095 * alpha)
        g.add_color_stop_rgba(0.45, 1, 1, 1, 0.055 * alpha)
        g.add_color_stop_rgba(1.0, 1, 1, 1, 0.040 * alpha)
        cr.set_source(g)
        cr.fill_preserve()
        bg = cairo.LinearGradient(0, y, 0, y + ch)
        bg.add_color_stop_rgba(0.0, 1, 1, 1, 0.30 * alpha)
        bg.add_color_stop_rgba(0.35, 1, 1, 1, 0.12 * alpha)
        bg.add_color_stop_rgba(1.0, 1, 1, 1, 0.08 * alpha)
        cr.set_source(bg)
        cr.set_line_width(1.2 * s)
        cr.stroke()
        cr.save()
        rounded_rect(cr, x, y, cw, ch, r)
        cr.clip()
        hg = cairo.LinearGradient(0, y, 0, y + ch * 0.35)
        hg.add_color_stop_rgba(0.0, 1, 1, 1, 0.07 * alpha)
        hg.add_color_stop_rgba(1.0, 1, 1, 1, 0.0)
        cr.set_source(hg)
        cr.rectangle(x, y, cw, ch * 0.35)
        cr.fill()
        cr.restore()

    def _draw_avatar(self, cr, L, alpha, breath):
        s = self.s
        H = self.H
        ax, ay, R = L["avatar"]
        sc = 0.86 + 0.14 * ease_out_back(alpha)
        self._sprite(cr, self._blooms["halo"], ax, ay, R * 5.2 * sc, R * 5.2 * sc,
                     (0.38 + 0.12 * breath) * alpha)
        cr.save()
        cr.translate(ax, ay)
        cr.scale(sc, sc)
        cr.set_source_rgba(ROSE[0], ROSE[1], ROSE[2], 0.16 * alpha)
        cr.set_line_width(7.0 * s)
        cr.arc(0, 0, R - 3.0 * s, 0, math.tau)
        cr.stroke()
        lg = cairo.LinearGradient(-R, -R, R, R)
        lg.add_color_stop_rgba(0.0, ROSE[0], ROSE[1], ROSE[2], 0.98 * alpha)
        lg.add_color_stop_rgba(0.5, VIOLET[0], VIOLET[1], VIOLET[2], 0.92 * alpha)
        lg.add_color_stop_rgba(1.0, TEAL[0], TEAL[1], TEAL[2], 0.88 * alpha)
        cr.set_source(lg)
        cr.set_line_width(3.0 * s)
        cr.arc(0, 0, R - 1.5 * s, 0, math.tau)
        cr.stroke()
        cr.set_source_rgba(DARK[0], DARK[1], DARK[2], 0.86 * alpha)
        cr.arc(0, 0, R - 4.5 * s, 0, math.tau)
        cr.fill()
        hg = cairo.LinearGradient(0, -R, 0, R)
        hg.add_color_stop_rgba(0.0, 1, 1, 1, 0.12 * alpha)
        hg.add_color_stop_rgba(0.55, 1, 1, 1, 0.0)
        cr.set_source(hg)
        cr.arc(0, 0, R - 4.5 * s, 0, math.tau)
        cr.fill()
        if self._avatar_img is not None:
            iw = self._avatar_img.get_width()
            d = 2.0 * (R - 5.5 * s)
            cr.save()
            cr.arc(0, 0, R - 5.5 * s, 0, math.tau)
            cr.clip()
            cr.translate(-d / 2.0, -d / 2.0)
            cr.scale(d / float(iw), d / float(iw))
            cr.set_source_surface(self._avatar_img, 0, 0)
            cr.paint_with_alpha(alpha)
            cr.restore()
        else:
            ini = self._text("initial", self.initial(), 0.048 * H, Pango.Weight.SEMIBOLD,
                             INK + (0.97,), shadow=False)
            self._draw_text(cr, ini, 0, -0.5 * s, alpha)
        cr.restore()

    def _draw_user_chips(self, cr, cx, cy, H, alpha):
        n = len(self.users)
        r = 0.019 * H
        gap = r * 2.9
        total = (n - 1) * gap
        for i, u in enumerate(self.users):
            x = cx - total / 2.0 + i * gap
            key = "user:" + u["name"]
            hov = self.hover == key or self.kb_focus == key
            sc = 1.08 if hov else 1.0
            cr.save()
            cr.translate(x, cy)
            cr.scale(sc, sc)
            cr.set_source_rgba(DARK[0], DARK[1], DARK[2], 0.70 * alpha)
            cr.arc(0, 0, r, 0, math.tau)
            cr.fill()
            if i == self.user_index:
                cr.set_source_rgba(ROSE[0], ROSE[1], ROSE[2], 0.95 * alpha)
                cr.set_line_width(2.0 * self.s)
                cr.arc(0, 0, r + 2.5 * self.s, 0, math.tau)
                cr.stroke()
            else:
                cr.set_source_rgba(1, 1, 1, 0.16 * alpha)
                cr.set_line_width(1.2 * self.s)
                cr.arc(0, 0, r, 0, math.tau)
                cr.stroke()
            ini = self._text("chip:" + u["name"], (u.get("display") or u["name"])[:1].upper(),
                             0.020 * H, Pango.Weight.SEMIBOLD, INK + (0.92,), shadow=False)
            self._draw_text(cr, ini, 0, 0, alpha)
            cr.restore()
            self.hit[key] = (x - r * 1.3, cy - r * 1.3, r * 2.6, r * 2.6)

    def _draw_field(self, cr, fx, ftop, fw, fh, fy, H, now, alpha, breath):
        s = self.s
        focused = self.focus and self.auth_state != "success"
        err = self.status_kind == "error" and self.auth_state == "ready"
        col = ERR if err else ROSE
        self._build_glow(fw, fh, col)
        if focused and self._glow is not None:
            pad = int(34 * s)
            cr.set_source_surface(self._glow, fx - pad, ftop - pad)
            cr.paint_with_alpha(alpha * (0.72 + 0.18 * breath))
        rounded_rect(cr, fx, ftop, fw, fh, fh / 2.0)
        cr.set_source_rgba(1, 1, 1, 0.075 * alpha)
        cr.fill_preserve()
        if focused:
            cr.set_source_rgba(col[0], col[1], col[2], 0.95 * alpha)
            cr.set_line_width(2.0 * s)
        else:
            cr.set_source_rgba(1, 1, 1, 0.16 * alpha)
            cr.set_line_width(1.5 * s)
        cr.stroke()
        rounded_rect(cr, fx + 2.0 * s, ftop + 1.5 * s, fw - 4.0 * s, fh * 0.42, fh * 0.21)
        cr.set_source_rgba(1, 1, 1, 0.05 * alpha)
        cr.fill()

        icon_lock(cr, fx + 27.0 * s, fy, 18.0 * s, INK + (0.58 * alpha,))
        tx = fx + 58.0 * s
        blink_on = ((now - self.caret_t0) % 1.1) < 0.55
        if self.password:
            n = len(self.password)
            r = 4.2 * s
            sp = 15.0 * s
            max_vis = max(1, int((fw - 118.0 * s) / sp))
            start = max(0, n - max_vis)
            pop = 0.0
            if self.dot_t0:
                dt = now - self.dot_t0
                if dt < 0.16:
                    pop = 1.0 - dt / 0.16
            for i in range(start, n):
                x = tx + 4.0 * s + (i - start) * sp
                rr = r * (1.0 + 0.30 * pop) if i == n - 1 else r
                cr.set_source_rgba(INK[0], INK[1], INK[2], 0.95 * alpha)
                cr.arc(x, fy, rr, 0, math.tau)
                cr.fill()
            if focused and blink_on:
                cxr = tx + 4.0 * s + (n - start) * sp + 2.0 * s
                rounded_rect(cr, cxr, fy - 12.0 * s, 1.8 * s, 24.0 * s, 0.9 * s)
                cr.set_source_rgba(INK[0], INK[1], INK[2], 0.85 * alpha)
                cr.fill()
        else:
            if focused and blink_on:
                rounded_rect(cr, tx + 1.0 * s, fy - 12.0 * s, 1.8 * s, 24.0 * s, 0.9 * s)
                cr.set_source_rgba(INK[0], INK[1], INK[2], 0.85 * alpha)
                cr.fill()
            ph = self._text("placeholder", self.prompt_text, 0.0195 * H, Pango.Weight.NORMAL,
                            INK + (0.40,), shadow=False)
            self._draw_text_left(cr, ph, tx + 14.0 * s, fy, alpha)

        br = 0.019 * H
        bx = fx + fw - 13.0 * s - br
        by = fy
        hov = self.hover == "submit" or self.kb_focus == "submit"
        pressed = self.press[0] == "submit" and (now - self.press[1]) < 0.12
        sc = 0.94 if pressed else (1.06 if hov else 1.0)
        cr.save()
        cr.translate(bx, by)
        cr.scale(sc, sc)
        if self.password:
            lg = cairo.LinearGradient(-br, -br, br, br)
            lg.add_color_stop_rgba(0.0, ROSE[0], ROSE[1], ROSE[2], 0.98 * alpha)
            lg.add_color_stop_rgba(1.0, ROSE2[0], ROSE2[1], ROSE2[2], 0.98 * alpha)
            cr.set_source(lg)
            cr.arc(0, 0, br, 0, math.tau)
            cr.fill()
            icon_arrow(cr, 0, 0, br * 1.05, (1, 1, 1, 0.96 * alpha))
        else:
            cr.set_source_rgba(1, 1, 1, 0.07 * alpha)
            cr.arc(0, 0, br, 0, math.tau)
            cr.fill()
            cr.set_source_rgba(1, 1, 1, 0.12 * alpha)
            cr.set_line_width(1.2 * s)
            cr.arc(0, 0, br, 0, math.tau)
            cr.stroke()
            icon_arrow(cr, 0, 0, br * 1.05, INK + (0.35 * alpha,))
        if self.kb_focus == "submit":
            cr.set_source_rgba(1, 1, 1, 0.85 * alpha)
            cr.set_line_width(1.6 * s)
            cr.arc(0, 0, br + 4.0 * s, 0, math.tau)
            cr.stroke()
        cr.restore()
        self.hit["field"] = (fx, ftop, fw, fh)
        self.hit["submit"] = (bx - br * 1.3, by - br * 1.3, br * 2.6, br * 2.6)

    def status_line(self):
        """Current status line as (kind, text); shared by drawing and AT-SPI."""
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

    def _draw_status(self, cr, cx, cy, H, now, alpha):
        s = self.s
        kind, text = self.status_line()
        if not text:
            return
        px = 0.0155 * H
        if kind == "error":
            rgba = ROSE2 + (0.96,)
            weight = Pango.Weight.MEDIUM
        elif kind == "ok":
            rgba = MINT + (0.95,)
            weight = Pango.Weight.MEDIUM
        elif kind == "warn":
            rgba = AMBER + (0.92,)
            weight = Pango.Weight.MEDIUM
        elif kind == "busy":
            rgba = INK + (0.66,)
            weight = Pango.Weight.MEDIUM
        elif kind == "info":
            rgba = INK + (0.62,)
            weight = Pango.Weight.NORMAL
        else:
            rgba = INK + (0.34,)
            weight = Pango.Weight.NORMAL
        a = alpha
        if kind == "error" and self.status_t0:
            a *= clamp01((now - self.status_t0) / 0.16)
        c = self._text("status", text, px, weight, rgba, tracking=0.01, shadow=False)
        x = cx - c["w"] / 2.0
        if kind == "busy":
            x += 9.0 * s
            sx = x - 15.0 * s
            cr.save()
            cr.set_source_rgba(INK[0], INK[1], INK[2], 0.7 * a)
            cr.set_line_width(2.0 * s)
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            a0 = (now * 5.2) % math.tau
            cr.arc(sx, cy, 6.0 * s, a0, a0 + math.pi * 1.25)
            cr.stroke()
            cr.restore()
        if kind == "warn":
            icon_caps(cr, x - 13.0 * s, cy, 13.0 * s, AMBER + (0.9 * a,))
            x += 4.0 * s
        self._blit(cr, c, x, cy - c["h"] / 2.0, a)

    def _draw_bottom(self, cr, W, H, L, now, alpha):
        s = self.s
        y = L["bottom_y"]
        x = 0.030 * W
        if self._logo is not None:
            px = self._logo_px
            cr.set_source_surface(self._logo, x, y - px / 2.0)
            cr.paint_with_alpha(alpha)
        x += self._logo_px + 10.0 * s
        wm = self._text("wordmark", "LuminaOS", 0.0155 * H, Pango.Weight.SEMIBOLD,
                        INK + (0.86,), tracking=0.01, shadow=False)
        self._draw_text_left(cr, wm, x, y, alpha)
        x += wm["w"] + 12.0 * s
        ver = self._text("version", VERSION_LINE, 0.014 * H, Pango.Weight.NORMAL,
                         INK + (0.38,), tracking=0.02, shadow=False)
        self._draw_text_left(cr, ver, x, y, alpha)

        r = 0.025 * H
        shut_x = W - 0.030 * W - r
        rest_x = shut_x - 2.0 * r - 14.0 * s
        for key, bx, icon, label in (
            ("power_restart", rest_x, icon_restart, "Restart"),
            ("power_shutdown", shut_x, icon_power, "Shut down"),
        ):
            hov = self.hover == key or self.kb_focus == key
            pressed = self.press[0] == key and (now - self.press[1]) < 0.12
            sc = 0.94 if pressed else (1.06 if hov else 1.0)
            cr.save()
            cr.translate(bx, y)
            cr.scale(sc, sc)
            cr.set_source_rgba(1, 1, 1, (0.14 if hov else 0.06) * alpha)
            cr.arc(0, 0, r, 0, math.tau)
            cr.fill()
            if hov:
                cr.set_source_rgba(ROSE[0], ROSE[1], ROSE[2], 0.55 * alpha)
            else:
                cr.set_source_rgba(1, 1, 1, 0.12 * alpha)
            cr.set_line_width(1.4 * s)
            cr.arc(0, 0, r, 0, math.tau)
            cr.stroke()
            col = ROSE2 + (0.95 * alpha,) if hov else INK + (0.72 * alpha,)
            icon(cr, 0, 0, r * 1.25, col)
            if self.kb_focus == key:
                cr.set_source_rgba(1, 1, 1, 0.85 * alpha)
                cr.set_line_width(1.6 * s)
                cr.arc(0, 0, r + 4.0 * s, 0, math.tau)
                cr.stroke()
            cr.restore()
            self.hit[key] = (bx - r * 1.25, y - r * 1.25, r * 2.5, r * 2.5)
            if hov:
                tip = self._text("tip:" + key, label, 0.0135 * H, Pango.Weight.MEDIUM,
                                 INK + (0.92,), shadow=False)
                tw = tip["w"] + 20.0 * s
                th = tip["h"] + 10.0 * s
                tx = bx - tw / 2.0
                ty = y - r - 12.0 * s - th
                rounded_rect(cr, tx, ty, tw, th, 8.0 * s)
                cr.set_source_rgba(0.06, 0.065, 0.10, 0.90 * alpha)
                cr.fill_preserve()
                cr.set_source_rgba(1, 1, 1, 0.14 * alpha)
                cr.set_line_width(1.0 * s)
                cr.stroke()
                self._draw_text(cr, tip, bx, ty + th / 2.0, alpha)

    def _draw_top_chips(self, cr, W, H, L, now, alpha):
        s = self.s
        lock_c = self._text("locked", "Locked", 0.0135 * H, Pango.Weight.MEDIUM,
                            INK + (0.62,), tracking=0.04, shadow=False)
        pw = lock_c["w"] + 44.0 * s
        ph = lock_c["h"] + 10.0 * s
        x = 0.030 * W
        y = 0.048 * H - ph / 2.0
        rounded_rect(cr, x, y, pw, ph, 8.0 * s)
        cr.set_source_rgba(1, 1, 1, 0.055 * alpha)
        cr.fill_preserve()
        cr.set_source_rgba(1, 1, 1, 0.10 * alpha)
        cr.set_line_width(1.0 * s)
        cr.stroke()
        icon_lock(cr, x + 17.0 * s, y + ph / 2.0, 12.0 * s, INK + (0.62 * alpha,))
        self._draw_text_left(cr, lock_c, x + 29.0 * s, y + ph / 2.0, alpha)

        label = self.layout_label()
        if label:
            c = self._text("layout", label, 0.0135 * H, Pango.Weight.MEDIUM,
                           INK + (0.62,), tracking=0.04, shadow=False)
            pw = c["w"] + 22.0 * s
            ph = c["h"] + 10.0 * s
            x = W - 0.030 * W - pw
            y = 0.048 * H - ph / 2.0
            clickable = len(self.layouts) > 1
            hov = clickable and (self.hover == "layout" or self.kb_focus == "layout")
            rounded_rect(cr, x, y, pw, ph, 8.0 * s)
            cr.set_source_rgba(1, 1, 1, (0.12 if hov else 0.055) * alpha)
            cr.fill_preserve()
            cr.set_source_rgba(1, 1, 1, (0.22 if hov else 0.10) * alpha)
            cr.set_line_width(1.0 * s)
            cr.stroke()
            self._draw_text(cr, c, x + pw / 2.0, y + ph / 2.0, alpha)
            if clickable:
                self.hit["layout"] = (x, y, pw, ph)

    def _draw_modal(self, cr, W, H, now):
        s = self.s
        p = clamp01((now - self.modal_t0) / 0.22)
        e = ease_out(p)
        cr.set_source_rgba(0.0, 0.0, 0.0, 0.55 * e)
        cr.paint()
        cw = 440.0 * s
        ch = 268.0 * s
        cx = W * 0.5
        cy = H * 0.5
        sc = 0.94 + 0.06 * ease_out_back(p)
        cr.save()
        cr.translate(cx, cy)
        cr.scale(sc, sc)
        cr.translate(-cx, -cy)
        x = cx - cw / 2.0
        y = cy - ch / 2.0
        for i, (grow, a) in enumerate(((14.0, 0.06), (8.0, 0.09), (3.0, 0.12))):
            rounded_rect(cr, x - grow * s, y - grow * s + 8.0 * s, cw + grow * 2 * s, ch + grow * 2 * s, 24.0 * s + grow * s)
            cr.set_source_rgba(0, 0, 0, a * e)
            cr.fill()
        rounded_rect(cr, x, y, cw, ch, 24.0 * s)
        cr.set_source_rgba(0.085, 0.088, 0.125, 0.95 * e)
        cr.fill_preserve()
        cr.set_source_rgba(1, 1, 1, 0.14 * e)
        cr.set_line_width(1.2 * s)
        cr.stroke()
        if self.modal == "restart":
            badge_col = AMBER
            icon = icon_restart
            title = "Restart LuminaOS?"
            sub = "Your session will close and LuminaOS will restart."
            ok_label = "Restart"
        elif self.modal == "suspend":
            badge_col = TEAL
            icon = icon_suspend
            title = "Suspend LuminaOS?"
            sub = "Your session stays open while LuminaOS sleeps."
            ok_label = "Suspend"
        else:
            badge_col = ROSE
            icon = icon_power
            title = "Shut down LuminaOS?"
            sub = "Your session will close and LuminaOS will shut down."
            ok_label = "Shut down"
        br = 26.0 * s
        by0 = y + 58.0 * s
        cr.set_source_rgba(badge_col[0], badge_col[1], badge_col[2], 0.16 * e)
        cr.arc(cx, by0, br, 0, math.tau)
        cr.fill()
        cr.set_source_rgba(badge_col[0], badge_col[1], badge_col[2], 0.55 * e)
        cr.set_line_width(1.4 * s)
        cr.arc(cx, by0, br, 0, math.tau)
        cr.stroke()
        icon(cr, cx, by0, br * 1.15, badge_col + (0.95 * e,))
        tc = self._text("modal_title", title, 0.022 * H, Pango.Weight.SEMIBOLD, INK + (0.96,), shadow=False)
        self._draw_text(cr, tc, cx, y + 112.0 * s, e)
        sub_c = self._text("modal_sub", sub, 0.0145 * H, Pango.Weight.NORMAL, INK + (0.52,), shadow=False)
        self._draw_text(cr, sub_c, cx, y + 148.0 * s, e)
        bw = 160.0 * s
        bh = 44.0 * s
        by = y + ch - 62.0 * s
        cancel_x = cx - 8.0 * s - bw
        ok_x = cx + 8.0 * s
        for key, bx, label, primary in (
            ("modal_cancel", cancel_x, "Cancel", False),
            ("modal_ok", ok_x, ok_label, True),
        ):
            hov = self.hover == key or self.kb_focus == key
            pressed = self.press[0] == key and (now - self.press[1]) < 0.12
            bsc = 0.96 if pressed else (1.03 if hov else 1.0)
            cr.save()
            cr.translate(bx + bw / 2.0, by + bh / 2.0)
            cr.scale(bsc, bsc)
            cr.translate(-(bx + bw / 2.0), -(by + bh / 2.0))
            rounded_rect(cr, bx, by, bw, bh, bh / 2.0)
            if primary:
                lg = cairo.LinearGradient(bx, by, bx + bw, by + bh)
                lg.add_color_stop_rgba(0.0, ROSE[0], ROSE[1], ROSE[2], (1.0 if hov else 0.94) * e)
                lg.add_color_stop_rgba(1.0, ROSE2[0], ROSE2[1], ROSE2[2], (1.0 if hov else 0.94) * e)
                cr.set_source(lg)
                cr.fill()
                col = (1, 1, 1, 0.98 * e)
            else:
                cr.set_source_rgba(1, 1, 1, (0.13 if hov else 0.07) * e)
                cr.fill_preserve()
                cr.set_source_rgba(1, 1, 1, 0.16 * e)
                cr.set_line_width(1.2 * s)
                cr.stroke()
                col = INK + (0.92 * e,)
            if self.kb_focus == key:
                rounded_rect(cr, bx - 4.0 * s, by - 4.0 * s, bw + 8.0 * s, bh + 8.0 * s, bh / 2.0 + 4.0 * s)
                cr.set_source_rgba(1, 1, 1, 0.75 * e)
                cr.set_line_width(1.6 * s)
                cr.stroke()
            lc = self._text("modal_btn:" + label, label, 0.0165 * H, Pango.Weight.SEMIBOLD, col, shadow=False)
            self._draw_text(cr, lc, bx + bw / 2.0, by + bh / 2.0, e)
            cr.restore()
            self.hit[key] = (bx, by, bw, bh)
        cr.restore()
        self.hit["modal_card"] = (x, y, cw, ch)


class FakeBridge:
    """Stand-in for preview/screenshot runs (no LightDM)."""

    def __init__(self, users=None, layouts=None):
        self.users = users or [{"name": "furqan", "display": "Muhammad Furqan", "logged_in": False, "image": ""}]
        self.layouts = layouts or [{"name": "us", "short": "us"}]
        self.default_session = "lumina"
        self.lock_hint = False

    def authenticate(self, username):
        pass

    def respond(self, password):
        pass

    def start_session(self):
        pass

    def power(self, action):
        pass

    def cycle_layout(self):
        pass


class LightDMBridge:
    """ctypes binding to liblightdm-gobject-1 plus the greeter state machine."""

    class _GList(ctypes.Structure):
        pass

    class _GSList(ctypes.Structure):
        pass

    class _GError(ctypes.Structure):
        _fields_ = [("domain", ctypes.c_uint32), ("code", ctypes.c_int), ("message", ctypes.c_char_p)]

    def __init__(self, ui):
        self.ui = ui
        self.lib = ctypes.CDLL("liblightdm-gobject-1.so.0")
        self.gobj = ctypes.CDLL("libgobject-2.0.so.0")
        self._setup()
        self.greeter = self.lib.lightdm_greeter_new()
        self.connected = False
        self.username = ""
        self.session_key = "lumina"
        self.lock_hint = False
        self.select_hint = ""
        self.prompt_active = False
        self.pending = None
        self._cbs = []
        self._user_refresh_scheduled = False
        self.layouts = []
        self.layout_index = 0
        self.sessions = []
        self.session_index = 0
        self._connect_signals()
        self._connect_user_signals()

    def _setup(self):
        L = self.lib
        vp = ctypes.c_void_p
        cp = ctypes.c_char_p
        ci = ctypes.c_int
        self._GList._fields_ = [("data", vp), ("next", ctypes.POINTER(self._GList)), ("prev", ctypes.POINTER(self._GList))]
        self._GSList._fields_ = [("data", vp), ("next", ctypes.POINTER(self._GSList))]
        L.lightdm_greeter_new.restype = vp
        L.lightdm_greeter_connect_to_daemon_sync.argtypes = [vp, ctypes.POINTER(vp)]
        L.lightdm_greeter_connect_to_daemon_sync.restype = ci
        L.lightdm_greeter_get_default_session_hint.argtypes = [vp]
        L.lightdm_greeter_get_default_session_hint.restype = cp
        L.lightdm_greeter_get_lock_hint.argtypes = [vp]
        L.lightdm_greeter_get_lock_hint.restype = ci
        L.lightdm_greeter_get_select_user_hint.argtypes = [vp]
        L.lightdm_greeter_get_select_user_hint.restype = cp
        L.lightdm_greeter_authenticate.argtypes = [vp, cp, ctypes.POINTER(vp)]
        L.lightdm_greeter_authenticate.restype = ci
        L.lightdm_greeter_respond.argtypes = [vp, cp, ctypes.POINTER(vp)]
        L.lightdm_greeter_respond.restype = ci
        L.lightdm_greeter_cancel_authentication.argtypes = [vp, ctypes.POINTER(vp)]
        L.lightdm_greeter_cancel_authentication.restype = ci
        L.lightdm_greeter_get_in_authentication.argtypes = [vp]
        L.lightdm_greeter_get_in_authentication.restype = ci
        L.lightdm_greeter_get_is_authenticated.argtypes = [vp]
        L.lightdm_greeter_get_is_authenticated.restype = ci
        L.lightdm_greeter_get_authentication_user.argtypes = [vp]
        L.lightdm_greeter_get_authentication_user.restype = cp
        L.lightdm_greeter_start_session_sync.argtypes = [vp, cp, ctypes.POINTER(vp)]
        L.lightdm_greeter_start_session_sync.restype = ci
        L.lightdm_user_list_get_instance.restype = vp
        L.lightdm_user_list_get_users.argtypes = [vp]
        L.lightdm_user_list_get_users.restype = ctypes.POINTER(self._GList)
        L.lightdm_user_get_name.argtypes = [vp]
        L.lightdm_user_get_name.restype = cp
        L.lightdm_user_get_display_name.argtypes = [vp]
        L.lightdm_user_get_display_name.restype = cp
        L.lightdm_user_get_real_name.argtypes = [vp]
        L.lightdm_user_get_real_name.restype = cp
        L.lightdm_user_get_image.argtypes = [vp]
        L.lightdm_user_get_image.restype = cp
        L.lightdm_user_get_logged_in.argtypes = [vp]
        L.lightdm_user_get_logged_in.restype = ci
        L.lightdm_get_can_restart.restype = ci
        L.lightdm_get_can_shutdown.restype = ci
        L.lightdm_get_can_suspend.restype = ci
        L.lightdm_restart.argtypes = [ctypes.POINTER(vp)]
        L.lightdm_restart.restype = ci
        L.lightdm_shutdown.argtypes = [ctypes.POINTER(vp)]
        L.lightdm_shutdown.restype = ci
        L.lightdm_suspend.argtypes = [ctypes.POINTER(vp)]
        L.lightdm_suspend.restype = ci
        L.lightdm_get_layouts.restype = ctypes.POINTER(self._GSList)
        L.lightdm_get_layout.argtypes = []
        L.lightdm_get_layout.restype = vp
        L.lightdm_set_layout.argtypes = [vp]
        L.lightdm_set_layout.restype = ci
        L.lightdm_layout_get_name.argtypes = [vp]
        L.lightdm_layout_get_name.restype = cp
        L.lightdm_layout_get_short_description.argtypes = [vp]
        L.lightdm_layout_get_short_description.restype = cp
        L.lightdm_get_sessions.restype = ctypes.POINTER(self._GSList)
        L.lightdm_session_get_key.argtypes = [vp]
        L.lightdm_session_get_key.restype = cp
        L.lightdm_session_get_name.argtypes = [vp]
        L.lightdm_session_get_name.restype = cp
        self.gobj.g_signal_connect_data.argtypes = [vp, cp, vp, vp, vp, ci]
        self.gobj.g_signal_connect_data.restype = ctypes.c_ulong
        self.gobj.g_error_free.argtypes = [vp]

    @staticmethod
    def _s(ptr):
        if not ptr:
            return ""
        try:
            return ptr.decode("utf-8", "replace")
        except Exception as e:
            log("string decode failed: %s" % e)
            return ""

    def _err(self, err):
        if not err or not err.value:
            return ""
        try:
            e = ctypes.cast(err, ctypes.POINTER(self._GError)).contents
            msg = self._s(e.message)
        except Exception as e:
            log("GError read failed: %s" % e)
            msg = ""
        try:
            self.gobj.g_error_free(err)
        except Exception as e:
            log("g_error_free failed: %s" % e)
        return msg

    def _connect_signal(self, name, cb):
        self._cbs.append(cb)
        self.gobj.g_signal_connect_data(self.greeter, name.encode(), ctypes.cast(cb, ctypes.c_void_p), None, None, 0)

    def _connect_signals(self):
        vp = ctypes.c_void_p
        self._connect_signal("show-prompt", ctypes.CFUNCTYPE(None, vp, ctypes.c_char_p, ctypes.c_int)(self._on_show_prompt))
        self._connect_signal("show-message", ctypes.CFUNCTYPE(None, vp, ctypes.c_char_p, ctypes.c_int)(self._on_show_message))
        self._connect_signal("authentication-complete", ctypes.CFUNCTYPE(None, vp)(self._on_auth_complete))
        self._connect_signal("reset", ctypes.CFUNCTYPE(None, vp)(self._on_reset))
        self._connect_signal("idle", ctypes.CFUNCTYPE(None, vp)(self._on_idle))

    def _connect_user_signals(self):
        self.user_list = self.lib.lightdm_user_list_get_instance()
        if not self.user_list:
            return
        vp = ctypes.c_void_p
        cb = ctypes.CFUNCTYPE(None, vp, vp)(self._on_user_list_changed)
        self._cbs.append(cb)
        for sig in ("user-added", "user-changed", "user-removed"):
            self.gobj.g_signal_connect_data(self.user_list, sig.encode(), ctypes.cast(cb, ctypes.c_void_p), None, None, 0)

    # ---- signals
    def _on_show_prompt(self, _g, text, ptype):
        self.prompt_active = True
        secret = (ptype == 1)
        if self.pending is not None:
            pw = self.pending
            self.pending = None
            self.prompt_active = False
            GLib.idle_add(self._respond_idle, pw)
            return
        self.ui.on_prompt(self._s(text), secret)

    def _respond_idle(self, pw):
        self._respond_now(pw)
        return False

    def _on_show_message(self, _g, text, mtype):
        self.ui.on_message(self._s(text), mtype == 1)

    def _on_auth_complete(self, _g):
        ok = bool(self.lib.lightdm_greeter_get_is_authenticated(self.greeter))
        self.prompt_active = False
        if ok:
            log("authentication complete: ok user=%s" % self.username)
            self.ui.on_auth_ok()
            GLib.timeout_add(120, self._start_session)
        else:
            log("authentication complete: failed user=%s" % self.username)
            self.ui.on_auth_fail()
            GLib.timeout_add(700, self._restart_auth)

    def _on_reset(self, _g):
        log("greeter reset")
        self.prompt_active = False
        self.pending = None
        self.ui.on_reset()
        GLib.timeout_add(80, self._restart_auth)

    def _on_idle(self, _g):
        pass

    def _on_user_list_changed(self, _list, _user):
        if self._user_refresh_scheduled:
            return
        self._user_refresh_scheduled = True
        GLib.timeout_add(90, self._refresh_users)

    # ---- flow
    def connect(self):
        err = ctypes.c_void_p()
        ok = self.lib.lightdm_greeter_connect_to_daemon_sync(self.greeter, ctypes.byref(err))
        if not ok:
            log("connect to LightDM failed: %s" % self._err(err))
            return False
        self.connected = True
        # Non-resettable on purpose: LightDM stops the greeter and reuses its X
        # server for the user session (the VBoxClient display helper follows it).
        self.session_key = self._s(self.lib.lightdm_greeter_get_default_session_hint(self.greeter)) or "lumina"
        self.lock_hint = bool(self.lib.lightdm_greeter_get_lock_hint(self.greeter))
        self.select_hint = self._s(self.lib.lightdm_greeter_get_select_user_hint(self.greeter))
        log("connected to LightDM (session=%s lock=%s select=%s)" % (self.session_key, self.lock_hint, self.select_hint))
        self._load_layouts()
        self._load_sessions()
        self._refresh_users(initial=True)
        return True

    def _load_layouts(self):
        layouts = []
        idx = 0
        try:
            node = self.lib.lightdm_get_layouts()
            while node:
                l = node.contents.data
                name = self._s(self.lib.lightdm_layout_get_name(l))
                short = self._s(self.lib.lightdm_layout_get_short_description(l)) or name
                layouts.append({"name": name, "short": short, "ptr": l})
                node = node.contents.next
            cur = self.lib.lightdm_get_layout()
            if cur:
                cname = self._s(self.lib.lightdm_layout_get_name(cur))
                for i, l in enumerate(layouts):
                    if l["name"] == cname:
                        idx = i
                        break
        except Exception:
            log("layout load failed: " + traceback.format_exc().replace("\n", " | "))
            layouts, idx = [], 0
        self.layouts = layouts
        self.layout_index = idx
        self.ui.set_layouts(layouts, idx)

    def _load_sessions(self):
        sessions = []
        try:
            node = self.lib.lightdm_get_sessions()
            while node:
                s = node.contents.data
                key = self._s(self.lib.lightdm_session_get_key(s))
                name = self._s(self.lib.lightdm_session_get_name(s)) or key
                if key:
                    sessions.append({"key": key, "name": name})
                node = node.contents.next
        except Exception:
            log("session list failed: " + traceback.format_exc().replace("\n", " | "))
            sessions = []
        idx = 0
        for i, s in enumerate(sessions):
            if s["key"] == self.session_key:
                idx = i
                break
        self.sessions = sessions
        self.session_index = idx
        self.ui.set_sessions(sessions, idx)

    def cycle_layout(self):
        if len(self.layouts) < 2:
            return
        self.layout_index = (self.layout_index + 1) % len(self.layouts)
        try:
            self.lib.lightdm_set_layout(self.layouts[self.layout_index]["ptr"])
        except Exception as e:
            log("layout switch failed: %s" % e)
        self.ui.set_layouts(self.layouts, self.layout_index)

    def _passwd_users(self):
        users = []
        try:
            with open("/etc/passwd") as f:
                for line in f:
                    p = line.rstrip("\n").split(":")
                    if len(p) < 7:
                        continue
                    try:
                        uid = int(p[2])
                    except ValueError:
                        continue
                    if uid < 1000 or uid >= 65000:
                        continue
                    shell = p[6]
                    if shell.endswith("nologin") or shell.endswith("/false"):
                        continue
                    disp = p[4].split(",")[0].strip() or p[0]
                    users.append({"name": p[0], "display": disp, "logged_in": False, "image": ""})
        except Exception:
            log("passwd user scan failed: " + traceback.format_exc().replace("\n", " | "))
        return users

    def _pick_user(self, users):
        if not users:
            return ""
        if self.lock_hint:
            for u in users:
                if u.get("logged_in"):
                    return u["name"]
        if self.select_hint:
            for u in users:
                if u["name"] == self.select_hint:
                    return u["name"]
        for u in users:
            if u.get("logged_in"):
                return u["name"]
        return users[0]["name"]

    def _refresh_users(self, initial=False):
        self._user_refresh_scheduled = False
        users = []
        try:
            if self.user_list:
                node = self.lib.lightdm_user_list_get_users(self.user_list)
                while node:
                    u = node.contents.data
                    name = self._s(self.lib.lightdm_user_get_name(u))
                    if name and name != "lightdm":
                        disp = self._s(self.lib.lightdm_user_get_display_name(u)) or self._s(self.lib.lightdm_user_get_real_name(u)) or name
                        img = self._s(self.lib.lightdm_user_get_image(u))
                        users.append({"name": name, "display": disp, "logged_in": bool(self.lib.lightdm_user_get_logged_in(u)), "image": img})
                    node = node.contents.next
        except Exception:
            log("user list failed: " + traceback.format_exc().replace("\n", " | "))
            users = []
        if not users:
            users = self._passwd_users()
        if not users:
            return False
        pick = self._pick_user(users)
        self.ui.set_users(users, select=pick)
        if initial or not self.username:
            self.select_user(pick)
        return False

    def select_user(self, name):
        if not name:
            return
        self.username = name
        self.pending = None
        self.prompt_active = False
        if self.lib.lightdm_greeter_get_in_authentication(self.greeter):
            self.lib.lightdm_greeter_cancel_authentication(self.greeter, None)
        err = ctypes.c_void_p()
        ok = self.lib.lightdm_greeter_authenticate(self.greeter, name.encode("utf-8"), ctypes.byref(err))
        if not ok:
            log("authenticate(%s) failed: %s" % (name, self._err(err)))
        else:
            log("authenticate(%s) started" % name)

    def _restart_auth(self):
        if self.ui.auth_state == "success":
            return False
        if self.username:
            self.select_user(self.username)
        return False

    def respond(self, password):
        if not self.connected:
            return
        self.ui.on_auth_start()
        if not self.lib.lightdm_greeter_get_in_authentication(self.greeter):
            self.pending = password
            self.select_user(self.username)
            return
        if not self.prompt_active:
            self.pending = password
            return
        self.prompt_active = False
        self._respond_now(password)

    def _respond_now(self, password):
        err = ctypes.c_void_p()
        ok = self.lib.lightdm_greeter_respond(self.greeter, password.encode("utf-8"), ctypes.byref(err))
        if not ok:
            log("respond failed: %s" % self._err(err))
            self.ui.on_auth_fail("Could not send the password. Try again.")
            GLib.timeout_add(700, self._restart_auth)

    def _start_session(self):
        err = ctypes.c_void_p()
        ok = self.lib.lightdm_greeter_start_session_sync(self.greeter, self.session_key.encode("utf-8"), ctypes.byref(err))
        if ok:
            log("session %s started for %s" % (self.session_key, self.username))
            os._exit(0)
        msg = self._err(err)
        log("start_session failed: %s" % msg)
        self.ui.on_auth_fail("Could not start the session. %s" % msg)
        GLib.timeout_add(700, self._restart_auth)
        return False

    def power(self, action):
        err = ctypes.c_void_p()
        if action == "restart":
            fn = self.lib.lightdm_restart
        elif action == "suspend":
            fn = self.lib.lightdm_suspend
        else:
            fn = self.lib.lightdm_shutdown
        ok = fn(ctypes.byref(err))
        if not ok:
            msg = self._err(err)
            log("power %s failed: %s" % (action, msg))
            self.ui.on_power_failed(action, msg)
        else:
            log("power %s requested" % action)


class GreeterA11y:
    """AT-SPI accessible tree for the Cairo-drawn greeter.

    The greeter paints every control itself, so assistive technology would
    otherwise see an empty window.  A transparent Gtk.Fixed overlay mirrors
    the controls as real widgets with accessible names and descriptions:
    buttons call the same handlers as mouse and keyboard, the password field
    is exposed as a protected entry, and the status line uses the ALERT role
    so Orca announces sign-in errors.  The overlay never takes keyboard focus
    (the window keeps its own Tab/Enter handling) and pointer input is
    forwarded to the window's hit-testing so hover and press visuals stay
    unchanged.
    """

    def __init__(self, win, ui):
        self.win = win
        self.ui = ui
        self.fixed = Gtk.Fixed()
        self.fixed.set_halign(Gtk.Align.FILL)
        self.fixed.set_valign(Gtk.Align.FILL)
        self.fixed.set_hexpand(True)
        self.fixed.set_vexpand(True)
        self.fixed.get_style_context().add_class("lumina-a11y")
        acc = self.fixed.get_accessible()
        acc.set_name(A11Y_LABELS["controls"][0])
        acc.set_description(A11Y_LABELS["controls"][1])
        self._sig = None
        self._user_sig = ()
        self._user_buttons = []
        self._install_css()
        self._build()

    def _install_css(self):
        try:
            css = Gtk.CssProvider()
            css.load_from_data(
                b".lumina-a11y button, .lumina-a11y entry, .lumina-a11y label {"
                b" background: none; border: none; box-shadow: none; outline: none;"
                b" color: transparent; text-shadow: none; min-height: 0; min-width: 0;"
                b" padding: 0; margin: 0; }"
                b".lumina-a11y entry selection { background: transparent; color: transparent; }"
            )
            Gtk.StyleContext.add_provider_for_screen(
                Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        except Exception as e:
            log("accessibility CSS setup failed: %s" % e)

    def _build(self):
        self.clock = self._label(A11Y_LABELS["clock"][0], A11Y_LABELS["clock"][1])
        self.user = self._label(A11Y_LABELS["user"][0], A11Y_LABELS["user"][1])
        self.field = Gtk.Entry()
        self.field.set_editable(False)
        self.field.set_can_focus(False)
        self.field.set_focus_on_click(False)
        self.field.set_visibility(False)
        self.field.set_opacity(0.0)
        f_acc = self.field.get_accessible()
        f_acc.set_name(A11Y_LABELS["field"][0])
        f_acc.set_description(A11Y_LABELS["field"][1])
        f_acc.set_role(Atk.Role.PASSWORD_TEXT)
        self.field.connect("button-press-event", self._on_field_click)
        self.fixed.put(self.field, 0, 0)
        self.buttons = {
            "submit": self._button("submit", A11Y_LABELS["submit"][0], A11Y_LABELS["submit"][1]),
            "layout": self._button("layout", A11Y_LABELS["layout"][0], A11Y_LABELS["layout"][1]),
            "power_restart": self._button("power_restart", A11Y_LABELS["restart"][0], A11Y_LABELS["restart"][1]),
            "power_shutdown": self._button("power_shutdown", A11Y_LABELS["shutdown"][0], A11Y_LABELS["shutdown"][1]),
            "modal_cancel": self._button("modal_cancel", A11Y_LABELS["cancel"][0], A11Y_LABELS["cancel"][1]),
            "modal_ok": self._button("modal_ok", A11Y_LABELS["modal"]["shutdown"], A11Y_LABELS["shutdown"][1]),
        }
        self.status = self._label(A11Y_LABELS["status"][0], A11Y_LABELS["status"][1], role=Atk.Role.ALERT)

    def _label(self, name, desc, role=None):
        w = Gtk.Label(label="")
        w.set_can_focus(False)
        w.set_opacity(0.0)
        acc = w.get_accessible()
        acc.set_name(name)
        acc.set_description(desc)
        if role is not None:
            acc.set_role(role)
        self.fixed.put(w, 0, 0)
        return w

    def _button(self, key, name, desc):
        b = Gtk.Button()
        b.set_relief(Gtk.ReliefStyle.NONE)
        b.set_can_focus(False)
        b.set_focus_on_click(False)
        b.set_opacity(0.0)
        acc = b.get_accessible()
        acc.set_name(name)
        acc.set_description(desc)
        b.connect("clicked", self._on_clicked, key)
        b.connect("button-press-event", self._on_pressed, key)
        b.connect("enter-notify-event", self._on_enter, key)
        b.connect("leave-notify-event", self._on_leave, key)
        self.fixed.put(b, 0, 0)
        return b

    # ---- events
    def _on_clicked(self, _w, key):
        if key == "modal_cancel":
            self.win._modal_activate(False)
        elif key == "modal_ok":
            self.win._modal_activate(True)
        else:
            self.win._activate(key)

    def _on_pressed(self, _w, _ev, key):
        ui = self.ui
        if ui.modal and key not in ("modal_cancel", "modal_ok"):
            return False
        ui.press = (key, time.monotonic())
        ui.invalidate("full")
        return False

    def _on_enter(self, _w, _ev, key):
        ui = self.ui
        if ui.modal and key not in ("modal_cancel", "modal_ok"):
            return False
        if ui.hover != key:
            ui.hover = key
            ui.invalidate("full")
        self.win._set_cursor(True)
        return False

    def _on_leave(self, _w, _ev, key):
        ui = self.ui
        if ui.hover == key:
            ui.hover = None
            ui.invalidate("full")
        if ui.hover is None:
            self.win._set_cursor(False)
        return False

    def _on_field_click(self, _w, _ev):
        if not self.ui.modal:
            self.win._activate("field")
        return True

    # ---- state sync
    def _place(self, w, rect, visible):
        if not visible or rect is None:
            if w.get_visible():
                w.hide()
            return
        x, y, ww, hh = rect
        self.fixed.move(w, int(x), int(y))
        w.set_size_request(max(1, int(ww)), max(1, int(hh)))
        if not w.get_visible():
            w.show()

    def _sync_users(self, users, selected):
        names = tuple(u["name"] for u in users)
        if names != self._user_sig:
            for b in self._user_buttons:
                self.fixed.remove(b)
                b.destroy()
            self._user_buttons = []
            for u in users:
                label = u.get("display") or u["name"]
                self._user_buttons.append(
                    self._button("user:" + u["name"], label, A11Y_LABELS["switch_user"][1]))
            self._user_sig = names
        for i, b in enumerate(self._user_buttons):
            u = users[i]
            label = u.get("display") or u["name"]
            acc = b.get_accessible()
            acc.set_name(label)
            acc.set_description(
                A11Y_LABELS["current_user"][1] if i == selected else A11Y_LABELS["switch_user"][1])

    def sync(self, force=False):
        ui = self.ui
        win = self.win
        W = win.get_allocated_width()
        H = win.get_allocated_height()
        if W < 16 or H < 16:
            return
        s = ui.s
        L = ui._layout(W, H)
        cx = L["cx"]
        users = ui.users
        modal = ui.modal
        status_kind, status_text = ui.status_line()
        sig = (W, H, modal, ui.user_index, len(users), ui.layout_index, len(ui.layouts),
               status_kind, status_text, ui.auth_state, ui.prompt_text,
               len(ui.password), ui.caps_on, ui.display_name(), ui.clock_text(),
               ui.date_text(), ui.greeting(), ui.layout_label(),
               tuple(u["name"] for u in users))
        if not force and sig == self._sig:
            return
        self._sig = sig
        self._sync_users(users, ui.user_index)
        hit = ui.hit
        clock_text = "%s, %s" % (ui.clock_text(), ui.date_text())
        self.clock.set_text(clock_text)
        self.clock.get_accessible().set_name(clock_text)
        self._place(self.clock, (cx - 0.25 * W, L["clock_y"] - 0.085 * H, 0.5 * W, 0.17 * H), True)
        self.user.set_text(ui.display_name())
        self.user.get_accessible().set_name(ui.display_name())
        self.user.get_accessible().set_description(ui.greeting())
        self._place(self.user, (cx - 0.2 * W, L["name_y"] - 24 * s, 0.4 * W, 48 * s), True)
        self.status.set_text(status_text)
        self.status.get_accessible().set_name(status_text)
        self._place(self.status, (cx - 0.25 * W, L["status_y"] - 26 * s, 0.5 * W, 52 * s), bool(status_text))
        fx, ftop, fw, fh = L["field"]
        fy = L["fy"]
        self.field.get_accessible().set_name(ui.prompt_text)
        if self.field.get_text() != ui.password:
            self.field.set_text(ui.password)
        self._place(self.field, (fx, ftop, fw, fh), not modal)
        submit = hit.get("submit") or (fx + fw - 60 * s, fy - 20 * s, 40 * s, 40 * s)
        self._place(self.buttons["submit"], submit, not modal)
        self.buttons["layout"].get_accessible().set_name(
            "%s: %s" % (A11Y_LABELS["layout"][0], ui.layout_label()))
        layout_rect = hit.get("layout") or (W - 0.15 * W, 0.02 * H, 0.12 * W, 0.05 * H)
        self._place(self.buttons["layout"], layout_rect, not modal and len(ui.layouts) > 1)
        r = 0.025 * H
        shut_x = W - 0.030 * W - r
        rest_x = shut_x - 2.0 * r - 14.0 * s
        by = L["bottom_y"]
        self._place(self.buttons["power_restart"],
                    hit.get("power_restart") or (rest_x - r * 1.25, by - r * 1.25, r * 2.5, r * 2.5), not modal)
        self._place(self.buttons["power_shutdown"],
                    hit.get("power_shutdown") or (shut_x - r * 1.25, by - r * 1.25, r * 2.5, r * 2.5), not modal)
        n = len(users)
        if n > 1:
            cr = 0.019 * H
            gap = cr * 2.9
            total = (n - 1) * gap
            cy = L["chips_y"]
            for i, b in enumerate(self._user_buttons):
                x = cx - total / 2.0 + i * gap
                self._place(b, hit.get("user:" + users[i]["name"]) or (x - cr * 1.3, cy - cr * 1.3, cr * 2.6, cr * 2.6), not modal)
        else:
            for b in self._user_buttons:
                self._place(b, None, False)
        if modal:
            mw = 440.0 * s
            mh = 268.0 * s
            my = H * 0.5 - mh / 2.0
            bw = 160.0 * s
            bh = 44.0 * s
            mby = my + mh - 62.0 * s
            cancel_x = cx - 8.0 * s - bw
            ok_x = cx + 8.0 * s
            ok_label = A11Y_LABELS["modal"].get(modal, A11Y_LABELS["modal"]["shutdown"])
            self.buttons["modal_ok"].get_accessible().set_name(ok_label)
            self._place(self.buttons["modal_cancel"], hit.get("modal_cancel") or (cancel_x, mby, bw, bh), True)
            self._place(self.buttons["modal_ok"], hit.get("modal_ok") or (ok_x, mby, bw, bh), True)
        else:
            self._place(self.buttons["modal_cancel"], None, False)
            self._place(self.buttons["modal_ok"], None, False)


class GreeterWindow(Gtk.Window):
    def __init__(self, ui, bridge):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.ui = ui
        self.bridge = bridge
        self.set_decorated(False)
        self.set_app_paintable(True)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_accept_focus(True)
        self.set_focus_on_map(True)
        self.set_keep_above(True)
        self.set_title("LuminaOS Lock Screen")
        try:
            acc = self.get_accessible()
            acc.set_name("LuminaOS sign-in")
            acc.set_description("Lock screen. Enter your password to sign in.")
        except Exception as e:
            log("accessible setup failed: %s" % e)
        self.stick()
        scr = self.get_screen()
        vis = scr.get_rgba_visual() if scr else None
        if vis is not None:
            self.set_visual(vis)
        self.set_can_focus(True)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.POINTER_MOTION_MASK |
                        Gdk.EventMask.KEY_PRESS_MASK | Gdk.EventMask.STRUCTURE_MASK |
                        Gdk.EventMask.FOCUS_CHANGE_MASK)
        self.connect("draw", self._on_draw)
        self.connect("key-press-event", self._on_key)
        self.connect("button-press-event", self._on_click)
        self.connect("motion-notify-event", self._on_motion)
        self.connect("delete-event", lambda *a: True)
        self.connect("realize", self._on_realize)
        self.connect("map-event", self._on_map)
        self.connect("screen-changed", self._on_screen_changed)
        self._geom = None
        self._place(scr)
        self.fullscreen()
        self.show_all()
        self.present()
        self.grab_focus()
        acc = self.get_accessible()
        acc.set_name(A11Y_LABELS["window"][0])
        acc.set_description(A11Y_LABELS["window"][1])
        self._a11y = GreeterA11y(self, self.ui)
        self.add(self._a11y.fixed)
        self._a11y.fixed.show_all()
        self._a11y.sync(force=True)
        self._a11y_err = False
        self._last_motion = time.monotonic()
        self._blank = False
        self._cursor_arrow = None
        self._cursor_hand = None
        self._cursor_blank = None
        GLib.timeout_add(33, self._tick)
        for delay in (60, 250, 700, 1500):
            GLib.timeout_add(delay, self._focus_window)

    def _place(self, scr):
        try:
            if scr is None:
                return
            mon = None
            for getter in (lambda: self.get_display().get_primary_monitor(),
                           lambda: self.get_display().get_monitor(0),
                           lambda: scr.get_monitor(0)):
                try:
                    mon = getter()
                except Exception as e:
                    log("monitor probe failed: %s" % e)
                    mon = None
                if mon is not None:
                    break
            if mon is not None:
                g = mon.get_geometry()
                self._geom = (g.x, g.y, g.width, g.height)
            else:
                self._geom = (0, 0, scr.get_width(), scr.get_height())
            log("place: monitor %s" % (self._geom,))
            self.set_default_size(self._geom[2], self._geom[3])
            self.resize(self._geom[2], self._geom[3])
            self.move(self._geom[0], self._geom[1])
        except Exception:
            log("place failed: " + traceback.format_exc().replace(chr(10), " | "))

    def _apply_geometry(self):
        try:
            g = getattr(self, "_geom", None)
            if not g:
                return
            if self.get_allocated_width() != g[2] or self.get_allocated_height() != g[3]:
                self.resize(g[2], g[3])
                self.move(g[0], g[1])
        except Exception:
            log("apply_geometry failed: " + traceback.format_exc().replace(chr(10), " | "))

    def _on_screen_changed(self, _w, old):
        scr = self.get_screen()
        vis = scr.get_rgba_visual() if scr else None
        if vis is not None:
            self.set_visual(vis)
        self._place(scr)
        self.fullscreen()
        self.ui.invalidate("full")

    def _on_map(self, *_a):
        self._apply_geometry()
        self._focus_window()
        return False

    def _focus_window(self):
        try:
            win = self.get_window()
            if win is not None:
                win.focus(Gdk.CURRENT_TIME)
        except Exception as e:
            log("focus failed: %s" % e)
        return False

    def _on_realize(self, *_a):
        try:
            disp = self.get_display()
            self._cursor_arrow = Gdk.Cursor.new_for_display(disp, Gdk.CursorType.LEFT_PTR)
            self._cursor_hand = Gdk.Cursor.new_for_display(disp, Gdk.CursorType.HAND2)
            self._cursor_blank = Gdk.Cursor.new_for_display(disp, Gdk.CursorType.BLANK_CURSOR)
        except Exception as e:
            log("cursor setup failed: %s" % e)

    def _tick(self):
        now = time.monotonic()
        self._sync_accessible()
        self._apply_geometry()
        try:
            self._a11y.sync()
        except Exception:
            if not self._a11y_err:
                self._a11y_err = True
                log("a11y sync error: " + traceback.format_exc().replace("\n", " | "))
        if self._cursor_blank is not None and not self._blank and (now - self._last_motion) > 2.6:
            try:
                self.get_window().set_cursor(self._cursor_blank)
                self._blank = True
            except Exception as e:
                self._blank = True
                if not getattr(self, "_cursor_blank_warned", False):
                    self._cursor_blank_warned = True
                    log("cursor blank failed: %s" % e)
        rects = self.ui.dirty_rects(now)
        if rects is None:
            self.queue_draw()
        else:
            for (x, y, w, h) in rects:
                self.queue_draw_area(int(x), int(y), int(w) + 1, int(h) + 1)
        GLib.timeout_add(33 if self.ui.animating(now) else 66, self._tick)
        return False

    def _on_draw(self, _w, cr):
        W = self.get_allocated_width()
        H = self.get_allocated_height()
        try:
            self.ui.render(cr, W, H, time.monotonic())
        except Exception:
            log("draw error: " + traceback.format_exc().replace("\n", " | "))
        return False

    def _set_cursor(self, hand):
        try:
            if self._blank or self._cursor_arrow is None:
                self._blank = False
            self.get_window().set_cursor(self._cursor_hand if hand else self._cursor_arrow)
        except Exception as e:
            if not getattr(self, "_cursor_warned", False):
                self._cursor_warned = True
                log("cursor set failed: %s" % e)

    def _focus_label(self, key):
        if key == "field":
            return "password field"
        if key == "submit":
            return "sign in"
        if key == "power_restart":
            return "restart"
        if key == "power_shutdown":
            return "shut down"
        if key == "layout":
            return "keyboard layout"
        if key.startswith("user:"):
            return "user %s" % key[5:]
        return key

    def _accessible_state(self):
        ui = self.ui
        if ui.modal:
            return ("modal", ui.modal, ui.kb_focus)
        return (ui.display_name(), ui.prompt_text, ui.status_kind, ui.status_text,
                ui.auth_state, ui.kb_focus, len(ui.users))

    def _sync_accessible(self):
        state = self._accessible_state()
        if state == getattr(self, "_acc_state", None):
            return
        self._acc_state = state
        ui = self.ui
        try:
            acc = self.get_accessible()
            if ui.modal:
                label = {"restart": "Restart", "suspend": "Suspend"}.get(ui.modal, "Shut down")
                acc.set_name("LuminaOS power confirmation")
                acc.set_description("Confirm %s or cancel." % label)
            else:
                name = "LuminaOS sign-in"
                user = ui.display_name()
                if user and user != "LuminaOS":
                    name += " for %s" % user
                acc.set_name(name)
                parts = [ui.prompt_text or "Enter password"]
                if ui.status_text:
                    parts.append(ui.status_text)
                if ui.kb_focus:
                    parts.append("Selected control: %s" % self._focus_label(ui.kb_focus))
                acc.set_description(". ".join(parts))
        except Exception as e:
            if not getattr(self, "_acc_warned", False):
                self._acc_warned = True
                log("accessible update failed: %s" % e)

    def _hit_at(self, x, y):
        for key, (rx, ry, rw, rh) in reversed(list(self.ui.hit.items())):
            if rx <= x <= rx + rw and ry <= y <= ry + rh:
                return key
        return None

    def _on_motion(self, _w, ev):
        self._last_motion = time.monotonic()
        self.ui.mouse = (ev.x, ev.y)
        key = self._hit_at(ev.x, ev.y)
        if self.ui.modal:
            if key not in ("modal_cancel", "modal_ok"):
                key = None
        if key != self.ui.hover:
            self.ui.hover = key
            self.ui.invalidate("full")
        self._set_cursor(key is not None)
        return True

    def _focusables(self):
        ui = self.ui
        keys = ["field", "submit", "power_restart", "power_shutdown"]
        if len(ui.layouts) > 1:
            keys.append("layout")
        for u in ui.users:
            keys.append("user:" + u["name"])
        return keys

    def _activate(self, key):
        ui = self.ui
        if key == "submit":
            self._submit()
        elif key == "field":
            ui.kb_focus = None
            ui.focus = True
            ui.invalidate("field")
        elif key == "power_restart":
            ui.open_modal("restart")
        elif key == "power_shutdown":
            ui.open_modal("shutdown")
        elif key == "layout":
            if self.bridge is not None:
                self.bridge.cycle_layout()
        elif key.startswith("user:"):
            name = key[5:]
            for i, u in enumerate(ui.users):
                if u["name"] == name:
                    ui.select_user_index(i)
                    break
            ui.clear_status()
            ui.password = ""
            ui.dot_len = 0
            if self.bridge is not None:
                self.bridge.select_user(name)

    def _on_click(self, _w, ev):
        if ev.button != 1:
            return True
        x, y = ev.x, ev.y
        key = self._hit_at(x, y)
        ui = self.ui
        if ui.modal:
            if key == "modal_cancel":
                ui.close_modal()
            elif key == "modal_ok":
                action = ui.modal
                ui.close_modal()
                ui.press = ("modal_ok", time.monotonic())
                if self.bridge is not None:
                    self.bridge.power(action)
            elif key != "modal_card":
                ui.close_modal()
            return True
        if key is None:
            return True
        ui.press = (key, time.monotonic())
        ui.kb_focus = None
        self._activate(key)
        return True

    def _modal_activate(self, ok):
        ui = self.ui
        if not ui.modal:
            return
        if not ok:
            ui.close_modal()
            return
        action = ui.modal
        ui.close_modal()
        ui.press = ("modal_ok", time.monotonic())
        if self.bridge is not None:
            self.bridge.power(action)

    def _submit(self):
        ui = self.ui
        if ui.auth_state in ("auth", "success"):
            return
        if not ui.password:
            ui.shake_t0 = time.monotonic()
            ui.invalidate("field")
            return
        pw = ui.password
        ui.password = ""
        ui.dot_len = 0
        ui.caret_t0 = time.monotonic()
        if self.bridge is not None:
            self.bridge.respond(pw)

    def _on_key(self, _w, ev):
        ui = self.ui
        kv = ev.keyval
        st = ev.state
        if ui.modal:
            if kv == Gdk.KEY_Escape:
                ui.close_modal()
            elif kv == Gdk.KEY_Tab:
                order = ["modal_cancel", "modal_ok"]
                cur = ui.kb_focus if ui.kb_focus in order else None
                if cur is None:
                    nxt = order[0]
                else:
                    step = -1 if (st & Gdk.ModifierType.SHIFT_MASK) else 1
                    nxt = order[(order.index(cur) + step) % len(order)]
                ui.kb_focus = nxt
                ui.invalidate("full")
            elif kv in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_ISO_Enter):
                if ui.kb_focus == "modal_cancel":
                    ui.close_modal()
                else:
                    action = ui.modal
                    ui.close_modal()
                    if self.bridge is not None:
                        self.bridge.power(action)
            return True
        if kv == Gdk.KEY_Tab:
            keys = self._focusables()
            cur = ui.kb_focus
            step = -1 if (st & Gdk.ModifierType.SHIFT_MASK) else 1
            if cur in keys:
                nxt = keys[(keys.index(cur) + step) % len(keys)]
            else:
                nxt = keys[1 % len(keys)] if step > 0 else keys[-1]
            ui.kb_focus = None if nxt == "field" else nxt
            ui.invalidate("full")
            return True
        if kv in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_ISO_Enter):
            if ui.kb_focus and ui.kb_focus != "field":
                self._activate(ui.kb_focus)
            else:
                self._submit()
            return True
        if kv == Gdk.KEY_space and ui.kb_focus and ui.kb_focus != "field":
            self._activate(ui.kb_focus)
            return True
        if kv == Gdk.KEY_Escape:
            if ui.kb_focus:
                ui.kb_focus = None
                ui.invalidate("full")
            elif ui.password:
                ui.password = ""
                ui.dot_len = 0
                ui.clear_status()
                ui.invalidate("field")
            return True
        if kv == Gdk.KEY_BackSpace:
            if ui.password:
                ui.password = ui.password[:-1]
                ui.dot_len = len(ui.password)
                ui.caret_t0 = time.monotonic()
                ui.clear_status()
                ui.invalidate("field")
            return True
        if (st & Gdk.ModifierType.CONTROL_MASK) and kv in (Gdk.KEY_v, Gdk.KEY_V):
            try:
                clip = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
                txt = clip.get_text()
                if txt:
                    txt = "".join(ch for ch in txt if ch.isprintable() and ch not in "\r\n\t")
                    ui.password = (ui.password + txt)[:128]
                    ui.dot_len = len(ui.password)
                    ui.dot_t0 = time.monotonic()
                    ui.caret_t0 = time.monotonic()
                    ui.clear_status()
                    ui.invalidate("field")
            except Exception as e:
                log("clipboard paste failed: %s" % e)
            return True
        s = ev.string
        if s and len(s) == 1 and s.isprintable() and s not in "\r\n\t":
            if len(ui.password) < 128:
                ui.password += s
                ui.dot_len = len(ui.password)
                ui.dot_t0 = time.monotonic()
                ui.caret_t0 = time.monotonic()
                ui.clear_status()
                if ui.kb_focus:
                    ui.kb_focus = None
                ui.invalidate("field")
            ui.caps_on = bool(st & Gdk.ModifierType.LOCK_MASK)
            return True
        ui.caps_on = bool(st & Gdk.ModifierType.LOCK_MASK)
        return False


def _opt(args, name, default=None):
    if name in args:
        i = args.index(name)
        if i + 1 < len(args):
            return args[i + 1]
    return default


def run_shot(args):
    """Headless render to a PNG for visual checks: --shot out.png [--w --h --t --state --pw --user --multi]."""
    out = _opt(args, "--shot")
    W = int(_opt(args, "--w", "1920"))
    H = int(_opt(args, "--h", "921"))
    t = float(_opt(args, "--t", "3.0"))
    state = _opt(args, "--state", "ready")
    pw = _opt(args, "--pw", "")
    user = _opt(args, "--user", "Muhammad Furqan")
    ui = LockUI()
    users = [{"name": "furqan", "display": user, "logged_in": False, "image": ""}]
    if "--multi" in args:
        users = [
            {"name": "furqan", "display": user, "logged_in": False, "image": ""},
            {"name": "ayesha", "display": "Ayesha Khan", "logged_in": False, "image": ""},
            {"name": "guest", "display": "Guest", "logged_in": False, "image": ""},
        ]
    ui.bridge = FakeBridge(users=users, layouts=[{"name": "us", "short": "us"}])
    ui.set_users(ui.bridge.users, "furqan")
    ui.set_layouts(ui.bridge.layouts, 0)
    now = time.monotonic()
    ui.t0 = now - t
    ui.password = pw
    ui.dot_len = len(pw)
    ui.caret_t0 = now
    if state == "error":
        ui.on_auth_fail()
        ui.shake_t0 = None
        ui.status_t0 = now - 1.0
    elif state == "auth":
        ui.on_auth_start()
    elif state == "success":
        ui.on_auth_ok()
        ui.success_t0 = now - 0.05
    elif state == "modal-restart":
        ui.open_modal("restart")
        ui.modal_t0 = now - 1.0
    elif state == "modal-shutdown":
        ui.open_modal("shutdown")
        ui.modal_t0 = now - 1.0
    elif state == "caps":
        ui.caps_on = True
    elif state == "hover":
        ui.hover = _opt(args, "--hover", "power_shutdown")
    elif state == "kb":
        ui.kb_focus = _opt(args, "--kb", "submit")
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    cr = cairo.Context(surf)
    ui.render(cr, W, H, now)
    surf.write_to_png(out)
    return 0


def run_bench(args):
    W = int(_opt(args, "--w", "1920"))
    H = int(_opt(args, "--h", "921"))
    ui = LockUI()
    ui.bridge = FakeBridge()
    ui.set_users(ui.bridge.users, "furqan")
    ui.set_layouts(ui.bridge.layouts, 0)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    cr = cairo.Context(surf)
    t0 = time.monotonic()
    ui.render(cr, W, H, t0)
    t1 = time.monotonic()
    print("first frame (assets): %.1f ms" % ((t1 - t0) * 1000))
    for i in range(5):
        ui.render(cr, W, H, t1 + 2.0 + i * 0.05)
    t2 = time.monotonic()
    print("full frame: %.1f ms" % ((t2 - t1) / 5 * 1000))
    t3 = time.monotonic()
    for i in range(5):
        ui._build_bg(t1 + i * 0.5)
    t4 = time.monotonic()
    print("bg rebuild: %.1f ms" % ((t4 - t3) / 5 * 1000))
    L = ui._layout(W, H)
    for name in ("field_rect", "halo_rect", "colon_rect", "status_rect", "caret_rect"):
        x, y, w, h = L[name]
        t5 = time.monotonic()
        for i in range(10):
            cr.save()
            cr.rectangle(x, y, w, h)
            cr.clip()
            ui.render(cr, W, H, t4 + 2.0 + i * 0.066)
            cr.restore()
        t6 = time.monotonic()
        print("%-12s %.1f ms" % (name, (t6 - t5) / 10 * 1000))
    return 0


def main():
    args = sys.argv[1:]
    if "--shot" in args:
        return run_shot(args)
    if "--bench" in args:
        return run_bench(args)
    try:
        signal.signal(signal.SIGTERM, lambda *a: os._exit(0))
        signal.signal(signal.SIGINT, lambda *a: os._exit(0))
    except Exception as e:
        log("signal setup failed: %s" % e)
    try:
        ui = LockUI()
        bridge = LightDMBridge(ui)
        ui.bridge = bridge
        if not bridge.connect():
            return 2
        win = GreeterWindow(ui, bridge)
        state = {"ready": False}

        def watchdog():
            if not state["ready"]:
                log("watchdog: greeter did not become ready; exiting for fallback")
                os._exit(3)
            return False
        GLib.timeout_add_seconds(12, watchdog)

        def mark_ready():
            state["ready"] = True
            return False
        GLib.timeout_add(700, mark_ready)
        Gtk.main()
    except Exception:
        log("fatal: " + traceback.format_exc().replace("\n", " | "))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
