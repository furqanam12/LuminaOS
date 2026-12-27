#!/usr/bin/env python3
"""Hardware/i18n completeness checks (LUMI-51).

Covers the Urdu xkb layout (us,ur -> us,pk with the urd-phonetic symbols),
touchpad/pointer settings persisted and applied through libinput, brightness
state read back from xrandr instead of a process cache, the CPU governor
sysfs fallback, firmware packages and time sync.
"""
import ast
import json
import os
import re
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "src/lib/lumina/api.py"
TREE = ast.parse(API.read_text(encoding="utf-8"), filename=str(API))
FUNCTIONS = {"apply_saved_keyboard", "apply_brightness", "brightness_state", "_xrandr_brightness", "_apply_gamma",
             "pointer_status", "apply_pointer_settings", "apply_saved_pointer",
             "_cpu_governor", "_set_cpu_governor", "apply_saved_governor", "apply_saved_brightness",
             "_xinput_devices", "_xinput_props", "pointer_devices", "_xinput_set",
             "_urdu_layout_available", "_normalize_layout"}
SELECTED = [n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name in FUNCTIONS]


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


class HardwareTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="lumina-hw-")
        self.addCleanup(self.temp.cleanup)
        self.settings = {}
        self.calls = []
        self.which = set()
        self.xinput_list = ""
        self.xinput_props = {}
        self.xrandr_verbose = ""
        self.xrandr_rc = 0
        self.sysfs_governors = []
        ns = {
            "os": os, "re": re, "shutil": types.SimpleNamespace(
                which=lambda name: "/usr/bin/" + name if name in self.which else None),
            "glob": types.SimpleNamespace(glob=lambda pat: list(self.sysfs_governors)),
            "time": __import__("time"),
            "get_settings": lambda: dict(self.settings),
            "set_settings": lambda patch: (self.settings.update(patch), dict(self.settings))[1],
            "sh": self._sh, "sh_rc": self._sh_rc,
            "connected_outputs": lambda: ["VGA-1"],
            "_BRIGHTNESS_LAST": {"mechanism": None, "level": None},
            "DEFAULTS": {},
        }
        exec(compile(ast.Module(body=SELECTED, type_ignores=[]), str(API), "exec"), ns)
        self.api = ns
        self.api["_sysfs_backlight"] = lambda: (None, None)

    def _sh(self, cmd, timeout=10, inp=None):
        self.calls.append(list(cmd) if isinstance(cmd, (list, tuple)) else cmd)
        if isinstance(cmd, (list, tuple)):
            if cmd[:2] == ["xinput", "list"]:
                return self.xinput_list
            if cmd[:2] == ["xinput", "list-props"]:
                return self.xinput_props.get(str(cmd[2]), "")
            if cmd[0] == "xrandr" and "--verbose" in cmd:
                return self.xrandr_verbose
        return ""

    def _sh_rc(self, cmd, timeout=20, inp=None):
        self.calls.append(list(cmd) if isinstance(cmd, (list, tuple)) else cmd)
        if isinstance(cmd, (list, tuple)) and cmd[0] == "xrandr":
            return self.xrandr_rc, ("" if self.xrandr_rc == 0 else "xrandr: Need crtc to set gamma on.")
        return 0, ""

    def _set_prop_calls(self):
        return [c for c in self.calls if isinstance(c, list) and c[:2] == ["xinput", "set-prop"]]

    def test_defaults_include_pointer_and_touchpad(self):
        api = read("src/lib/lumina/api.py")
        for marker in ('"pointer": 0', '"touchpadTap": True', '"touchpadNaturalScroll": False',
                       '"touchpadDwt": True', '"touchpadScrollMethod": "twofinger"'):
            self.assertIn(marker, api)

    def test_urdu_keyboard_layout_maps_to_pk_and_persists(self):
        self.which.add("setxkbmap")
        self.api["_urdu_layout_available"] = lambda: False
        self.settings = {"keyboardLayout": "us,ur"}
        self.api["apply_saved_keyboard"]()
        self.assertIn(["setxkbmap", "-layout", "us,pk", "-option", "grp:alt_shift_toggle"], self.calls)
        self.calls.clear()
        self.settings = {"keyboardLayout": "pk"}
        self.api["apply_saved_keyboard"]()
        self.assertIn(["setxkbmap", "-layout", "pk", "-option", "grp:alt_shift_toggle"], self.calls)
        self.calls.clear()
        self.settings = {"keyboardLayout": "xx"}
        self.api["apply_saved_keyboard"]()
        self.assertEqual(self.calls, [])
        self.api["_urdu_layout_available"] = lambda: True
        self.settings = {"keyboardLayout": "us,ur"}
        self.api["apply_saved_keyboard"]()
        self.assertIn(["setxkbmap", "-layout", "us,ur", "-option", "grp:alt_shift_toggle"], self.calls)

    def test_keyboard_endpoint_accepts_urdu_layouts(self):
        api = read("src/lib/lumina/api.py")
        self.assertIn('if layout == "us,ur":', api)
        self.assertIn('return "us,ur" if _urdu_layout_available() else "us,pk"', api)
        self.assertIn('return "ur" if _urdu_layout_available() else "pk"', api)
        self.assertIn('if layout not in ("us", "us,ur", "ur", "us,pk", "pk"):', api)
        self.assertIn('"layouts": (["us", "us,ur", "ur"] if _urdu_layout_available() else ["us", "us,pk", "pk"])', api)
        self.assertIn('"urduSymbols": _urdu_layout_available()', api)

    def test_normalize_layout_uses_ur_wrapper_when_installed(self):
        self.api["_urdu_layout_available"] = lambda: True
        self.assertEqual(self.api["_normalize_layout"]("us,ur"), "us,ur")
        self.assertEqual(self.api["_normalize_layout"]("ur"), "ur")
        self.assertEqual(self.api["_normalize_layout"]("us,pk"), "us,pk")
        self.api["_urdu_layout_available"] = lambda: False
        self.assertEqual(self.api["_normalize_layout"]("us,ur"), "us,pk")
        self.assertEqual(self.api["_normalize_layout"]("ur"), "pk")
        self.assertEqual(self.api["_normalize_layout"]("us"), "us")
        self.assertEqual(self.api["_normalize_layout"]("xx"), "xx")

    def test_urdu_xkb_wrapper_and_evdev_script(self):
        wrapper = read("system/usr/share/X11/xkb/symbols/ur")
        self.assertIn('include "pk(urd-phonetic)"', wrapper)
        self.assertIn('xkb_symbols "basic"', wrapper)
        self.assertIn('name[Group1]= "Urdu (Pakistan)"', wrapper)
        script = read("tools/add-xkb-ur.py")
        self.assertIn("<name>ur</name>", script)
        self.assertIn("ET.fromstring(new_text)", script)
        build = read("build.sh")
        self.assertIn("tools/add-xkb-ur.py", build)
        self.assertIn("python3 /tmp/add-xkb-ur.py", build)
        # Run the script against a fixture evdev.xml: adds once, then idempotent.
        fixture = Path(self.temp.name) / "evdev.xml"
        fixture.write_text(
            "<xkbConfigRegistry><layoutList>\n"
            "    <layout>\n      <configItem>\n        <name>pk</name>\n"
            "        <description>Urdu (Pakistan)</description>\n      </configItem>\n"
            "      <variantList/>\n    </layout>\n"
            "    <layout>\n      <configItem>\n        <name>us</name>\n"
            "        <description>English (US)</description>\n      </configItem>\n"
            "      <variantList/>\n    </layout>\n"
            "</layoutList></xkbConfigRegistry>\n", encoding="utf-8")
        import subprocess
        import sys
        run = subprocess.run([sys.executable, str(ROOT / "tools/add-xkb-ur.py"), str(fixture)],
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        text = fixture.read_text(encoding="utf-8")
        self.assertEqual(text.count("<name>ur</name>"), 1)
        self.assertLess(text.find("<name>ur</name>"), text.find("<name>us</name>"))
        run2 = subprocess.run([sys.executable, str(ROOT / "tools/add-xkb-ur.py"), str(fixture)],
                              capture_output=True, text=True)
        self.assertEqual(run2.returncode, 0)
        self.assertIn("already", run2.stdout)
        self.assertEqual(fixture.read_text(encoding="utf-8").count("<name>ur</name>"), 1)

    def test_touchpad_status_detects_touchpad_and_mouse(self):
        self.which.add("xinput")
        self.xinput_list = (
            "⎡ Virtual core pointer                    \tid=2\t[master pointer  (3)]\n"
            "⎜   ↳ VirtualBox mouse integration        \tid=9\t[slave  pointer  (2)]\n"
            "⎜   ↳ SynPS/2 Synaptics TouchPad          \tid=14\t[slave  pointer  (2)]\n"
            "⎣ Virtual core keyboard                   \tid=3\t[master keyboard (2)]\n"
        )
        self.xinput_props = {
            "9": "libinput Accel Speed (300): 0.00\nlibinput Natural Scrolling Enabled (301): 0\n",
            "14": ("libinput Accel Speed (310): 0.00\nlibinput Tapping Enabled (311): 1\n"
                   "libinput Natural Scrolling Enabled (312): 0\n"
                   "libinput Disable While Typing Enabled (313): 1\n"
                   "libinput Scroll Method Enabled (314): 1, 0, 0\n"),
        }
        self.settings = {"pointer": 2, "touchpadTap": True, "touchpadNaturalScroll": False,
                         "touchpadDwt": True, "touchpadScrollMethod": "twofinger"}
        st = self.api["pointer_status"]()
        self.assertTrue(st["ok"])
        self.assertTrue(st["touchpad"])
        self.assertEqual(len(st["devices"]), 2)
        self.assertEqual([d["touchpad"] for d in st["devices"]], [False, True])
        self.assertEqual(st["current"]["tapping"], "1")
        self.assertEqual(st["current"]["scrollMethod"], "1, 0, 0")
        self.assertEqual(st["pointer"], 2)

    def test_apply_pointer_settings_sets_libinput_props(self):
        self.which.add("xinput")
        self.xinput_list = (
            "⎜   ↳ VirtualBox mouse integration        \tid=9\t[slave  pointer  (2)]\n"
            "⎜   ↳ SynPS/2 Synaptics TouchPad          \tid=14\t[slave  pointer  (2)]\n"
        )
        self.xinput_props = {
            "9": "libinput Accel Speed (300): 0.00\nlibinput Natural Scrolling Enabled (301): 0\n",
            "14": ("libinput Accel Speed (310): 0.00\nlibinput Tapping Enabled (311): 1\n"
                   "libinput Natural Scrolling Enabled (312): 0\n"
                   "libinput Disable While Typing Enabled (313): 1\n"
                   "libinput Scroll Method Enabled (314): 1, 0, 0\n"),
        }
        res = self.api["apply_pointer_settings"]({
            "pointer": 4, "touchpadTap": False, "touchpadNaturalScroll": True,
            "touchpadDwt": False, "touchpadScrollMethod": "edge"})
        self.assertTrue(res["ok"])
        props = self._set_prop_calls()
        flat = [" ".join(c[3:]) for c in props]
        self.assertIn("libinput Accel Speed 0.40", flat)
        self.assertIn("libinput Natural Scrolling Enabled 1", flat)
        self.assertIn("libinput Tapping Enabled 0", flat)
        self.assertIn("libinput Disable While Typing Enabled 0", flat)
        self.assertIn("libinput Scroll Method Enabled 0 1 0", flat)
        # Tap-to-click is a touchpad-only property: never sent to the mouse.
        mouse_props = [" ".join(c[3:]) for c in props if c[2] == "9"]
        self.assertNotIn("libinput Tapping Enabled 0", mouse_props)

    def test_apply_saved_pointer_uses_saved_settings(self):
        self.which.add("xinput")
        self.xinput_list = "⎜   ↳ SynPS/2 Synaptics TouchPad          \tid=14\t[slave  pointer  (2)]\n"
        self.xinput_props = {"14": "libinput Accel Speed (310): 0.00\nlibinput Tapping Enabled (311): 1\n"}
        self.settings = {"pointer": -3, "touchpadTap": False}
        self.api["apply_saved_pointer"]()
        flat = [" ".join(c[3:]) for c in self._set_prop_calls()]
        self.assertIn("libinput Accel Speed -0.30", flat)
        self.assertIn("libinput Tapping Enabled 0", flat)

    def test_apply_saved_keyboard_noop_without_setxkbmap(self):
        self.settings = {"keyboardLayout": "us,ur"}
        self.api["apply_saved_keyboard"]()
        self.assertEqual(self.calls, [])

    def test_pointer_status_without_xinput_reports_unavailable(self):
        st = self.api["pointer_status"]()
        self.assertTrue(st["ok"])
        self.assertFalse(st["available"])
        self.assertFalse(st["touchpad"])
        self.assertEqual(st["devices"], [])
        self.assertEqual(st["pointer"], 0)
        res = self.api["apply_pointer_settings"]({"pointer": 0})
        self.assertFalse(res["ok"])
        self.assertIn("xinput", res["error"])
        self.assertEqual(res["applied"], 0)

    def test_xinput_devices_parses_slave_pointers_only(self):
        self.which.add("xinput")
        self.xinput_list = (
            "⎡ Virtual core pointer                    \tid=2\t[master pointer  (3)]\n"
            "⎜   ↳ VirtualBox mouse integration        \tid=9\t[slave  pointer  (2)]\n"
            "⎜   ↳ SynPS/2 Synaptics TouchPad          \tid=14\t[slave  pointer  (2)]\n"
            "⎣ Virtual core keyboard                   \tid=3\t[master keyboard (2)]\n"
        )
        self.assertEqual(self.api["_xinput_devices"](), [
            ("9", "VirtualBox mouse integration"),
            ("14", "SynPS/2 Synaptics TouchPad"),
        ])

    def test_apply_saved_governor_uses_power_profile(self):
        self.which.add("cpupower")
        self.settings = {"performancePreset": "low-power"}
        self.api["apply_saved_governor"]()
        self.assertIn(["cpupower", "frequency-set", "-g", "powersave"], self.calls)
        self.calls.clear()
        self.settings = {"performancePreset": "balanced"}
        self.api["apply_saved_governor"]()
        self.assertIn(["cpupower", "frequency-set", "-g", "schedutil"], self.calls)

    def test_brightness_xrandr_failure_is_reported(self):
        self.which.add("xrandr")
        self.xrandr_rc = 1
        res = self.api["apply_brightness"]({"brightness": 60})
        self.assertFalse(res["ok"])
        self.assertIn("CRTC", res["error"])
        self.xrandr_rc = 0
        self.xrandr_verbose = "VGA-1 connected primary\n\tBrightness: 0.60\n"
        res = self.api["apply_brightness"]({"brightness": 60})
        self.assertTrue(res["ok"])
        self.assertEqual(res["effective"], 60)

    def test_night_light_gamma_applies_with_brightnessctl(self):
        """Night light must reach the outputs even when brightnessctl owns the backlight."""
        self.which.add("brightnessctl")
        self.which.add("xrandr")
        self.xrandr_verbose = "VGA-1 connected primary\n\tBrightness: 0.70\n"
        res = self.api["apply_brightness"]({"brightness": 70, "nightLight": True})
        self.assertTrue(res["ok"])
        self.assertTrue(res["gammaApplied"])
        self.assertIn(["xrandr", "--output", "VGA-1", "--gamma", "1.0:0.88:0.72"], self.calls)
        self.calls.clear()
        res = self.api["apply_brightness"]({"brightness": 70, "nightLight": False})
        self.assertTrue(res["ok"])
        self.assertTrue(res["gammaApplied"])
        self.assertIn(["xrandr", "--output", "VGA-1", "--gamma", "1.0:1.0:1.0"], self.calls)

    def test_brightness_state_reads_xrandr_not_cache(self):
        self.which.add("xrandr")
        self.api["_BRIGHTNESS_LAST"].update(mechanism="xrandr-software", level=100)
        self.xrandr_verbose = "VGA-1 connected primary\n\tBrightness: 0.45\n"
        st = self.api["brightness_state"]()
        self.assertEqual(st["level"], 45)
        self.assertEqual(st["mechanism"], "xrandr-software")

    def test_cpu_governor_sysfs_fallback(self):
        gov_file = Path(self.temp.name) / "scaling_governor"
        gov_file.write_text("ondemand")
        self.sysfs_governors = [str(gov_file)]
        ok, mech, gov = self.api["_set_cpu_governor"]("powersave")
        self.assertTrue(ok)
        self.assertEqual(mech, "sysfs")
        self.assertEqual(gov, "powersave")
        self.assertEqual(gov_file.read_text(), "powersave")
        self.which.add("cpupower")
        ok, mech, gov = self.api["_set_cpu_governor"]("performance")
        self.assertTrue(ok)
        self.assertEqual(mech, "cpupower")
        self.assertIn(["cpupower", "frequency-set", "-g", "performance"], self.calls)

    def test_power_profile_endpoint_reports_governor(self):
        api = read("src/lib/lumina/api.py")
        self.assertIn("_set_cpu_governor(gov)", api)
        self.assertIn('"governorApplied": gov_ok', api)
        self.assertIn('"governorMechanism": gov_mech', api)

    def test_touchpad_endpoint_and_ui(self):
        api = read("src/lib/lumina/api.py")
        self.assertIn('if p == "/api/input/touchpad":', api)
        self.assertIn('if p == "/api/input/touchpad":\n            patch = {}', api)
        self.assertIn('set_settings({"pointer": value})', api)
        settings = read("src/ui/apps/settings.html")
        for marker in ("/api/input/touchpad", "sw('tp-tap'", "sw('tp-natural'", "sw('tp-dwt'",
                       "id=\"tp-scroll\"", "tpPost({ tapToClick:", "tpPost({ naturalScroll:",
                       "tpPost({ disableWhileTyping:", "tpPost({ scrollMethod:",
                       "settings.tap_to_click", "settings.natural_scroll",
                       "settings.disable_while_typing", "settings.touchpad_scroll"):
            self.assertIn(marker, settings, "settings.html missing " + marker)

    def test_keyboard_select_shows_urdu_only(self):
        settings = read("src/ui/apps/settings.html")
        for marker in ("const kbLayouts = a =>", "const kbLabel = v =>", "const kbSelect = (id, a) =>",
                       "const kbApplied = a =>", "kbSelect('acc-kbd', a)", "kbSelect('kbl', acc)",
                       "settings.active_layout", "settings.urdu_keyboard_note",
                       "cur.includes('ur') ? (layouts.includes('us,ur') ? 'us,ur' : 'us,pk')"):
            self.assertIn(marker, settings, "settings.html missing " + marker)

    def test_touchpad_catalogue_keys_have_urdu_parity(self):
        en = json.loads(read("src/data/i18n/en.json"))
        ur = json.loads(read("src/data/i18n/ur.json"))
        keys = ("settings.tap_to_click", "settings.tap_to_click_desc", "settings.natural_scroll",
                "settings.natural_scroll_desc", "settings.disable_while_typing",
                "settings.disable_while_typing_desc", "settings.touchpad_scroll",
                "settings.touchpad_scroll_desc", "settings.scroll_twofinger", "settings.scroll_edge",
                "settings.scroll_both", "settings.no_touchpad", "settings.touchpad_detected",
                "settings.touchpad_saved", "settings.touchpad_failed")
        for key in keys:
            self.assertIn(key, en, "en.json missing " + key)
            self.assertIn(key, ur, "ur.json missing " + key)
            self.assertTrue(ur[key].strip(), "ur.json empty " + key)
        self.assertEqual(set(en), set(ur))

    def test_firmware_and_timesync_packages(self):
        pkgs = read("packages.list")
        for name in ("firmware-linux-nonfree", "firmware-misc-nonfree", "firmware-intel-graphics",
                     "firmware-intel-sound", "firmware-intel-misc", "firmware-mediatek",
                     "firmware-cirrus", "firmware-nvidia-gsp", "firmware-linux-free",
                     "iucode-tool", "systemd-timesyncd"):
            self.assertIn(name, pkgs.splitlines(), "packages.list missing " + name)
        build = read("build.sh")
        self.assertIn("systemctl enable systemd-timesyncd", build)
        issues = read("KNOWN-ISSUES.md")
        for marker in ("Hardware and firmware gaps", "firmware-qcom-soc", "systemd-timesyncd",
                       "Urdu keyboard"):
            self.assertIn(marker, issues)

    def test_lumina_session_sets_urdu_locale(self):
        session = read("src/bin/lumina-session")
        self.assertIn('"language"[[:space:]]*:[[:space:]]*"ur"', session)
        self.assertIn("export LANG=ur_PK.UTF-8", session)

    def test_compat_touchpad_row_and_audio_default_marker(self):
        compat = read("src/ui/apps/compat.html")
        self.assertIn("compat.row_touchpad", compat)
        self.assertIn("c.touchpad ? tr('compat.touchpad_ready'", compat)
        api = read("src/lib/lumina/api.py")
        self.assertIn('"touchpad": any(d["touchpad"] for d in ptr)', api)
        self.assertIn('"pointerDevices": len(ptr)', api)
        settings = read("src/ui/apps/settings.html")
        self.assertIn("settings.default_device", settings)
        en = json.loads(read("src/data/i18n/en.json"))
        ur = json.loads(read("src/data/i18n/ur.json"))
        for key in ("compat.row_touchpad", "compat.touchpad_ready", "compat.touchpad_none",
                    "settings.default_device"):
            self.assertIn(key, en)
            self.assertIn(key, ur)

    def test_startup_hooks_apply_pointer_and_governor(self):
        api = read("src/lib/lumina/api.py")
        self.assertIn("target=apply_saved_pointer", api)
        self.assertIn("target=apply_saved_governor", api)
        self.assertIn("target=apply_saved_brightness", api)

    def test_apply_saved_brightness_reapplies_saved_level(self):
        self.which.add("xrandr")
        self.settings = {"brightness": 60, "nightLight": False}
        self.xrandr_verbose = "VGA-1 connected primary\n\tBrightness: 0.60\n"
        self.api["apply_saved_brightness"]()
        self.assertIn(["xrandr", "--output", "VGA-1", "--brightness", "0.60", "--gamma", "1.0:1.0:1.0"], self.calls)

    def test_rtl_desktop_and_store_rules(self):
        desktop = read("src/ui/desktop.html")
        self.assertIn('[dir="rtl"] #widgets { right: auto; left: 24px; }', desktop)
        self.assertIn('[dir="rtl"] body.widgets-on #icons { right: 14px; left: 360px; }', desktop)
        self.assertIn('[dir="rtl"] #widgets.shift { transform: translateX(calc(-1 * var(--wg-shift, -372px))); }', desktop)
        self.assertIn('[dir="rtl"] .rail .r.on::before { left: auto; right: 0; }', read("src/ui/apps/store.html"))
        self.assertIn("toLocaleString(L.locale())", read("src/ui/apps/rescue.html"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
