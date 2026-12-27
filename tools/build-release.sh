#!/usr/bin/env bash
# Build and verify a LuminaOS 1.1 release ISO on a suitable Linux host.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

VERSION="$(sed -n 's/^VERSION="\([^"]*\)".*/\1/p' build.sh | head -1)"
if [ -z "$VERSION" ]; then
  echo "ERROR: could not read VERSION from build.sh" >&2
  exit 1
fi
ISO="$ROOT/LuminaOS-${VERSION}-amd64.iso"
SUM="$ISO.sha256"
MANIFEST="$ROOT/release/build-manifest.json"
NEEDED=(sudo python3 node debootstrap mksquashfs xorriso grub-mkrescue grub-mkfont rsvg-convert convert)

echo "==> LuminaOS release build wrapper"
echo "Source: $ROOT"
echo "Version: $VERSION"

if [ "$(uname -s)" != "Linux" ]; then
  echo "ERROR: build.sh requires a Linux host or WSL 2." >&2
  exit 1
fi

missing=()
for tool in "${NEEDED[@]}"; do
  command -v "$tool" >/dev/null 2>&1 || missing+=("$tool")
done
if [ "${#missing[@]}" -gt 0 ]; then
  echo "ERROR: missing tools: ${missing[*]}" >&2
  echo "On Debian/Ubuntu:" >&2
  echo "  sudo apt-get update" >&2
  echo "  sudo apt-get install -y debootstrap squashfs-tools xorriso grub-pc-bin \\" >&2
  echo "    grub-efi-amd64-bin grub-common mtools dosfstools debian-archive-keyring \\" >&2
  echo "    librsvg2-bin imagemagick dpkg-dev rsync python3-pil fonts-inter nodejs" >&2
  exit 1
fi

available=$(df -PB1 "$ROOT" | tail -1 | awk '{print $4}')
if ! [[ "$available" =~ ^[0-9]+$ ]]; then
  echo "ERROR: could not determine free space on $ROOT" >&2
  exit 1
fi
required=$((8 * 1024 * 1024 * 1024))
if [ "$available" -lt "$required" ]; then
  echo "ERROR: at least 8 GiB free is required on $ROOT; found $((available / 1024 / 1024 / 1024)) GiB." >&2
  exit 1
fi

echo "==> Running local validation suites"
bash tools/run-tests.sh

echo "==> Building ISO"
# build.sh performs its own sudo calls; running it as the invoking user keeps
# LUMINA_GPG_KEY and the caller's gpg-agent keyring available for signing.
bash build.sh

echo "==> Verifying checksum"
[ -f "$ISO" ] || { echo "ERROR: ISO not found: $ISO" >&2; exit 1; }
[ -f "$SUM" ] || { echo "ERROR: checksum file not found: $SUM" >&2; exit 1; }
sha256sum -c "$SUM"

SIG="$ISO.asc"
if [ -n "${LUMINA_GPG_KEY:-}" ]; then
  echo "==> Verifying GPG signature"
  command -v gpg >/dev/null 2>&1 || { echo "ERROR: gpg is required to verify $SIG" >&2; exit 1; }
  [ -f "$SIG" ] || { echo "ERROR: signature file not found: $SIG" >&2; exit 1; }
  gpg --batch --verify "$SIG" "$ISO"
fi

python3 - "$ISO" "$SUM" "$VERSION" "$MANIFEST" "$SIG" <<'PY'
import datetime
import hashlib
import json
import os
import pathlib
import sys

iso, checksum, version, manifest, signature = map(pathlib.Path, sys.argv[1:6])
sha = hashlib.sha256()
with iso.open("rb") as f:
    for block in iter(lambda: f.read(1024 * 1024), b""):
        sha.update(block)
data = {
    "product": "LuminaOS",
    "version": version,
    "built_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "iso": str(iso),
    "iso_bytes": iso.stat().st_size,
    "iso_sha256": sha.hexdigest(),
    "checksum_file": str(checksum),
    "iso_gpg_signature": str(signature) if signature.is_file() else None,
    "source_tests": {
        "tools/run-tests.sh": "pass",
    },
    "guest_validation": "pending",
}
manifest.parent.mkdir(parents=True, exist_ok=True)
tmp = manifest.with_name(manifest.name + ".tmp")
try:
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, manifest)
except BaseException:
    try:
        tmp.unlink()
    except OSError:
        pass
    raise
print("Wrote " + str(manifest))
PY

echo "==> Build complete"
echo "ISO: $ISO"
echo "Checksum file: $SUM"
echo "Manifest: $MANIFEST"
echo "Next: boot the ISO and run release/RELEASE_CHECKLIST.md."
