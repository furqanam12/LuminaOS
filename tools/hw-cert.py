#!/usr/bin/env python3
"""Hardware certification database CLI (Master Plan section 40).

Usage:
  tools/hw-cert.py collect                 # print auto-collected local facts
  tools/hw-cert.py list                    # show certification records
  tools/hw-cert.py validate <record.json>  # validate a 18-field record
  tools/hw-cert.py add <record.json>       # validate and add a record

Booting is not verification: 'Verified' requires recorded installation,
suspend and battery results.
"""
import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_catalog():
    path = os.path.join(ROOT, "src", "lib", "lumina", "catalog.py")
    spec = importlib.util.spec_from_file_location("lumina_catalog", path)
    if spec is None or spec.loader is None:
        raise SystemExit("hw-cert: catalog module not found: %s" % path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    cat = load_catalog()
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    cmd = sys.argv[1]
    if cmd == "collect":
        print(json.dumps(cat.collect_local_facts(), indent=1))
        return 0
    if cmd == "list":
        db = cat.load_hw_db()
        print(json.dumps(db, indent=1))
        return 0
    if cmd in ("validate", "add") and len(sys.argv) == 3:
        try:
            with open(sys.argv[2], encoding="utf-8") as f:
                rec = json.load(f)
        except (OSError, ValueError) as e:
            print("ERROR reading JSON:", e, file=sys.stderr)
            return 2
        res = cat.validate_hw_record(rec) if cmd == "validate" else cat.add_hw_record(rec)
        print(json.dumps(res, indent=1))
        return 0 if res.get("ok") else 1
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
