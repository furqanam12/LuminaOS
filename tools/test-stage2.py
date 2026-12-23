#!/usr/bin/env python3
"""Stage 2 tests: unified lifecycle/resource policy, display backend seam and
graphics fallback ladder, LuminaBench statistics and /proc measurement."""
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "src/lib/lumina"


def load_lib(name):
    spec = importlib.util.spec_from_file_location(name, LIB / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


class LifecyclePolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lc = load_lib("lifecycle")

    def test_normal_policy_and_never_suspend_list(self):
        p = self.lc.compute_policy({}, {})
        self.assertEqual(p["state"], "normal")
        self.assertEqual(p["effectiveMotionLevel"], "full")
        self.assertTrue(p["essentialWorkAllowed"])
        self.assertTrue(p["accessibilityIndependent"])
        for item in ("document saves", "package transactions", "security updates", "backup finalisation"):
            self.assertIn(item, p["neverSuspend"])
        self.assertEqual(len(self.lc.STATES), 9)

    def test_low_power_caps_motion_without_changing_saved_choice(self):
        p = self.lc.compute_policy({"performancePreset": "low-power", "motionLevel": "full"}, {})
        self.assertIn("battery_saving", p["states"])
        self.assertEqual(p["state"], "battery_saving")
        self.assertEqual(p["savedMotionLevel"], "full")
        self.assertEqual(p["effectiveMotionLevel"], "subtle")
        self.assertEqual(p["powerMotionCap"], "subtle")
        self.assertFalse(p["thumbnails"])
        self.assertEqual(p["indexing"], "paused")
        self.assertEqual(p["backgroundPolling"], "reduced")
        self.assertTrue(p["essentialWorkAllowed"])

    def test_accessibility_motion_never_upgraded(self):
        p = self.lc.compute_policy({"performancePreset": "balanced", "motionLevel": "off"}, {})
        self.assertEqual((p["savedMotionLevel"], p["effectiveMotionLevel"]), ("off", "off"))
        p2 = self.lc.compute_policy({"motionLevel": "subtle"}, {})
        self.assertEqual(p2["effectiveMotionLevel"], "subtle")
        # legacy reduceMotion flag supported
        p3 = self.lc.compute_policy({"reduceMotion": True}, {})
        self.assertEqual(p3["savedMotionLevel"], "off")

    def test_battery_memory_thermal_presentation_locked_states(self):
        low_bat = self.lc.compute_policy({}, {"battery": {"percent": 15, "plugged": False}})
        self.assertIn("battery_saving", low_bat["states"])
        plugged = self.lc.compute_policy({}, {"battery": {"percent": 15, "plugged": True}})
        self.assertNotIn("battery_saving", plugged["states"])
        mem = self.lc.compute_policy({}, {"mem": {"percent": 93}})
        self.assertEqual(mem["state"], "memory_pressure")
        self.assertTrue(mem["releaseCaches"])
        therm = self.lc.compute_policy({}, {"temp": 85})
        self.assertEqual(therm["state"], "thermal_pressure")
        pres = self.lc.compute_policy({"focus": True}, {})
        self.assertEqual(pres["state"], "presentation")
        self.assertFalse(pres["notifications"])
        locked = self.lc.compute_policy({}, {}, locked=True)
        self.assertEqual(locked["state"], "locked")
        self.assertEqual(locked["backgroundPolling"], "paused")
        self.assertFalse(locked["notifications"])

    def test_priority_and_recovery_and_idle(self):
        both = self.lc.compute_policy({"performancePreset": "low-power"}, {}, locked=True)
        self.assertEqual(both["state"], "locked")
        self.assertIn("battery_saving", both["states"])
        rec = self.lc.compute_policy({}, {}, locked=True, safe_mode=True)
        self.assertEqual(rec["state"], "recovery")
        self.assertEqual(rec["effectiveMotionLevel"], "off")
        idle = self.lc.compute_policy({}, {}, idle_seconds=400)
        self.assertEqual(idle["state"], "idle")
        self.assertEqual(idle["indexing"], "deferred")
        self.assertEqual(idle["backgroundPolling"], "reduced")

    def test_effective_activity_table(self):
        ea = self.lc.effective_activity
        self.assertEqual(ea("calculator", "visible")["mode"], "normal")
        self.assertEqual(ea("calculator", "minimized")["mode"], "idle")
        self.assertEqual(ea("calculator", "visible", session_locked=True)["mode"], "idle")
        self.assertEqual(ea("taskmgr", "minimized")["mode"], "stop_monitoring")
        self.assertEqual(ea("taskmgr", "visible", session_locked=True)["mode"], "stop_unnecessary_monitoring")
        self.assertEqual(ea("photos", "minimized")["mode"], "pause_slideshow")
        self.assertEqual(ea("photos", "visible", session_locked=True)["mode"], "pause")
        self.assertEqual(ea("media", "minimized")["mode"], "continue_playback_if_requested")
        self.assertEqual(ea("media", "visible", session_locked=True)["mode"], "continue_per_policy")
        self.assertEqual(ea("store", "minimized")["mode"], "continue_active_transactions")
        self.assertEqual(ea("store", "visible", session_locked=True)["mode"], "preserve_active_transactions")
        self.assertEqual(ea("notepad", "minimized")["mode"], "preserve_drafts")
        self.assertEqual(ea("notepad", "visible", session_locked=True)["mode"], "preserve_drafts")
        self.assertEqual(ea("wallpaper", "minimized")["mode"], "not_applicable")
        self.assertEqual(ea("wallpaper", "visible", session_locked=True)["mode"], "reduce_nonessential_work")
        # Occluded / hidden / document hidden behave as not visibly active
        self.assertEqual(ea("taskmgr", "occluded")["mode"], "stop_monitoring")
        self.assertEqual(ea("photos", "visible", doc_visible=False)["mode"], "pause_slideshow")
        self.assertEqual(ea("unknown-app", "minimized")["mode"], "idle")
        # Suspend preparation / recovery preserve essential app work
        self.assertEqual(ea("notepad", "visible", policy_state="suspend_preparation")["mode"], "preserve_drafts")
        self.assertEqual(ea("store", "visible", policy_state="recovery")["mode"], "preserve_active_transactions")


class FakeShell:
    def __init__(self, omit=()):
        self.calls = []
        for name in ("windows", "window_action", "workspaces", "set_workspace", "snip", "layout"):
            if name in omit:
                continue
            setattr(self, name, self._make(name))

    def _make(self, name):
        def fn(*a):
            self.calls.append((name, a))
            if name == "windows":
                return [{"id": 1, "title": "Files"}]
            if name == "workspaces":
                return {"count": 4, "active": 0}
            if name == "snip":
                return {"ok": True, "path": "/tmp/shot.png"}
            return True
        return fn


class DisplayBackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = load_lib("display_backend")

    def test_x11_backend_capabilities_and_dispatch(self):
        shell = FakeShell()
        tools = {"xrandr": True, "xdotool": True, "maim": True, "xfconf-query": True}
        b = self.db.X11Backend(shell, env={"DISPLAY": ":0"}, tools=tools)
        caps = b.capabilities()
        for cap in self.db.CAPABILITIES:
            self.assertTrue(caps[cap], cap)
        self.assertEqual(b.windows(), [{"id": 1, "title": "Files"}])
        self.assertTrue(b.activate(1))
        self.assertTrue(b.minimize(1))
        self.assertTrue(b.maximize(1))
        self.assertTrue(b.move_to_workspace(1, 2))
        self.assertEqual(shell.calls[-1], ("window_action", (1, "ws:2")))
        self.assertEqual(b.workspaces()["count"], 4)
        self.assertEqual(b.capture_screen()["path"], "/tmp/shot.png")

    def test_missing_capability_disables_feature_honestly(self):
        b = self.db.X11Backend(FakeShell(omit=("snip", "window_action")), env={"DISPLAY": ":0"},
                               tools={"xrandr": True, "xfconf-query": True, "maim": False})
        caps = b.capabilities()
        self.assertFalse(caps["capture_screen"])
        self.assertFalse(caps["activate_window"])
        self.assertTrue(caps["position_panels"])
        with self.assertRaises(self.db.NotSupportedError):
            b.capture_screen()
        with self.assertRaises(self.db.NotSupportedError):
            b.activate(1)

    def test_wayland_stub_reports_all_false_with_reason(self):
        b = self.db.detect_backend(None, env={"WAYLAND_DISPLAY": "wayland-0"})
        self.assertEqual(b.name, "wayland-stub")
        self.assertFalse(any(b.capabilities().values()))
        self.assertIn("Wayland", b.reason())

    def test_fallback_ladder_levels(self):
        self.assertEqual(len(self.db.FALLBACK_LEVELS), 5)
        lf = self.db.level_for_settings
        self.assertEqual(lf({}, cmdline="quiet splash"), 1)
        self.assertEqual(lf({"transparency": False}, cmdline=""), 2)
        self.assertEqual(lf({"performancePreset": "low-power"}, cmdline=""), 3)
        self.assertEqual(lf({}, cmdline="quiet nomodeset"), 4)
        self.assertEqual(lf({}, cmdline="", safe_mode=True), 5)
        for lvl in (1, 2, 3, 4, 5):
            d = self.db.FALLBACK_LEVELS[lvl]
            self.assertEqual(d["id"], lvl)
            self.assertIn("features", d)

    def test_describe_includes_backend_caps_and_level(self):
        shell = FakeShell()
        tools = {"xrandr": True, "xdotool": True, "maim": True, "xfconf-query": True}
        d = self.db.describe({"performancePreset": "low-power"}, shell=shell, env={"DISPLAY": ":0"},
                             cmdline="", tools=tools)
        self.assertEqual(d["backend"], "x11")
        self.assertEqual(d["fallbackLevel"], 3)
        self.assertTrue(d["capabilities"]["enumerate_windows"])
        self.assertEqual(len(d["fallbackLevels"]), 5)


class LuminaBenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lb = load_lib("luminabench")

    def test_thirteen_families_and_five_configurations(self):
        self.assertEqual(len(self.lb.FAMILIES), 13)
        self.assertEqual({f["name"] for f in self.lb.FAMILIES},
                         {"BootBench", "LoginBench", "IdleBench", "MemoryBench", "LaunchBench",
                          "FrameBench", "FileBench", "SearchBench", "BatteryBench", "SuspendBench",
                          "StoreBench", "StabilityBench", "RecoveryBench"})
        self.assertEqual(set(self.lb.CONFIGURATIONS),
                         {"1.0-default", "1.0-reduced", "1.1-balanced", "1.1-low-power", "debian-clean-reference"})

    def test_statistics_and_inconclusive_rule(self):
        s = self.lb.summarize([10, 12, 11, 13, 12])
        self.assertEqual(s["n"], 5)
        self.assertEqual(s["median"], 12.0)
        self.assertIsNone(self.lb.summarize([]))
        # Overlapping spread -> inconclusive
        a = [10, 14, 11, 15, 12]
        b = [12, 16, 13, 17, 14]
        cmp = self.lb.compare(a, b)
        self.assertEqual(cmp["verdict"], "inconclusive")
        # Clear difference -> verdict
        clear = self.lb.compare([10, 10, 10, 10], [30, 30, 30, 30])
        self.assertEqual(clear["verdict"], "a_better")   # a lower = a better when lower is better
        clear2 = self.lb.compare([30, 30, 30, 30], [10, 10, 10, 10])
        self.assertEqual(clear2["verdict"], "b_better")  # b lower = b better
        self.assertEqual(self.lb.compare([], [1])["verdict"], "pending")

    def test_proc_parsers(self):
        stat = ("cpu  100 0 50 800 50 0 0 0 0 0\n"
                "cpu0 50 0 25 400 25 0 0 0 0 0\n"
                "cpu1 50 0 25 400 25 0 0 0 0 0\n")
        p = self.lb.parse_proc_stat(stat)
        self.assertEqual(p["cpu"]["user"], 100.0)
        self.assertEqual(len(p["cpus"]), 2)
        cur = p["cpu"]
        nxt = {"user": 130.0, "nice": 0.0, "system": 50.0, "idle": 870.0, "iowait": 50.0,
               "irq": 0.0, "softirq": 0.0, "steal": 0.0}
        self.assertIsNone(self.lb.cpu_busy_percent(None, cur))
        # delta: busy 30, total 100 -> 30%
        self.assertEqual(self.lb.cpu_busy_percent(cur, nxt), 30.0)
        self.assertIsNone(self.lb.cpu_busy_percent(cur, cur))
        # counter reset -> None
        self.assertIsNone(self.lb.cpu_busy_percent(nxt, cur))
        # iowait counted as idle; guest fields ignored
        prev = {"user": 0, "nice": 0, "system": 0, "idle": 0, "iowait": 0, "irq": 0, "softirq": 0, "steal": 0,
                "guest": 0, "guest_nice": 0}
        now = dict(prev, user=20, system=10, idle=40, iowait=30, guest=999, guest_nice=999)
        self.assertEqual(self.lb.cpu_busy_percent(prev, now), 30.0)

        mem = self.lb.parse_proc_meminfo("MemTotal:       16384000 kB\nMemAvailable:    8192000 kB\nHugePages_Total: 0\n")
        self.assertEqual(mem["MemTotal"], 16384000 * 1024)
        self.assertEqual(mem["MemAvailable"], 8192000 * 1024)
        disk = self.lb.parse_proc_diskstats("   8       0 sda 100 0 2048 0 50 0 4096 0 0 0 0 0 0 0 0 0 0\n")
        self.assertEqual(disk, {"readBytes": 2048 * 512, "writeBytes": 4096 * 512})
        net = self.lb.parse_proc_net_dev("Inter-|   Receive\n face |bytes packets errs drop fifo frame compressed multicast|bytes packets errs drop fifo colls carrier compressed\n"
                                         "    lo: 999999 1 0 0 0 0 0 0 999999 1 0 0 0 0 0 0\n"
                                         "  eth0: 1000 10 0 0 0 0 0 0 2000 20 0 0 0 0 0 0\n")
        self.assertEqual(net, {"rxBytes": 1000, "txBytes": 2000})
        roll = self.lb.parse_smaps_rollup("Rss:   1000 kB\nPss:    500 kB\nPss_Anon: 400 kB\n")
        self.assertEqual(roll["Pss"], 500 * 1024)
        self.assertEqual(self.lb.parse_smaps_rollup("garbage\n")["Pss"] if "Pss" in self.lb.parse_smaps_rollup("garbage\n") else None, None)

    def test_wallpaper_arithmetic_matches_master_plan(self):
        table = {x["resolution"]: x["mib"] for x in self.lb.wallpaper_buffers_mib()}
        self.assertEqual(table["1920x1080"], 7.9)
        self.assertEqual(table["1366x768"], 4.0)
        self.assertEqual(table["3840x2160"], 31.6)

    def _fake_proc(self, root):
        os.makedirs(os.path.join(root, "net"), exist_ok=True)
        state = {"tick": 0, "user": 100, "idle": 800}

        def write_stat():
            with open(os.path.join(root, "stat"), "w") as f:
                f.write("cpu  %d 0 50 %d 50 0 0 0 0 0\ncpu0 %d 0 50 %d 50 0 0 0 0 0\n" % (
                    state["user"], state["idle"], state["user"], state["idle"]))

        write_stat()
        with open(os.path.join(root, "meminfo"), "w") as f:
            f.write("MemTotal: 16000000 kB\nMemAvailable: 8000000 kB\n")
        with open(os.path.join(root, "diskstats"), "w") as f:
            f.write("8 0 sda 100 0 2048 0 50 0 4096 0 0 0 0 0 0 0 0 0 0\n")
        with open(os.path.join(root, "net", "dev"), "w") as f:
            f.write("eth0: 1000 10 0 0 0 0 0 0 2000 20 0 0 0 0 0 0\n")
        with open(os.path.join(root, "cpuinfo"), "w") as f:
            f.write("processor\t: 0\nmodel name\t: Test CPU\nprocessor\t: 1\nmodel name\t: Test CPU\n")
        return state, write_stat

    def test_sample_idle_and_run_with_fake_proc(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = os.path.join(tmp, "proc")
            state, write_stat = self._fake_proc(proc)
            now = [0.0]

            def clock():
                return now[0]

            def fake_sleep(dt):
                now[0] += dt
                state["user"] += 30
                state["idle"] += 70
                write_stat()

            samples = self.lb.sample_idle(proc_root=proc, duration=1.0, interval=0.5, sleep=fake_sleep, clock=clock)
            self.assertGreaterEqual(len(samples), 2)
            self.assertIsNone(samples[0]["cpu"])          # first sample unknown
            self.assertEqual(samples[1]["cpu"], 30.0)     # busy delta 30 / total 100
            self.assertEqual(samples[1]["memPercent"], 50.0)
            self.assertEqual(samples[1]["diskWriteBps"], 0)

            now[0] = 0.0
            state.update(tick=0, user=100, idle=800)
            write_stat()
            report = self.lb.run(profile="1.1-balanced", quick=True, proc_root=proc, duration=1.0,
                                 sleep=fake_sleep, clock=clock)
            self.assertEqual(report["format"], "luminabench")
            self.assertEqual(report["benchmarks"]["idle"]["status"], "measured")
            self.assertEqual(report["benchmarks"]["idle"]["metrics"]["cpuMedianPercent"], 30.0)
            self.assertEqual(report["benchmarks"]["memory"]["status"], "measured")
            self.assertEqual(report["benchmarks"]["memory"]["metrics"]["usedPercent"], 50.0)
            self.assertEqual(report["benchmarks"]["file"]["status"], "measured")
            self.assertEqual(report["benchmarks"]["boot"]["status"], "pending")
            self.assertEqual(report["benchmarks"]["battery"]["status"], "pending")
            self.assertEqual(report["machine"]["cpuModel"], "Test CPU")
            self.assertEqual(report["machine"]["cores"], 2)
            md = self.lb.render_markdown(report)
            self.assertIn("IdleBench", md)
            self.assertIn("Pending —", md)
            self.assertIn("measured", md)

    def test_template_has_pending_cells_for_all_configs(self):
        t = self.lb.render_template()
        self.assertIn("1.0 Default", t)
        self.assertIn("1.1 Low-power", t)
        self.assertEqual(t.count("Pending"), 13 * 4)
        self.assertIn("Idle CPU median", t)


if __name__ == "__main__":
    unittest.main(verbosity=2)
