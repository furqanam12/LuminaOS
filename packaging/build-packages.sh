#!/usr/bin/env bash
# Build versioned Lumina Desktop .deb packages independently of the ISO.
# Master Plan sections 4-5 and 51 stage 4: desktop-first development loop.
#
# Usage: packaging/build-packages.sh [output-dir]
# Requires Debian/Ubuntu host with dpkg-deb (and fakeroot if dpkg-deb lacks
# --root-owner-group). No root needed when dpkg-deb supports --root-owner-group.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:-$ROOT/work/packages}"
VERSION="${LUMINA_VERSION:-$(sed -n 's/^VERSION="\([^"]*\)".*/\1/p' "$ROOT/build.sh" 2>/dev/null | head -1 || true)}"
CODENAME="${LUMINA_CODENAME:-$(sed -n 's/.*CODENAME="\([^"]*\)".*/\1/p' "$ROOT/build.sh" 2>/dev/null | head -1 || true)}"
VERSION="${VERSION:-1.1}"
CODENAME="${CODENAME:-Aurora}"
REV="$(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null || echo local)"
if [ "$REV" != "local" ] && [ -n "$(git -C "$ROOT" status --porcelain --untracked-files=no 2>/dev/null)" ]; then
  REV="${REV}.dirty"
fi
DEBVER="${VERSION}+${REV}"
ARCH="$(dpkg --print-architecture 2>/dev/null || echo amd64)"
MAINTAINER="LuminaOS Project <maintainer@luminaos.local>"
# Reproducible timestamps: clamp file mtimes to the source commit time.
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$(git -C "$ROOT" log -1 --format=%ct 2>/dev/null || echo 0)}"

command -v dpkg-deb >/dev/null || { echo "ERROR: dpkg-deb is required (Debian/Ubuntu host)" >&2; exit 2; }
if dpkg-deb --help 2>&1 | grep -- '--root-owner-group' >/dev/null; then
  DEB_BUILD=(dpkg-deb --build --root-owner-group)
elif command -v fakeroot >/dev/null 2>&1; then
  DEB_BUILD=(fakeroot dpkg-deb --build)
else
  echo "ERROR: dpkg-deb lacks --root-owner-group and fakeroot is not installed" >&2
  exit 2
fi

mkdir -p "$ROOT/work" "$OUT"
STAGE="$(mktemp -d "$ROOT/work/pkg-stage.XXXXXX")"
trap 'rm -rf "$STAGE"' EXIT

build_deb() { # build_deb <package-dir> <deb-path>
  local dir="$1" deb="$2" tmp err
  tmp="$OUT/.$(basename "$deb").tmp.deb"
  rm -f "$tmp"
  ( cd "$dir" && find . -type f ! -path './DEBIAN/*' -printf '%P\0' | LC_ALL=C sort -z | xargs -0 -r md5sum > DEBIAN/md5sums )
  if [ -d "$dir/etc" ]; then
    ( cd "$dir" && find etc -type f -printf '/%p\n' | LC_ALL=C sort > DEBIAN/conffiles )
  else
    rm -f "$dir/DEBIAN/conffiles"
  fi
  if ! err="$("${DEB_BUILD[@]}" "$dir" "$tmp" 2>&1)"; then
    rm -f "$tmp"
    if [ "${DEB_BUILD[0]}" != "fakeroot" ] && command -v fakeroot >/dev/null 2>&1; then
      if ! fakeroot dpkg-deb --build "$dir" "$tmp" >/dev/null; then
        echo "ERROR: ${DEB_BUILD[*]} failed for $dir: $err" >&2
        rm -f "$tmp"
        return 1
      fi
    else
      echo "ERROR: ${DEB_BUILD[*]} failed for $dir: $err" >&2
      return 1
    fi
  fi
  mv -f "$tmp" "$deb"
  echo "Built: $deb"
}

make_pkg() { # make_pkg <name> <depends> <section> <summary> <long-desc> [arch] [postinst] [prerm]
  local name="$1" depends="$2" section="$3" summary="$4" longdesc="$5"
  local arch="${6:-$ARCH}" postinst="${7:-}" prerm="${8:-}"
  local dir="$STAGE/$name"
  mkdir -p "$dir/DEBIAN"
  cat > "$dir/DEBIAN/control" <<EOF
Package: $name
Version: $DEBVER
Section: $section
Priority: optional
Architecture: $arch
Maintainer: $MAINTAINER
Depends: $depends
Description: $summary
 $longdesc
EOF
  if [ -n "$postinst" ]; then
    install -m 755 "$postinst" "$dir/DEBIAN/postinst"
  fi
  if [ -n "$prerm" ]; then
    install -m 755 "$prerm" "$dir/DEBIAN/prerm"
  fi
  build_deb "$dir" "$OUT/${name}_${DEBVER}_${arch}.deb"
}

# ------------------------------------------------------------------ lumina-core
CORE="$STAGE/lumina-core"
mkdir -p "$CORE/usr/share/lumina/lib/lumina" "$CORE/usr/share/lumina/data/i18n" \
         "$CORE/usr/share/lumina/data/sounds" \
         "$CORE/usr/libexec/lumina" "$CORE/usr/lib/systemd/system" \
         "$CORE/usr/lib/systemd/user" "$CORE/usr/share/lumina/tools" \
         "$CORE/usr/share/polkit-1/actions" "$CORE/usr/share/polkit-1/rules.d"
install -m 644 "$ROOT"/src/lib/lumina/*.py "$CORE/usr/share/lumina/lib/lumina/"
install -m 644 "$ROOT/src/data/store.json" "$CORE/usr/share/lumina/data/"
install -m 644 "$ROOT"/src/data/i18n/*.json "$CORE/usr/share/lumina/data/i18n/"
install -m 644 "$ROOT"/src/data/sounds/*.wav "$CORE/usr/share/lumina/data/sounds/"
install -m 755 "$ROOT/tools/build-manifest.py" "$ROOT/tools/calamares-add-cleanup.py" "$CORE/usr/share/lumina/tools/"
for b in lumina-pkg lumina-live-cleanup lumina-rescue lumina-ai-service; do
  install -m 755 "$ROOT/src/libexec/$b" "$CORE/usr/libexec/lumina/$b"
done
install -m 644 "$ROOT/src/libexec/lumina-auto-updates.service" \
               "$ROOT/src/libexec/lumina-auto-updates.timer" "$CORE/usr/lib/systemd/system/"
install -m 644 "$ROOT/src/libexec/lumina-ai-service.service" "$CORE/usr/lib/systemd/user/lumina-ai.service"
install -m 644 "$ROOT/system/usr/share/polkit-1/actions/org.luminaos.pkg.policy" "$CORE/usr/share/polkit-1/actions/"
install -m 644 "$ROOT/system/usr/share/polkit-1/rules.d/49-lumina.rules" "$CORE/usr/share/polkit-1/rules.d/"
mkdir -p "$CORE/etc/apt/apt.conf.d"
install -m 644 "$ROOT/system/etc/apt/apt.conf.d/99lumina-security" "$CORE/etc/apt/apt.conf.d/"
make_pkg lumina-core "python3, python3-gi, python3-gi-cairo, python3-cairo, python3-psutil, python3-dbus, gir1.2-wnck-3.0, gir1.2-webkit2-4.1, pkexec, xdg-utils, libglib2.0-bin, udisks2" \
  "utils" "LuminaOS shared platform services" \
  "Shared Python platform modules, local API, privileged package helper, privacy and recovery services."

# ------------------------------------------------------------------ lumina-shell
SHELL_DIR="$STAGE/lumina-shell"
mkdir -p "$SHELL_DIR/usr/bin" "$SHELL_DIR/usr/share/xsessions" \
         "$SHELL_DIR/usr/share/xgreeters" "$SHELL_DIR/usr/share/lumina/lock" \
         "$SHELL_DIR/etc/lightdm/lightdm.conf.d" "$SHELL_DIR/usr/libexec/lumina" \
         "$SHELL_DIR/usr/lib/systemd/system/lightdm.service.d" \
         "$SHELL_DIR/etc/udev/rules.d" \
         "$SHELL_DIR/etc/xdg/xfce4/xfconf/xfce-perchannel-xml" \
         "$SHELL_DIR/usr/share/X11/xkb/symbols" \
         "$SHELL_DIR/usr/share/themes/Lumina-Lock/gtk-3.0"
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
install -m 644 "$ROOT/system/etc/systemd/system/lumina-autologin.service" "$SHELL_DIR/usr/lib/systemd/system/"
install -m 644 "$ROOT/system/etc/systemd/system/lightdm.service.d/10-lumina-boot.conf" \
               "$SHELL_DIR/usr/lib/systemd/system/lightdm.service.d/"
install -m 644 "$ROOT/system/etc/udev/rules.d/99-lumina-vboxguest.rules" "$SHELL_DIR/etc/udev/rules.d/"
install -m 644 "$ROOT"/system/etc/xdg/xfce4/xfconf/xfce-perchannel-xml/*.xml \
               "$SHELL_DIR/etc/xdg/xfce4/xfconf/xfce-perchannel-xml/"
install -m 644 "$ROOT/system/usr/share/X11/xkb/symbols/ur" "$SHELL_DIR/usr/share/X11/xkb/symbols/"
install -m 644 "$ROOT/system/usr/share/themes/Lumina-Lock/gtk-3.0/gtk.css" \
               "$SHELL_DIR/usr/share/themes/Lumina-Lock/gtk-3.0/"
cat > "$STAGE/lumina-shell.postinst" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = "configure" ]; then
  update-alternatives --install /usr/bin/x-terminal-emulator x-terminal-emulator /usr/bin/lumina-terminal 100
fi
EOF
cat > "$STAGE/lumina-shell.prerm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = "remove" ] || [ "$1" = "deconfigure" ]; then
  update-alternatives --remove x-terminal-emulator /usr/bin/lumina-terminal
fi
EOF
make_pkg lumina-shell "lumina-core (= $DEBVER), lumina-ui (= $DEBVER), xfwm4, xfce4-settings, xfconf, lightdm, slick-greeter, light-locker, xss-lock, xdotool, xclip, maim, imagemagick, dex, dbus-x11, x11-xserver-utils, x11-xkb-utils, xinput, xkbset, brightnessctl, mate-polkit, xfce4-power-manager, pipewire, wireplumber, pipewire-pulse, curl" \
  "x11" "LuminaOS desktop shell and session" \
  "Desktop shell, dock, control centre, notifications and session integration." \
  "$ARCH" "$STAGE/lumina-shell.postinst" "$STAGE/lumina-shell.prerm"

# ------------------------------------------------------------------ lumina-ui
UI="$STAGE/lumina-ui"
mkdir -p "$UI/usr/share/lumina/ui" "$UI/usr/share/icons/hicolor/scalable/apps"
install -m 644 "$ROOT"/src/ui/*.html "$UI/usr/share/lumina/ui/"
cp -a "$ROOT/src/ui/css" "$ROOT/src/ui/js" "$ROOT/src/ui/img" "$UI/usr/share/lumina/ui/"
for f in "$ROOT"/src/ui/img/apps/*.svg; do
  install -m 644 "$f" "$UI/usr/share/icons/hicolor/scalable/apps/lumina-$(basename "$f")"
done
make_pkg lumina-ui "papirus-icon-theme, fonts-inter, fonts-noto-color-emoji, fonts-noto-core, gnome-themes-extra, librsvg2-common" \
  "x11" "LuminaOS shared UI framework and artwork" \
  "Design tokens, shared JavaScript/CSS components, icons, wallpapers and shell surfaces."

# ------------------------------------------------------------------ lumina-apps
APPS="$STAGE/lumina-apps"
mkdir -p "$APPS/usr/share/lumina/ui/apps" "$APPS/usr/share/applications" "$APPS/etc/xdg"
install -m 644 "$ROOT"/src/ui/apps/*.html "$APPS/usr/share/lumina/ui/apps/"
install -m 644 "$ROOT"/src/data/applications/*.desktop "$APPS/usr/share/applications/"
install -m 644 "$ROOT/system/usr/share/applications/mimeapps.list" "$APPS/usr/share/applications/"
install -m 644 "$ROOT/system/etc/xdg/mimeapps.list" "$APPS/etc/xdg/"
make_pkg lumina-apps "lumina-ui (= $DEBVER), desktop-file-utils" \
  "utils" "LuminaOS built-in applications" \
  "Files, Settings, Store, Task Manager, Notepad, Calculator, Photos, Snip, Security Centre, Maintenance and Rescue."

# ------------------------------------------------------------------ lumina-live-config
LIVE="$STAGE/lumina-live-config"
mkdir -p "$LIVE/usr/lib/live/config" "$LIVE/etc/live/config.conf.d" "$LIVE/etc/calamares/modules"
install -m 755 "$ROOT/system/usr/lib/live/config/2000-lumina" "$LIVE/usr/lib/live/config/"
install -m 644 "$ROOT/system/etc/live/config.conf.d/lumina.conf" "$LIVE/etc/live/config.conf.d/"
install -m 644 "$ROOT/system/etc/calamares/modules/lumina-cleanup.conf" "$LIVE/etc/calamares/modules/"
make_pkg lumina-live-config "live-config-systemd, sudo, lumina-core (= $DEBVER)" \
  "admin" "LuminaOS live-session-only configuration" \
  "Temporary live user, live autologin and demo helpers. This package must be purged on installed systems."

# ------------------------------------------------------------------ lumina-desktop metapackage
cat > "$STAGE/lumina-desktop.postinst" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = "configure" ]; then
  update-alternatives --install /usr/bin/x-session-manager x-session-manager /usr/bin/lumina-session 90
  update-desktop-database /usr/share/applications >/dev/null 2>&1 || true
  gtk-update-icon-cache -f /usr/share/icons/hicolor >/dev/null 2>&1 || true
fi
EOF
cat > "$STAGE/lumina-desktop.prerm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = "remove" ] || [ "$1" = "deconfigure" ]; then
  update-alternatives --remove x-session-manager /usr/bin/lumina-session
fi
EOF
make_pkg lumina-desktop "lumina-core (= $DEBVER), lumina-shell (= $DEBVER), lumina-ui (= $DEBVER), lumina-apps (= $DEBVER),
 libreoffice-writer, thunderbird, vlc, evince, gimp, cups, bluez, network-manager, ufw, firefox-esr" \
  "metapackages" "LuminaOS $CODENAME desktop environment" \
  "Complete, versioned desktop metapackage for LuminaOS $VERSION." \
  "all" "$STAGE/lumina-desktop.postinst" "$STAGE/lumina-desktop.prerm"

echo "All Lumina Desktop packages built in $OUT"
