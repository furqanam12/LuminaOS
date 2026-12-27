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
      and a copy of the SBOM summary.  --pool <dir> [--pool-dists <dir>]
      records the optional offline apt pool copied into the ISO: every file
      with its size and SHA-256, plus an aggregate SHA-256 over the sorted
      "<sha256>  <path>" lines (the format sha256sum prints).  When the pool
      directory is absent the manifest records {"used": false}.
"""
import argparse
import hashlib
import json
import logging
import os
import platform
import subprocess
import sys
import tempfile
import time

logger = logging.getLogger("lumina.build-manifest")


def write_json_atomic(path, data):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".manifest-", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def sha256_file(path, chunk=1024 * 1024):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def dir_manifest(entries):
    """Hash every file under the given (prefix, directory) pairs.

    Returns per-file size and SHA-256 plus an aggregate SHA-256 over the
    sorted ``<sha256>  <path>`` lines (the format sha256sum prints).
    """
    files = []
    for prefix, directory in entries:
        if not directory or not os.path.isdir(directory):
            continue
        for root, dirs, names in os.walk(directory):
            dirs.sort()
            for name in sorted(names):
                full = os.path.join(root, name)
                if not os.path.isfile(full):
                    continue
                rel = os.path.relpath(full, directory).replace(os.sep, "/")
                files.append({
                    "path": prefix + "/" + rel,
                    "size": os.path.getsize(full),
                    "sha256": sha256_file(full),
                })
    files.sort(key=lambda f: f["path"])
    digest = hashlib.sha256()
    for f in files:
        digest.update(("%s  %s\n" % (f["sha256"], f["path"])).encode("utf-8"))
    return {
        "fileCount": len(files),
        "size": sum(f["size"] for f in files),
        "sha256": digest.hexdigest(),
        "files": files,
    }


def git_revision(root="."):
    try:
        r = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"],
                           capture_output=True, text=True, timeout=5)
        if r.returncode == 0:
            return r.stdout.strip()
    except (OSError, subprocess.SubprocessError) as exc:
        logger.debug("git rev-parse failed in %s: %s", root, exc)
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
    except (OSError, subprocess.SubprocessError, ValueError) as e:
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
    write_json_atomic(args.out, data)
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
        except (OSError, ValueError) as e:
            sbom_summary = {"error": str(e)}
    pool = None
    if args.pool:
        if os.path.isdir(args.pool):
            dists = args.pool_dists or os.path.join(
                os.path.dirname(os.path.abspath(args.pool)), "dists")
            pm = dir_manifest([("pool", args.pool), ("dists", dists)])
            pool = {
                "used": True,
                "fileCount": pm["fileCount"],
                "size": pm["size"],
                "sha256": pm["sha256"],
                "files": pm["files"],
            }
        else:
            pool = {"used": False}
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
    }
    if pool is not None:
        data["pool"] = pool
    data["note"] = ("Checksums prove file consistency; verify the detached GPG signature "
                    "(.iso.asc) with the published release key to establish who built it.")
    write_json_atomic(args.out, data)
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
    s2.add_argument("--pool", default=None,
                    help="offline apt pool directory included in the ISO")
    s2.add_argument("--pool-dists", default=None,
                    help="apt repository index directory included with the pool "
                         "(default: sibling dists/ of --pool)")
    s2.set_defaults(func=cmd_iso)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
