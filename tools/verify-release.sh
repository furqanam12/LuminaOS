#!/usr/bin/env bash
# Verify a LuminaOS release artifact: checksum, manifest consistency and
# (when present) the detached GPG signature.
#
# Usage: tools/verify-release.sh path/to/LuminaOS-1.1-amd64.iso
# Exit codes: 0 verified, 1 verification failure, 2 usage/missing file.
set -euo pipefail

if [ "$#" -ne 1 ]; then
    echo "usage: $0 <LuminaOS.iso>" >&2
    exit 2
fi
ISO="$1"
[ -f "$ISO" ] || { echo "ERROR: ISO not found: $ISO" >&2; exit 2; }

fail() { echo "VERIFY FAILED: $*" >&2; exit 1; }

echo "==> SHA-256"
if [ -f "$ISO.sha256" ]; then
    ( cd "$(dirname "$ISO")" && sha256sum -c "$(basename "$ISO").sha256" ) || fail "sha256 mismatch"
else
    echo "WARN: $ISO.sha256 not found; computing digest only"
    sha256sum "$ISO"
fi

echo "==> Manifest"
MANIFEST="$ISO.manifest.json"
if [ -f "$MANIFEST" ]; then
    python3 - "$ISO" "$MANIFEST" <<'PY' || fail "manifest mismatch"
import hashlib, json, os, sys
iso, manifest = sys.argv[1], sys.argv[2]
with open(manifest, encoding="utf-8") as f:
    m = json.load(f)
if m.get("format") != "lumina-release-manifest":
    print("unexpected manifest format"); sys.exit(1)
h = hashlib.sha256()
with open(iso, "rb") as f:
    for chunk in iter(lambda: f.read(1024 * 1024), b""):
        h.update(chunk)
if h.hexdigest() != m.get("iso", {}).get("sha256"):
    print("manifest sha256 does not match ISO"); sys.exit(1)
if os.path.getsize(iso) != m.get("iso", {}).get("size"):
    print("manifest size does not match ISO"); sys.exit(1)
print("manifest OK: version %s (%s), %s packages, git %s" % (
    m.get("versionName"), m.get("codename"),
    (m.get("sbom") or {}).get("packageCount"), (m.get("gitRevision") or "unknown")[:12]))
PY
else
    echo "WARN: $MANIFEST not found (build with the current build.sh to generate it)"
fi

echo "==> Signature"
if [ "${LUMINA_REQUIRE_SIGNATURE:-0}" = "1" ]; then
    [ -f "$ISO.asc" ] || fail "no detached signature ($ISO.asc); LUMINA_REQUIRE_SIGNATURE=1 requires a signed release"
    command -v gpg >/dev/null 2>&1 || fail "gpg is required to verify $ISO.asc (LUMINA_REQUIRE_SIGNATURE=1)"
fi
if [ -f "$ISO.asc" ]; then
    if command -v gpg >/dev/null 2>&1; then
        gpg --batch --verify "$ISO.asc" "$ISO" || fail "GPG signature invalid"
        echo "signature OK"
    else
        echo "WARN: gpg is not installed; cannot verify $ISO.asc"
    fi
else
    if [ "${LUMINA_REQUIRE_SIGNATURE:-0}" = "1" ]; then
        fail "no detached signature ($ISO.asc)"
    fi
    echo "WARN: no detached signature ($ISO.asc). A checksum alone does not establish who built this artifact."
fi

echo "Release verification finished."
