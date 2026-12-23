#!/usr/bin/env python3
"""Tests for the QA pyramid tooling (journeys, endurance, 71-check release gate)."""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_tool(name):
    spec = importlib.util.spec_from_file_location("lumina_tool_" + name, ROOT / "tools" / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class JourneyTests(unittest.TestCase):
    def test_six_journeys_and_honest_pending(self):
        tool = load_tool("test-journeys")
        r = tool.report()
        self.assertEqual(len(r["journeys"]), 6)
        self.assertEqual([j["id"] for j in r["journeys"]], [1, 2, 3, 4, 5, 6])
        self.assertIn("runtime-pending", r["note"].lower())
        for j in r["journeys"]:
            self.assertTrue(j["pendingStepNumbers"], "Every journey has runtime/boot steps")
            self.assertEqual(j["status"], "runtime-pending")
        j4 = [j for j in r["journeys"] if j["id"] == 4][0]
        self.assertIn("Confirm accessibility preferences remain respected",
                      [s["description"] for s in j4["steps"] if s["status"] == "source-verified"])


class EnduranceTests(unittest.TestCase):
    def test_milestones_and_signals(self):
        tool = load_tool("endurance")
        self.assertEqual([m[0] for m in tool.MILESTONES], ["2h", "8h", "24h", "72h"])
        self.assertEqual(len(tool.SIGNALS), 11)
        self.assertIn("timer_duplication", tool.SIGNALS)
        self.assertIn("service_restart_frequency", tool.SIGNALS)

    def test_short_run_is_inconclusive_and_non_linux_pending(self):
        tool = load_tool("endurance")
        r = tool.analyze([], 3.0, proc_root="/nonexistent-proc")
        self.assertEqual(r["verdict"], "pending-linux-runtime")
        self.assertEqual(r["milestones"][0]["reached"], False)
        with tempfile.TemporaryDirectory() as tmp:
            fake = [{"t": i, "cpu_percent": 5.0, "memory_bytes": 100 + i,
                     "process_count": 10, "fd_count": 100, "tmp_storage_bytes": 1,
                     "log_volume_bytes": 1, "background_network_bps": 0,
                     "rendering_responsiveness": None, "application_recovery": None,
                     "timer_duplication": None, "service_restart_frequency": None}
                    for i in range(3)]
            r2 = tool.analyze(fake, 5.0, proc_root=tmp)
            self.assertEqual(r2["verdict"], "inconclusive")
            self.assertEqual(r2["summary"]["memoryGrowthBytes"], 2)
            self.assertEqual(r2["sampleCount"], 3)
            r3 = tool.analyze(fake, 8 * 3600, proc_root=tmp)
            self.assertEqual(r3["verdict"], "observed")
            self.assertEqual(r3["milestones"][1]["reached"], True)


class ReleaseGateTests(unittest.TestCase):
    def test_71_checks_in_six_groups_and_honest_pending(self):
        tool = load_tool("release-gate")
        items = tool.evaluate()
        self.assertEqual(len(items), 71)
        self.assertEqual(len(set(i["group"] for i in items)), 6)
        counts = {}
        for i in items:
            counts[i["group"]] = counts.get(i["group"], 0) + 1
        self.assertEqual(counts["A. Build and installation"], 14)
        self.assertEqual(counts["B. Security"], 12)
        self.assertEqual(counts["C. Performance"], 12)
        self.assertEqual(counts["D. Reliability"], 12)
        self.assertEqual(counts["E. Updates and maintenance"], 9)
        self.assertEqual(counts["F. User experience"], 12)
        # Boot / hardware / endurance checks must never be auto-evidenced
        pending = [i["requirement"] for i in items if i["status"] == "pending"]
        for required in ("Clean build succeeds", "BIOS boot verified", "UEFI boot verified",
                         "Physical hardware validation" if False else "Physical installation verified",
                         "Extended endurance test passed", "Battery behavior tested"):
            self.assertIn(required, pending)
        failed = [i["requirement"] for i in items if i["status"] == "failed"]
        self.assertEqual(failed, [], "All source-verifiable checks should pass")
        self.assertGreater(sum(1 for i in items if i["status"] == "evidenced"), 25)


if __name__ == "__main__":
    unittest.main(verbosity=2)
