#!/usr/bin/env bash
# Build versioned Lumina Desktop .deb packages independently of the ISO.
# Master Plan sections 4-5 and 51 stage 4: desktop-first development loop.
#
# Usage: packaging/build-packages.sh [output-dir]
# Requires Debian/Ubuntu host with dpkg-deb (and fakeroot if not root).
# No root needed when dpkg-deb supports --root-owner-group.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:-$ROOT/work/packages}"
STAGE="$ROOT/work/pkg-stage"
VERSION="${LUMINA_VERSION:-1.1.0}"
REV="$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo local)"
DEBVER="${VERSION}+${REV}"
ARCH="$(dpkg --print-architecture 2>/dev/null || echo amd64)"
MAINTAINER="LuminaOS Project <maintainer@luminaos.local>"

command -v dpkg-deb >/dev/null || { echo "ERROR: dpkg-deb is required (Debian/Ubuntu host)" >&2; exit 2; }
rm -rf "$STAGE"
mkdir -p "$OUT" "$STAGE"

copy() { # copy <src> <dst-dir>
  mkdir -p "$STAGE/$2"
  cp -a "$1" "$STAGE/$2/"
}

make_pkg() { # make_pkg <name> <depends> <section> <summary> <long-desc> [postinst]
  local name="$1" depends="$2" section="$3" summary="$4" longdesc="$5" postinst="${6:-}"
  local dir="$STAGE/$name"
  mkdir -p "$dir/DEBIAN"
  cat > "$dir/DEBIAN/control" <<EOF
Package: $name
Version: $DEBVER
Section: $section
Priority: optional
Architecture: $ARCH
Maintainer: $MAINTAINER
Depends: $depends
Description: $summary
 $longdesc
EOF
  if [ -n "$postinst" ]; then
    cp "$postinst" "$dir/DEBIAN/postinst"
    chmod 0755 "$dir/DEBIAN/postinst"
  fi
  ( cd "$dir" && find . -type f ! -path './DEBIAN/*' | sed 's|^\./||' | sort | xargs -r md5sum > DEBIAN/md5sums )
  local deb="$OUT/${name}_${DEBVER}_${ARCH}.deb"
  if ! dpkg-deb --build --root-owner-group "$dir" "$deb" >/dev/null 2>&1; then
    fakeroot dpkg-deb -b "$dir" "$deb" >/dev/null
  fi
  echo "Built: $deb"
}

# ------------------------------------------------------------------ lumina-core
CORE="$STAGE/lumina-core"
mkdir -p "$CORE/usr/share/lumina/lib/lumina" "$CORE/usr/libexec/lumina" \
         "$CORE/usr/lib/systemd/system" "$CORE/usr/lib/systemd/user" \
         "$CORE/usr/share/lumina/tools" "$CORE/usr/share/polkit-1/actions" \
         "$CORE/usr/share/polkit-1/rules.d"
cp "$ROOT"/src/lib/lumina/*.py "$CORE/usr/share/lumina/lib/lumina/"
cp -a "$ROOT/src/data" "$CORE/usr/share/lumina/"
cp "$ROOT/tools/build-manifest.py" "$ROOT/tools/calamares-add-cleanup.py" "$CORE/usr/share/lumina/tools/"
for b in lumina-pkg lumina-live-cleanup lumina-rescue lumina-ai-service; do
  install -m 755 "$ROOT/src/libexec/$b" "$CORE/usr/libexec/lumina/$b"
done
install -m 644 "$ROOT/src/libexec/lumina-auto-updates.service" \
               "$ROOT/src/libexec/lumina-auto-updates.timer" "$CORE/usr/lib/systemd/system/"
install -m 644 "$ROOT/src/libexec/lumina-ai-service.service" "$CORE/usr/lib/systemd/user/lumina-ai.service"
install -m 644 "$ROOT/system/usr/share/polkit-1/actions/org.luminaos.pkg.policy" "$CORE/usr/share/polkit-1/actions/"
install -m 644 "$ROOT/system/usr/share/polkit-1/rules.d/49-lumina.rules" "$CORE/usr/share/polkit-1/rules.d/"
make_pkg lumina-core "python3, python3-gi, python3-gi-cairo, python3-cairo, python3-psutil, python3-dbus, gir1.2-wnck-3.0, gir1.2-webkit2-4.1" \
  "utils" "LuminaOS shared platform services" \
  "Shared Python platform modules, local API, privileged package helper, privacy and recovery services."

# ------------------------------------------------------------------ lumina-shell
SHELL_DIR="$STAGE/lumina-shell"
mkdir -p "$SHELL_DIR/usr/bin" "$SHELL_DIR/usr/share/xsessions" \
         "$SHELL_DIR/etc/lightdm/lightdm.conf.d" "$SHELL_DIR/usr/libexec/lumina" \
         "$SHELL_DIR/usr/lib/systemd/system" "$SHELL_DIR/etc/udev/rules.d"
for b in lumina-shell lumina-app lumina-ctl lumina-session lumina-install lumina-terminal lumina-snapshot lumina-android; do
  install -m 755 "$ROOT/src/bin/$b" "$SHELL_DIR/usr/bin/$b"
done
install -m 644 "$ROOT/system/usr/share/xsessions/lumina.desktop" "$SHELL_DIR/usr/share/xsessions/"
install -m 644 "$ROOT/system/etc/lightdm/lightdm.conf.d/50-lumina.conf" \
               "$SHELL_DIR/etc/lightdm/lightdm.conf.d/"
install -m 644 "$ROOT/system/etc/lightdm/slick-greeter.conf" "$SHELL_DIR/etc/lightdm/"
install -m 755 "$ROOT/system/usr/libexec/lumina/lumina-autologin" \
               "$ROOT/system/usr/libexec/lumina/lumina-vbox-setup" "$SHELL_DIR/usr/libexec/lumina/"
install -m 755 "$ROOT/system/usr/libexec/lumina/lumina-greeter" \
               "$ROOT/system/usr/libexec/lumina/lumina-greeter.py" "$SHELL_DIR/usr/libexec/lumina/"
install -m 644 "$ROOT/system/usr/share/xgreeters/lumina-greeter.desktop" \
               "$SHELL_DIR/usr/share/xgreeters/"
install -m 644 "$ROOT/system/usr/share/lumina/lock/aurora-lock.jpg" \
               "$SHELL_DIR/usr/share/lumina/lock/"
install -m 755 "$ROOT/system/usr/libexec/lumina/lumina-display-setup" "$SHELL_DIR/usr/libexec/lumina/"
install -m 644 "$ROOT/system/etc/lightdm/lightdm.conf.d/50-lumina.conf" \
               "$SHELL_DIR/etc/lightdm/lightdm.conf.d/"
install -m 644 "$ROOT/system/etc/systemd/system/lumina-autologin.service" "$SHELL_DIR/usr/lib/systemd/system/"
install -m 644 "$ROOT/system/etc/udev/rules.d/99-lumina-vboxguest.rules" "$SHELL_DIR/etc/udev/rules.d/"
make_pkg lumina-shell "lumina-core (= $DEBVER), lumina-ui (= $DEBVER), xfwm4, xfce4-settings, xfconf, lightdm, light-locker, xss-lock, xdotool, xclip, maim, imagemagick, dex, dbus-x11" \
  "x11" "LuminaOS desktop shell and session" \
  "Desktop shell, dock, control centre, notifications and session integration."

# ------------------------------------------------------------------ lumina-ui
UI="$STAGE/lumina-ui"
mkdir -p "$UI/usr/share/lumina/ui"
cp "$ROOT"/src/ui/*.html "$UI/usr/share/lumina/ui/"
cp -a "$ROOT/src/ui/css" "$ROOT/src/ui/js" "$ROOT/src/ui/img" "$UI/usr/share/lumina/ui/"
make_pkg lumina-ui "papirus-icon-theme, fonts-inter, fonts-noto-color-emoji" \
  "x11" "LuminaOS shared UI framework and artwork" \
  "Design tokens, shared JavaScript/CSS components, icons, wallpapers and shell surfaces."

# ------------------------------------------------------------------ lumina-apps
APPS="$STAGE/lumina-apps"
mkdir -p "$APPS/usr/share/lumina/ui/apps" "$APPS/usr/share/applications" "$APPS/etc/xdg"
cp "$ROOT"/src/ui/apps/*.html "$APPS/usr/share/lumina/ui/apps/"
cp "$ROOT"/src/data/applications/*.desktop "$APPS/usr/share/applications/"
mkdir -p "$APPS/usr/share/lumina/data/i18n"
cp "$ROOT"/src/data/i18n/*.json "$APPS/usr/share/lumina/data/i18n/"
cp "$ROOT/system/etc/xdg/mimeapps.list" "$APPS/usr/share/applications/"
cp "$ROOT/system/etc/xdg/mimeapps.list" "$APPS/etc/xdg/"
make_pkg lumina-apps "lumina-ui (= $DEBVER), desktop-file-utils" \
  "utils" "LuminaOS built-in applications" \
  "Files, Settings, Store, Task Manager, Notepad, Calculator, Photos, Snip, Security Centre, Maintenance and Rescue."

# ------------------------------------------------------------------ lumina-live-config
LIVE="$STAGE/lumina-live-config"
mkdir -p "$LIVE/usr/lib/live/config" "$LIVE/etc/live/config.conf.d" "$LIVE/etc/calamares/modules"
install -m 755 "$ROOT/system/usr/lib/live/config/2000-lumina" "$LIVE/usr/lib/live/config/"
install -m 644 "$ROOT/system/etc/live/config.conf.d/lumina.conf" "$LIVE/etc/live/config.conf.d/"
install -m 644 "$ROOT/system/etc/calamares/modules/lumina-cleanup.conf" "$LIVE/etc/calamares/modules/"
make_pkg lumina-live-config "live-config-systemd, sudo" \
  "admin" "LuminaOS live-session-only configuration" \
  "Temporary live user, live autologin and demo helpers. This package must be purged on installed systems."

# ------------------------------------------------------------------ lumina-desktop metapackage
mkdir -p "$STAGE/lumina-desktop/DEBIAN"
cat > "$STAGE/lumina-desktop/DEBIAN/control" <<EOF
Package: lumina-desktop
Version: $DEBVER
Section: metapackages
Priority: optional
Architecture: all
Maintainer: $MAINTAINER
Depends: lumina-core (= $DEBVER), lumina-shell (= $DEBVER), lumina-ui (= $DEBVER), lumina-apps (= $DEBVER),
 libreoffice-writer, thunderbird, vlc, evince, gimp, cups, bluez, network-manager, ufw, firefox-esr
Description: LuminaOS Aurora desktop environment
 Complete, versioned desktop metapackage for LuminaOS 1.1.
EOF
cat > "$STAGE/lumina-desktop/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
update-alternatives --install /usr/bin/x-session-manager x-session-manager /usr/bin/lumina-session 90 2>/dev/null || true
update-desktop-database /usr/share/applications 2>/dev/null || true
gtk-update-icon-cache -f /usr/share/icons/hicolor 2>/dev/null || true
EOF
chmod 0755 "$STAGE/lumina-desktop/DEBIAN/postinst"
: > "$STAGE/lumina-desktop/DEBIAN/md5sums"
deb="$OUT/lumina-desktop_${DEBVER}_all.deb"
if ! dpkg-deb --build --root-owner-group "$STAGE/lumina-desktop" "$deb" >/dev/null 2>&1; then
  fakeroot dpkg-deb -b "$STAGE/lumina-desktop" "$deb" >/dev/null
fi
echo "Built: $deb"

echo "All Lumina Desktop packages built in $OUT"
