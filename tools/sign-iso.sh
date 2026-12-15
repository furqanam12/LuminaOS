#!/usr/bin/env bash
# Create and verify a detached ASCII-armored GPG signature for a LuminaOS ISO.
# Usage: LUMINA_GPG_KEY=<key-id-or-email> tools/sign-iso.sh path/to/LuminaOS.iso
# For a passphrase-protected key, pre-load it with gpg-agent or gpg --batch
# --pinentry-mode loopback must be configured by the caller's gpg.conf/agent.
set -euo pipefail

if [ "$#" -ne 1 ]; then
    echo "usage: LUMINA_GPG_KEY=<key-id> $0 <iso>" >&2
    exit 2
fi
ISO="$1"
if [ ! -f "$ISO" ]; then
    echo "ERROR: ISO not found: $ISO" >&2
    exit 2
fi
KEY="${LUMINA_GPG_KEY:-}"
if [ -z "$KEY" ]; then
    echo "ERROR: set LUMINA_GPG_KEY to the signing key id, fingerprint or email." >&2
    exit 2
fi
if ! command -v gpg >/dev/null 2>&1; then
    echo "ERROR: gpg is required to sign the ISO." >&2
    exit 2
fi

SIG="$ISO.asc"
rm -f "$SIG"
gpg --batch --yes --local-user "$KEY" --detach-sign --armor --output "$SIG" "$ISO"
gpg --batch --verify "$SIG" "$ISO"
echo "Signed: $SIG"
