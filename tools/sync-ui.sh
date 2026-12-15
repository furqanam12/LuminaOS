#!/bin/sh
# Apply the UI + shell from this source tree to a running LuminaOS system.
# Normal installs serve /usr/share/lumina/ui, so editing the source alone
# changes nothing until it is copied there -- this is that copy.
#
#   sh tools/sync-ui.sh            # copy + restart the next session
#   LUMINA_ROOT=/usr/share/lumina sh tools/sync-ui.sh
set -e
SRC=$(cd "$(dirname "$0")/.." && pwd)/src
DEST=${LUMINA_ROOT:-/usr/share/lumina}
SUDO=${SUDO:-sudo}

[ -d "$SRC/ui" ] || { echo "no $SRC/ui - run this from the source tree" >&2; exit 1; }
$SUDO mkdir -p "$DEST/ui" "$DEST/lib" "$DEST/data"
$SUDO rsync -a --delete --exclude __pycache__ "$SRC/ui/" "$DEST/ui/"
$SUDO rsync -a --exclude __pycache__ "$SRC/lib/" "$DEST/lib/"
$SUDO rsync -a --exclude __pycache__ "$SRC/data/" "$DEST/data/"
for b in lumina-shell lumina-app lumina-ctl lumina-session lumina-install lumina-terminal; do
  [ -f "$SRC/bin/$b" ] && $SUDO install -m 0755 "$SRC/bin/$b" "/usr/bin/$b"
done
$SUDO python3 -m compileall -q "$DEST/lib" >/dev/null 2>&1 || true
echo "synced $SRC -> $DEST"
echo "log out and back in (or: pkill lumina-shell; pkill lumina-app) to load it"