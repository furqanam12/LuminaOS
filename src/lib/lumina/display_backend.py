"""Display-independent desktop interface seam + graphics fallback ladder.

Master Plan sections 17-19:
- The desktop asks a display backend WHAT IT CAN DO and adapts or disables
  features honestly, instead of calling operations that may not exist.
- The X11 backend wraps the current Wnck/Xfwm4 implementation.  A future
  Wayland backend implements the same interface without changing upper layers.
- Five validated fallback levels describe deliberate degradation from the full
  experience to a recovery desktop.

Pure stdlib; testable with a fake shell object.
"""
from __future__ import annotations

import os
import shutil

# Ten operations documented in Master Plan section 19.1
CAPABILITIES = (
    "enumerate_windows",
    "activate_window",
    "minimize_window",
    "maximize_window",
    "move_between_workspaces",
    "capture_screen",
    "register_global_shortcuts",
    "position_panels",
    "control_focus",
    "manage_display_scaling",
)


class NotSupportedError(RuntimeError):
    pass


class DisplayBackend:
    name = "base"
    display_server = "none"

    def capabilities(self):
        return {cap: False for cap in CAPABILITIES}

    def reason(self):
        return "No display backend is available."

    def _unsupported(self, op):
        raise NotSupportedError("%s is not supported by the %s backend" % (op, self.name))


def _workspace_index(index):
    """Validate a workspace index (0-255) before passing it to the shell."""
    if isinstance(index, bool):
        raise ValueError("workspace index must be an integer between 0 and 255")
    try:
        idx = int(index)
    except (TypeError, ValueError):
        raise ValueError("workspace index must be an integer between 0 and 255")
    if idx < 0 or idx > 255:
        raise ValueError("workspace index must be an integer between 0 and 255")
    return idx


class X11Backend(DisplayBackend):
    """X11 + Xfwm4 backend delegating to the shell's Wnck operations."""

    name = "x11"
    display_server = "x11"

    def __init__(self, shell=None, env=None, tools=None):
        self.shell = shell
        self.env = env if env is not None else os.environ
        defaults = {
            "xrandr": bool(shutil.which("xrandr")),
            "xdotool": bool(shutil.which("xdotool")),
            "maim": bool(shutil.which("maim")),
            "xfconf-query": bool(shutil.which("xfconf-query")),
        }
        if isinstance(tools, dict):
            defaults.update({k: bool(v) for k, v in tools.items() if k in defaults})
        self._tools = defaults

    def _has(self, method):
        return self.shell is not None and callable(getattr(self.shell, method, None))

    def capabilities(self):
        has_display = bool(self.env.get("DISPLAY"))
        win = self._has("windows") and self._has("window_action") and has_display
        return {
            "enumerate_windows": win,
            "activate_window": win,
            "minimize_window": win,
            "maximize_window": win,
            "move_between_workspaces": win and self._has("workspaces"),
            "capture_screen": has_display and self._has("snip") and self._tools["maim"],
            "register_global_shortcuts": has_display and self._tools["xfconf-query"],
            "position_panels": has_display and self._has("layout"),
            "control_focus": win,
            "manage_display_scaling": has_display and self._tools["xrandr"],
        }

    def reason(self):
        return "X11 + Xfwm4 (Wnck) backend; compositing preserved with XRender."

    def windows(self):
        if not self.capabilities()["enumerate_windows"]:
            return []
        return self.shell.windows() or []

    def activate(self, xid):
        if not self.capabilities()["activate_window"]:
            self._unsupported("activate_window")
        return self.shell.window_action(xid, "activate")

    def minimize(self, xid):
        if not self.capabilities()["minimize_window"]:
            self._unsupported("minimize_window")
        return self.shell.window_action(xid, "minimize")

    def maximize(self, xid):
        if not self.capabilities()["maximize_window"]:
            self._unsupported("maximize_window")
        return self.shell.window_action(xid, "maximize")

    def move_to_workspace(self, xid, index):
        if not self.capabilities()["move_between_workspaces"]:
            self._unsupported("move_between_workspaces")
        idx = _workspace_index(index)
        return self.shell.window_action(xid, "ws:%d" % idx)

    def workspaces(self):
        if not self._has("workspaces"):
            return {"count": 1, "active": 0}
        return self.shell.workspaces()

    def set_workspace(self, index):
        if not self._has("set_workspace"):
            self._unsupported("move_between_workspaces")
        return self.shell.set_workspace(_workspace_index(index))

    def capture_screen(self, mode="full", delay=0.0):
        if not self.capabilities()["capture_screen"]:
            self._unsupported("capture_screen")
        return self.shell.snip(mode, delay)

    def layout_panels(self):
        if not self.capabilities()["position_panels"]:
            self._unsupported("position_panels")
        return self.shell.layout()


class WaylandBackendStub(DisplayBackend):
    """Placeholder for a future Wayland session (not implemented in 1.1)."""

    name = "wayland-stub"
    display_server = "wayland"

    def reason(self):
        return ("Wayland session is not implemented yet. X11 + Xfwm4 is the supported "
                "session; upper layers disable unsupported features instead of failing.")


def detect_backend(shell=None, env=None, tools=None):
    env = env if env is not None else os.environ
    if env.get("WAYLAND_DISPLAY") and not env.get("DISPLAY"):
        return WaylandBackendStub()
    if env.get("DISPLAY") or shell is not None:
        return X11Backend(shell, env, tools=tools)
    return WaylandBackendStub()


# ----------------------------------------------------------------- graphics fallback ladder
FALLBACK_LEVELS = {
    1: {
        "id": 1, "name": "Full experience",
        "description": "Transparency, shadows, animations and dock magnification.",
        "features": {"transparency": True, "perfShadows": True, "dockMagnify": True, "motionCap": "full"},
        "compositor": "xfwm4 --compositor=on (XRender)",
        "boot_flags": "",
    },
    2: {
        "id": 2, "name": "Balanced fallback",
        "description": "Reduced visual complexity and limited animation workload.",
        "features": {"transparency": False, "perfShadows": True, "dockMagnify": True, "motionCap": "subtle"},
        "compositor": "xfwm4 --compositor=on (XRender)",
        "boot_flags": "",
    },
    3: {
        "id": 3, "name": "Low-power",
        "description": "Solid panels, minimal motion and reduced background activity.",
        "features": {"transparency": False, "perfShadows": False, "dockMagnify": False, "motionCap": "subtle"},
        "compositor": "xfwm4 --compositor=on (XRender), low-power preset",
        "boot_flags": "",
    },
    4: {
        "id": 4, "name": "Safe graphics",
        "description": "Tested fallback rendering with minimal optional effects (nomodeset / llvmpipe).",
        "features": {"transparency": False, "perfShadows": False, "dockMagnify": False, "motionCap": "subtle"},
        "compositor": "xfwm4 --compositor=on; WebKit software rendering (LUMINA_GPU=never)",
        "boot_flags": "nomodeset",
    },
    5: {
        "id": 5, "name": "Recovery desktop",
        "description": "Essential tools only: window manager, terminal and Lumina Rescue.",
        "features": {"transparency": False, "perfShadows": False, "dockMagnify": False, "motionCap": "off"},
        "compositor": "xfwm4 without compositing (recovery session only)",
        "boot_flags": "nomodeset lumina.safe=1",
    },
}


def level_for_settings(settings=None, cmdline=None, safe_mode=None):
    """Map current configuration to the validated fallback level (1-5)."""
    settings = settings if isinstance(settings, dict) else {}
    if safe_mode is None:
        safe_mode = os.environ.get("LUMINA_SAFE_MODE") == "1"
    if safe_mode:
        return 5
    if cmdline is None:
        try:
            with open("/proc/cmdline", encoding="utf-8") as f:
                cmdline = f.read()
        except OSError:
            cmdline = ""
    if "nomodeset" in str(cmdline or ""):
        return 4
    if settings.get("performancePreset") == "low-power":
        return 3
    if settings.get("transparency") is False or settings.get("motionLevel") in ("subtle", "off"):
        return 2
    return 1


def describe(settings=None, shell=None, env=None, cmdline=None, tools=None):
    backend = detect_backend(shell, env, tools=tools)
    level = level_for_settings(settings, cmdline=cmdline)
    return {
        "ok": True,
        "backend": backend.name,
        "displayServer": backend.display_server,
        "reason": backend.reason(),
        "capabilities": backend.capabilities(),
        "fallbackLevel": level,
        "fallback": FALLBACK_LEVELS[level],
        "fallbackLevels": [FALLBACK_LEVELS[i] for i in sorted(FALLBACK_LEVELS)],
    }
