#!/usr/bin/env python3
"""Verify an installed LuminaOS root has no live-session leftovers.

Uses the single live-only specification in src/lib/lumina/live_policy.py.

Usage:
  tools/verify-installed-system.py [--root /]
  tools/verify-installed-system.py --root /mnt/target   # from a live ISO

Exit codes: 0 clean, 1 violations found, 2 usage error.
"""
import argparse
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_policy():
    path = os.path.join(ROOT, "src", "lib", "lumina", "live_policy.py")
    spec = importlib.util.spec_from_file_location("lumina_live_policy", path)
    if spec is None or spec.loader is None:
        raise SystemExit("verify-installed-system: policy module not found: %s" % path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    ap = argparse.ArgumentParser(description="Check an installed root for live-session leftovers")
    ap.add_argument("--root", default="/", help="Root filesystem of the installed system (default: /)")
    ap.add_argument("--json", action="store_true", help="Print JSON result")
    args = ap.parse_args()
    if not os.path.isdir(args.root):
        print("Root directory not found: %s" % args.root, file=sys.stderr)
        return 2
    policy = load_policy()
    res = policy.check_installed_root(args.root)
    if args.json:
        import json
        print(json.dumps(res, indent=1))
    else:
        if res["ok"]:
            print("Installed system check OK: no live-session leftovers in %s" % os.path.abspath(args.root))
            if res["autologin"]:
                print("  Automatic sign-in opted in for user: %s" % res["autologin"])
        else:
            print("Installed system check FAILED for %s:" % os.path.abspath(args.root))
            for v in res["violations"]:
                print("  - %s: %s" % (v["path"], v["reason"]))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
