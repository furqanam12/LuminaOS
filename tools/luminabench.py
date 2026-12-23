#!/usr/bin/env python3
"""LuminaBench CLI — run measurable benchmarks and write JSON/Markdown reports.

Examples:
  tools/luminabench.py --quick --json /tmp/bench.json --markdown /tmp/bench.md
  tools/luminabench.py --profile 1.1-low-power --full --api http://127.0.0.1:7700
  tools/luminabench.py --list
  tools/luminabench.py --template
"""
import argparse
import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_bench():
    path = os.path.join(ROOT, "src", "lib", "lumina", "luminabench.py")
    spec = importlib.util.spec_from_file_location("lumina_luminabench", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    ap = argparse.ArgumentParser(description="LuminaBench — LuminaOS benchmark suite")
    ap.add_argument("--profile", default="1.1-balanced",
                    help="Configuration: 1.0-default, 1.0-reduced, 1.1-balanced, 1.1-low-power, debian-clean-reference")
    ap.add_argument("--quick", action="store_true", help="Short run (default unless --full is given)")
    ap.add_argument("--full", action="store_true", help="Longer sampling and larger file counts")
    ap.add_argument("--duration", type=float, default=None, help="Idle sampling seconds (overrides quick/full)")
    ap.add_argument("--proc", default="/proc", help="procfs root (default /proc)")
    ap.add_argument("--workdir", default=None, help="Directory for temporary FileBench files")
    ap.add_argument("--api", default=None, help="Optional running LuminaOS API base URL for latency probes")
    ap.add_argument("--json", dest="json_out", default=None, help="Write JSON report to this path")
    ap.add_argument("--markdown", dest="md_out", default=None, help="Write Markdown report to this path")
    ap.add_argument("--list", action="store_true", help="List benchmark families and configurations")
    ap.add_argument("--template", action="store_true", help="Print the Pending report template (Master Plan 14.1)")
    args = ap.parse_args()

    bench = load_bench()
    if args.list:
        print("Benchmark families (%d):" % len(bench.FAMILIES))
        for f in bench.FAMILIES:
            print("  %-10s %-14s requires=%s — %s" % (f["id"], f["name"], f["requires"], f["measures"]))
        print("\nConfigurations (%d):" % len(bench.CONFIGURATIONS))
        for c in bench.CONFIGURATIONS.values():
            print("  %-22s %s — %s" % (c["id"], c["label"], c["description"]))
        return 0
    if args.template:
        print(bench.render_template())
        return 0

    quick = not args.full
    try:
        report = bench.run(profile=args.profile, quick=quick, proc_root=args.proc,
                           workdir=args.workdir, duration=args.duration, api_url=args.api)
    except ValueError as e:
        print("ERROR: %s" % e, file=sys.stderr)
        return 2
    md = bench.render_markdown(report)
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1)
        print("JSON report: %s" % args.json_out)
    if args.md_out:
        with open(args.md_out, "w", encoding="utf-8") as f:
            f.write(md)
        print("Markdown report: %s" % args.md_out)
    if not args.json_out and not args.md_out:
        print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
