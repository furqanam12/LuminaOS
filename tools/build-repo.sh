#!/usr/bin/env bash
# Build a signed local APT repository prototype from versioned .deb packages.
# Usage: LUMINA_REPO_GPG_KEY=<key-id> tools/build-repo.sh [packages-dir] [repo-dir]
#
# Master Plan section 23 / Assessment section 8.2: signed repository metadata,
# build manifests, dependency manifests.  Without a signing key the repository
# is explicitly marked UNSIGNED and must not be used as a trusted apt source.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PKGS="${1:-$ROOT/work/packages}"
REPO="${2:-$ROOT/work/repo}"
SUITE="${LUMINA_REPO_SUITE:-trixie}"

command -v dpkg-deb >/dev/null || { echo "ERROR: dpkg-deb is required" >&2; exit 2; }
[ -d "$PKGS" ] || { echo "ERROR: packages directory not found: $PKGS" >&2; exit 2; }
shopt -s nullglob
DEBS=("$PKGS"/*.deb)
if [ "${#DEBS[@]}" -eq 0 ]; then
  echo "ERROR: no .deb packages in $PKGS (run packaging/build-packages.sh first)" >&2
  exit 2
fi

mkdir -p "$REPO/pool/main/l/lumina" "$REPO/dists/$SUITE/main/binary-amd64"
cp -f "${DEBS[@]}" "$REPO/pool/main/l/lumina/"
if command -v dpkg-scanpackages >/dev/null 2>&1; then
  ( cd "$REPO" && dpkg-scanpackages pool/main /dev/null > "dists/$SUITE/main/binary-amd64/Packages" )
else
  # Fallback for minimal hosts without dpkg-dev: build Packages from dpkg-deb -f.
  echo "NOTE: dpkg-dev not installed; generating Packages with dpkg-deb -f fallback"
  python3 - "$REPO" "${DEBS[@]}" <<'PY' > "$REPO/dists/$SUITE/main/binary-amd64/Packages"
import hashlib, os, subprocess, sys
repo = sys.argv[1]
for deb in sys.argv[2:]:
    rel = os.path.relpath(deb, repo).replace(os.sep, "/")
    ctl = subprocess.run(["dpkg-deb", "-f", deb], capture_output=True, text=True, check=True).stdout.strip()
    data = open(deb, "rb").read()
    print(ctl)
    print("Filename: " + rel)
    print("Size: %d" % len(data))
    print("MD5sum: " + hashlib.md5(data).hexdigest())
    print("SHA256: " + hashlib.sha256(data).hexdigest())
    print()
PY
fi
gzip -9 -c "$REPO/dists/$SUITE/main/binary-amd64/Packages" > "$REPO/dists/$SUITE/main/binary-amd64/Packages.gz"

cat > "$REPO/dists/$SUITE/Release" <<EOF
Origin: LuminaOS
Label: LuminaOS
Suite: $SUITE
Codename: $SUITE
Architectures: amd64
Components: main
Description: LuminaOS versioned desktop packages
Date: $(date -u +%a,\ %d\ %b\ %Y\ %H:%M:%S\ UTC)
EOF
( cd "$REPO/dists/$SUITE" && md5sum main/binary-amd64/Packages main/binary-amd64/Packages.gz > md5sums.txt \
  && sha256sum main/binary-amd64/Packages main/binary-amd64/Packages.gz > sha256sums.txt )
{
  echo "MD5Sum:"
  sed 's/^/ /' "$REPO/dists/$SUITE/md5sums.txt"
  echo "SHA256:"
  sed 's/^/ /' "$REPO/dists/$SUITE/sha256sums.txt"
} >> "$REPO/dists/$SUITE/Release"

KEY="${LUMINA_REPO_GPG_KEY:-}"
if [ -n "$KEY" ]; then
  command -v gpg >/dev/null || { echo "ERROR: gpg is required to sign the repository" >&2; exit 2; }
  gpg --batch --yes --local-user "$KEY" --armor --detach-sign --output "$REPO/dists/$SUITE/Release.gpg" "$REPO/dists/$SUITE/Release"
  gpg --batch --yes --local-user "$KEY" --clearsign --output "$REPO/dists/$SUITE/InRelease" "$REPO/dists/$SUITE/Release"
  echo "Signed repository metadata with key $KEY"
else
  echo "WARNING: LUMINA_REPO_GPG_KEY is unset — this repository is UNSIGNED."
  echo "Do not add it to /etc/apt/sources.list.d as a trusted source; set a key and re-run."
fi

cat > "$REPO/lumina.list.example" <<EOF
# After exporting your public key to /usr/share/keyrings/lumina-archive-keyring.gpg:
deb [signed-by=/usr/share/keyrings/lumina-archive-keyring.gpg] file://$REPO $SUITE main
EOF
echo "Repository ready: $REPO (${#DEBS[@]} packages)"
