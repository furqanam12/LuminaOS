#!/usr/bin/env python3
"""Generate a software bill of materials (SBOM) and build/release manifests.

Master Plan section 23: a checksum proves two files match; a manifest + SBOM +
signature record what was built, from which source revision, with which
dependencies.

Subcommands:
  sbom <out.json> [--root /]
      Inventory of installed dpkg packages (name, version, arch, source) and
      key host facts. Uses dpkg-query when available; otherwise records an
      honest empty inventory with a note.

  iso <iso> <out.json> --sbom <sbom.json> [--version V] [--codename C]
      Release manifest for an ISO: sha256, size, build time, git revision,
      and a copy of the SBOM summary.
"""
import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import time


def sha256_file(path, chunk=1024 * 1024):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def git_revision(root="."):
    try:
        r = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=5)
        if r.returncode == 0:
            return r.stdout.strip()
    except Exception:
        pass
    return None


def dpkg_packages():
    pkgs = []
    try:
        r = subprocess.run(
            ["dpkg-query", "-W", "-f=${Package}\\t${Version}\\t${Architecture}\\t${source:Package}\\n"],
            capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            return pkgs, "dpkg-query failed: %s" % (r.stderr.strip()[:200])
        for line in r.stdout.splitlines():
            parts = line.split("\t")
            if len(parts) >= 3 and parts[0]:
                pkgs.append({
                    "name": parts[0],
                    "version": parts[1] if len(parts) > 1 else "",
                    "architecture": parts[2] if len(parts) > 2 else "",
                    "source": parts[3] if len(parts) > 3 and parts[3] else parts[0],
                })
        pkgs.sort(key=lambda p: p["name"])
        return pkgs, None
    except FileNotFoundError:
        return pkgs, "dpkg-query is not available on this host"
    except Exception as e:
        return pkgs, str(e)[:200]


def cmd_sbom(args):
    pkgs, note = dpkg_packages()
    data = {
        "format": "lumina-sbom",
        "version": 1,
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "system": {
            "hostname": platform.node(),
            "kernel": platform.release(),
            "machine": platform.machine(),
            "os": platform.platform(),
        },
        "packageCount": len(pkgs),
        "packages": pkgs,
    }
    if note:
        data["note"] = note
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    print("SBOM written: %s (%d packages)" % (args.out, len(pkgs)))
    return 0


def cmd_iso(args):
    if not os.path.isfile(args.iso):
        print("ISO not found: %s" % args.iso, file=sys.stderr)
        return 2
    sbom_summary = None
    if args.sbom and os.path.isfile(args.sbom):
        try:
            with open(args.sbom, encoding="utf-8") as f:
                sb = json.load(f)
            sbom_summary = {
                "packageCount": sb.get("packageCount"),
                "packages": sb.get("packages", []),
                "note": sb.get("note"),
            }
        except Exception as e:
            sbom_summary = {"error": str(e)}
    data = {
        "format": "lumina-release-manifest",
        "version": 1,
        "product": "LuminaOS",
        "versionName": args.version,
        "codename": args.codename,
        "built": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "gitRevision": git_revision(args.repo),
        "iso": {
            "file": os.path.basename(args.iso),
            "size": os.path.getsize(args.iso),
            "sha256": sha256_file(args.iso),
        },
        "sbom": sbom_summary,
        "note": ("Checksums prove file consistency; verify the detached GPG signature "
                 "(.iso.asc) with the published release key to establish who built it."),
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    print("Release manifest written: %s" % args.out)
    return 0


def main():
    ap = argparse.ArgumentParser(description="LuminaOS SBOM and build manifest generator")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s1 = sub.add_parser("sbom")
    s1.add_argument("out")
    s1.set_defaults(func=cmd_sbom)
    s2 = sub.add_parser("iso")
    s2.add_argument("iso")
    s2.add_argument("out")
    s2.add_argument("--sbom", default=None)
    s2.add_argument("--version", default="1.1")
    s2.add_argument("--codename", default="Aurora")
    s2.add_argument("--repo", default=".")
    s2.set_defaults(func=cmd_iso)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
