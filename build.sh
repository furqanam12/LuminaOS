#!/usr/bin/env bash
# =====================================================================
#  LuminaOS build script  ->  LuminaOS-<ver>-amd64.iso
#  Debian 13 (trixie) live system + the Lumina shell (WebKitGTK + xfwm4)
#  Run on Debian/Ubuntu x86_64 with sudo and ~8 GB free disk.
#  Re-uses an existing chroot at work/chroot if present (fast rebuilds).
#  Run with --help for usage and environment variables.
# =====================================================================
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage: bash build.sh [--help]

Build LuminaOS-<version>-amd64.iso on a Debian/Ubuntu x86_64 host.
The script calls sudo itself; run it as your normal user.

Environment:
  ORCHARDOS_POOL   Optional offline apt pool directory copied into the ISO
                   (default: ../orchardos/work/iso/pool). Its sibling dists/
                   directory is copied alongside it. When present, the
                   installer can install packages from the ISO medium and the
                   release manifest records the pool's file list and SHA-256
                   checksum. When absent, the installer fetches packages
                   online during installation.
  LUMINA_GPG_KEY   GPG key id/email used to sign the ISO (.iso.asc).
  INSTALL_OLLAMA   Set to 1 to install the optional local Ollama runtime.

Options:
  -h, --help       Show this help and exit.
USAGE
}

case "${1:-}" in
  -h|--help) usage; exit 0 ;;
  "") ;;
  *) echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
esac

VERSION="1.1"; CODENAME="Aurora"
HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="$HERE/work"; CH="$WORK/chroot"; ISO="$WORK/iso"
OUT="$HERE/LuminaOS-$VERSION-amd64.iso"
MIRROR="http://deb.debian.org/debian"
SRC="$HERE/src"; SYS="$HERE/system"; BRAND="$HERE/build/brand"

# Optional offline apt pool for the installer. The default is the legacy
# OrchardOS build tree next to this checkout; ORCHARDOS_POOL overrides it.
# The pool directory and its sibling dists/ index are copied into the ISO
# when present; without them the installer fetches packages online.
stage_offline_pool() {
  local src="${ORCHARDOS_POOL:-$HERE/../orchardos/work/iso/pool}"
  local dists
  dists="$(dirname "$src")/dists"
  if [ -d "$ISO/pool" ] && [ -d "$ISO/dists" ]; then
    echo "==> Offline package pool: reusing existing $ISO/pool and $ISO/dists (installer installs packages from the ISO medium)"
  elif [ -d "$ISO/pool" ]; then
    echo "==> Offline package pool: reusing existing $ISO/pool, but $ISO/dists is missing." >&2
    echo "    The installer will fetch packages online during installation."
  elif [ -d "$src" ] && [ -d "$dists" ]; then
    cp -r "$src" "$dists" "$ISO/"
    echo "==> Offline package pool: copied $src and $dists into $ISO (installer installs packages from the ISO medium)"
  elif [ -d "$src" ]; then
    echo "==> Offline package pool: $src has no sibling dists/ directory ($dists); skipping the pool." >&2
    echo "    The installer will fetch packages online during installation."
  else
    echo "==> Offline package pool: not found at $src (set ORCHARDOS_POOL to use one)."
    echo "    The installer will fetch packages online during installation."
  fi
}

echo "==> Host tools"
need=(debootstrap mksquashfs xorriso grub-mkrescue grub-mkfont rsvg-convert convert python3)
for t in "${need[@]}"; do command -v "$t" >/dev/null || MISSING=1; done
if [ -n "${MISSING:-}" ]; then
  sudo apt-get update -qq
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq debootstrap squashfs-tools xorriso grub-pc-bin \
    grub-efi-amd64-bin grub-common mtools dosfstools debian-archive-keyring librsvg2-bin imagemagick dpkg-dev \
    rsync python3-pil fonts-inter
fi

echo "==> Generating artwork (icons, window theme, boot branding)"
python3 "$HERE/tools/gen-icons.py" >/dev/null
python3 "$HERE/tools/gen-xfwm.py" "$HERE/build/themes" >/dev/null
bash "$HERE/tools/gen-brand.sh" >/dev/null 2>&1

mkdir -p "$WORK"
if [ ! -x "$CH/bin/bash" ]; then
  echo "==> Bootstrapping Debian 13 (trixie)"
  sudo debootstrap --arch=amd64 --variant=minbase \
    --keyring=/usr/share/keyrings/debian-archive-keyring.gpg trixie "$CH" "$MIRROR"
fi
sudo tee "$CH/etc/apt/sources.list" >/dev/null <<SRCS
deb $MIRROR trixie main contrib non-free non-free-firmware
deb $MIRROR trixie-updates main contrib non-free non-free-firmware
deb http://security.debian.org/debian-security trixie-security main contrib non-free non-free-firmware
# Android (Waydroid) is packaged in Debian trixie-backports; default pin 100
# keeps it out of normal upgrades unless a package is requested from there.
deb $MIRROR trixie-backports main contrib non-free non-free-firmware
SRCS
echo luminaos | sudo tee "$CH/etc/hostname" >/dev/null
mnt(){ for d in dev dev/pts proc sys run; do mountpoint -q "$CH/$d" || sudo mount --bind "/$d" "$CH/$d"; done; }
umnt(){ for d in run sys proc dev/pts dev; do sudo umount -l "$CH/$d" 2>/dev/null || true; done; }
trap umnt EXIT
mnt
sudo rm -f "$CH/etc/resolv.conf"; sudo cp -L /etc/resolv.conf "$CH/etc/resolv.conf"
sudo mkdir -p "$CH/etc/network"

echo "==> Base system + Lumina runtime packages"
BASE="linux-image-amd64 live-boot live-config live-config-systemd user-setup systemd-sysv sudo locales console-setup
 keyboard-configuration dbus-x11 polkitd xserver-xorg-core xserver-xorg-input-all xserver-xorg-video-vmware
 xserver-xorg-video-fbdev xserver-xorg-video-vesa xinit grub-pc-bin grub-efi-amd64-bin grub-common grub2-common
 efibootmgr zenity network-manager-gnome"
sudo chroot "$CH" bash -c "echo 'locales locales/default_environment_locale select en_US.UTF-8' | debconf-set-selections
  echo 'locales locales/locales_to_be_generated multiselect en_US.UTF-8 UTF-8' | debconf-set-selections"
sudo chroot "$CH" apt-get update -qq
# Android (Waydroid) ships in Debian trixie-backports, not trixie main.
# Install it separately with -t trixie-backports so the rest of packages.list
# keeps its trixie versions (backports has a default pin of 100).
BACKPORTS_PKGS="waydroid"
MAIN_PKGS="$(grep -v '^#' "$HERE/packages.list" | grep -vxF "$(printf '%s\n' $BACKPORTS_PKGS)" | tr '\n' ' ')"
sudo chroot "$CH" env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends \
  $BASE $MAIN_PKGS
sudo chroot "$CH" env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends \
  -t trixie-backports $BACKPORTS_PKGS

echo "==> Removing leftovers from older desktop builds (if the chroot was re-used)"
sudo chroot "$CH" env DEBIAN_FRONTEND=noninteractive apt-get purge -y -qq plank rofi xfce4-panel xfdesktop4 \
  xfce4-whiskermenu-plugin xfce4-appmenu-plugin appmenu-gtk3-module appmenu-registrar xfce4-pulseaudio-plugin \
  xfce4-notifyd mugshot thunar thunar-volman thunar-archive-plugin xfce4-appfinder mousepad ristretto \
  xfce4-screenshooter xfce4-taskmanager gnome-calculator tumbler xfce4-session 2>/dev/null || true
sudo chroot "$CH" env DEBIAN_FRONTEND=noninteractive apt-get autoremove -y -qq --purge || true
sudo rm -rf "$CH"/usr/local/bin/orchard-* "$CH"/etc/xdg/autostart/orchard-* "$CH"/usr/local/share/applications/* \
  "$CH"/usr/share/orchardos "$CH"/usr/share/plank "$CH"/usr/share/themes/WhiteSur* "$CH"/usr/share/icons/WhiteSur* \
  "$CH"/etc/lightdm/lightdm.conf.d/50-orchardos.conf "$CH"/etc/live/config.conf.d/orchardos.conf \
  "$CH"/etc/xdg/xfce4/panel "$CH"/etc/xdg/xfce4/whiskermenu "$CH"/usr/share/backgrounds/orchardos \
  "$CH"/etc/default/grub.d/orchardos.cfg "$CH"/etc/calamares/branding/debian/orchard-*
sudo chroot "$CH" sh -c 'dpkg-divert --list | grep -q xfce-x.svg && rm -f /usr/share/backgrounds/xfce/xfce-x.svg && dpkg-divert --quiet --local --rename --remove /usr/share/backgrounds/xfce/xfce-x.svg' || true

echo "==> Installing Lumina shell, apps and system config"
L="$CH/usr/share/lumina"
sudo rm -rf "$L"; sudo mkdir -p "$L" "$CH/usr/libexec/lumina"
sudo rsync -a --exclude __pycache__ "$SRC/ui" "$SRC/lib" "$SRC/data" "$L/"
# Offline user documentation (English + Urdu) and localization catalogues
sudo mkdir -p "$CH/usr/share/doc/lumina-os"
sudo install -m 644 "$HERE/docs/USER-GUIDE.md" "$HERE/docs/USER-GUIDE-UR.md" \
  "$HERE/AI_ASSISTANT_README.md" "$HERE/AI_QUICKSTART.md" "$CH/usr/share/doc/lumina-os/"
# Sample files so the bundled apps can be tried offline (live and installed users)
sudo mkdir -p "$CH/etc/skel/Documents/Lumina Samples" "$CH/usr/share/lumina/samples"
sudo install -m 644 "$SRC/data/samples/LuminaOS-Welcome.pdf" "$SRC/data/samples/LuminaOS-Sample.docx" \
  "$SRC/data/samples/LuminaOS-Sample.mp4" "$CH/etc/skel/Documents/Lumina Samples/"
sudo install -m 444 "$SRC/data/samples/LuminaOS-Welcome.pdf" "$SRC/data/samples/LuminaOS-Sample.docx" \
  "$SRC/data/samples/LuminaOS-Sample.mp4" "$CH/usr/share/lumina/samples/"
for b in lumina-shell lumina-app lumina-ctl lumina-session lumina-install lumina-terminal lumina-snapshot lumina-android; do sudo install -m 755 "$SRC/bin/$b" "$CH/usr/bin/$b"; done
sudo install -m 755 "$SRC/libexec/lumina-pkg" "$CH/usr/libexec/lumina/lumina-pkg"
# Optional standalone AI debug wrapper (never enabled as a system service).
# Normal /api/ai/* endpoints are served in-process by api.py as the desktop user.
sudo install -m 755 "$SRC/libexec/lumina-ai-service" "$CH/usr/libexec/lumina/lumina-ai-service"
sudo mkdir -p "$CH/usr/lib/systemd/user"
sudo install -m 644 "$SRC/libexec/lumina-ai-service.service" "$CH/usr/lib/systemd/user/lumina-ai.service"
# auto-updates units (the shipped 1.1 tree never installed them)
sudo install -m 644 "$SRC/libexec/lumina-auto-updates.service" "$CH/usr/lib/systemd/system/lumina-auto-updates.service"
sudo install -m 644 "$SRC/libexec/lumina-auto-updates.timer" "$CH/usr/lib/systemd/system/lumina-auto-updates.timer"
sudo install -m 644 "$SRC"/data/applications/*.desktop "$CH/usr/share/applications/"
sudo mkdir -p "$CH/usr/share/icons/hicolor/scalable/apps"
for f in "$SRC"/ui/img/apps/*.svg; do sudo install -m 644 "$f" "$CH/usr/share/icons/hicolor/scalable/apps/lumina-$(basename "$f")"; done
sudo mkdir -p "$CH/usr/share/themes"; sudo rm -rf "$CH"/usr/share/themes/Lumina-*; sudo cp -r "$HERE"/build/themes/Lumina-* "$CH/usr/share/themes/"
sudo rsync -a --chown=root:root "$SYS/" "$CH/"
# /etc/lightdm/lightdm.conf is read after lightdm.conf.d and would override the
# greeter-session chosen in 50-lumina.conf; keep it commented out.
if [ -f "$CH/etc/lightdm/lightdm.conf" ]; then
  sudo sed -i -E 's/^[[:space:]]*greeter-session[[:space:]]*=.*/#greeter-session (set in lightdm.conf.d\/50-lumina.conf)/' "$CH/etc/lightdm/lightdm.conf"
fi
# Live-only cleanup at install time (Calamares shellprocess -> lumina-live-cleanup)
sudo install -m 755 "$SRC/libexec/lumina-live-cleanup" "$CH/usr/libexec/lumina/lumina-live-cleanup"
sudo install -m 755 "$SRC/libexec/lumina-rescue" "$CH/usr/libexec/lumina/lumina-rescue"
sudo mkdir -p "$CH/etc/calamares/modules"
sudo install -m 644 "$SYS/etc/calamares/modules/lumina-cleanup.conf" "$CH/etc/calamares/modules/lumina-cleanup.conf"
sudo install -m 644 "$SYS/etc/calamares/modules/users.conf" "$CH/etc/calamares/modules/users.conf"
sudo install -m 644 "$HERE/tools/calamares-add-cleanup.py" "$CH/tmp/calamares-add-cleanup.py"
sudo install -m 644 "$HERE/tools/calamares-no-media-sources.py" "$CH/tmp/calamares-no-media-sources.py"
sudo install -m 644 "$HERE/tools/add-xkb-ur.py" "$CH/tmp/add-xkb-ur.py"
# Kept outside /tmp: customize.sh cleans /tmp before the SBOM step runs.
sudo install -m 644 "$HERE/tools/build-manifest.py" "$CH/root/build-manifest.py"
# 1.0.1 fix-port: make the autologin/VBox helpers executable and the
# polkit/udev rules readable where the daemons expect them.
sudo chmod 755 "$CH/usr/libexec/lumina/lumina-autologin" "$CH/usr/libexec/lumina/lumina-vbox-setup" "$CH/usr/libexec/lumina/lumina-display-setup" "$CH/usr/libexec/lumina/lumina-greeter" "$CH/usr/libexec/lumina/lumina-greeter.py" "$CH/usr/libexec/lumina/lumina-swap-setup"
sudo chmod 644 "$CH/usr/share/polkit-1/rules.d/49-lumina.rules" "$CH/etc/udev/rules.d/99-lumina-vboxguest.rules"
# boot splash + installer artwork
sudo rm -rf "$CH/usr/share/plymouth/themes/lumina"; sudo cp -r "$BRAND/plymouth/lumina" "$CH/usr/share/plymouth/themes/"
sudo mkdir -p "$CH/usr/share/lumina/brand"; sudo cp "$BRAND"/logo-*.png "$BRAND"/calamares/*.png "$CH/usr/share/lumina/brand/"
sudo mkdir -p "$CH/boot/grub/themes"; sudo rm -rf "$CH/boot/grub/themes/lumina"; sudo cp -r "$BRAND/grub/lumina" "$CH/boot/grub/themes/"

sudo tee "$CH/tmp/customize.sh" >/dev/null <<CUST
#!/bin/bash
set -e
export DEBIAN_FRONTEND=noninteractive
VERSION="$VERSION"; CODENAME="$CODENAME"
CUST
sudo tee -a "$CH/tmp/customize.sh" >/dev/null <<'CUST'
# --- identity ---
sed -i -E '/^(PRETTY_NAME|LUMINA_VERSION|LUMINA_CODENAME|HOME_URL|SUPPORT_URL|BUG_REPORT_URL)=/d' /usr/lib/os-release
cat >> /usr/lib/os-release <<OS
PRETTY_NAME="LuminaOS $VERSION"
LUMINA_VERSION="$VERSION"
LUMINA_CODENAME="$CODENAME"
HOME_URL="https://www.debian.org/"
SUPPORT_URL="https://www.debian.org/support"
BUG_REPORT_URL="https://bugs.debian.org/"
OS
printf 'LuminaOS %s \\n \\l\n\n' "$VERSION" > /etc/issue
echo "LuminaOS $VERSION" > /etc/issue.net
# --- hide technical / duplicate launchers, rename the installer ---
L=/usr/local/share/applications; mkdir -p $L
hide(){ for f in "$@"; do s=/usr/share/applications/$f.desktop; [ -f "$s" ] || continue
  cp "$s" $L/$f.desktop; sed -i '/^NoDisplay=/d; /^\[Desktop Entry\]/a NoDisplay=true' $L/$f.desktop; done; }
hide xfce4-terminal-settings xfce-settings-manager xfce4-settings-editor xfce-display-settings xfce-keyboard-settings \
  xfce-mouse-settings xfce-ui-settings xfce-wm-settings xfce-wmtweaks-settings xfce-workspaces-settings \
  xfce4-accessibility-settings xfce4-mime-settings xfce-backdrop-settings nm-connection-editor display-im6.q16 \
  python3.13 debian-uxterm debian-xterm xfce4-terminal x-terminal-emulator xfce4-color-settings xfce4-file-manager \
  xfce4-web-browser xfce4-mail-reader org.gnome.Zenity
for s in /usr/share/applications/calamares*.desktop /usr/share/applications/org.calamares*.desktop; do
  [ -f "$s" ] || continue
  f=$(basename "$s")
  cp "$s" "$L/$f"
  sed -i '/^NoDisplay=/d; /^\[Desktop Entry\]/a NoDisplay=true' "$L/$f"
done
# The generic "Install Debian" desktop icon autostart would re-add a second
# installer shortcut at login; LuminaOS ships its own "Install LuminaOS".
rm -f /etc/xdg/autostart/calamares-desktop-icon.desktop
mkdir -p /etc/skel/Desktop
install -m 644 /usr/share/applications/lumina-install.desktop /etc/skel/Desktop/Install\ LuminaOS.desktop
update-alternatives --install /usr/bin/x-terminal-emulator x-terminal-emulator /usr/bin/lumina-terminal 100 2>/dev/null || true
update-alternatives --set x-terminal-emulator /usr/bin/lumina-terminal 2>/dev/null || true
# --- default session: Lumina ---
rm -f /usr/share/xsessions/xfce.desktop /usr/share/xsessions/lightdm-xsession.desktop
update-alternatives --install /usr/bin/x-session-manager x-session-manager /usr/bin/lumina-session 90 || true
# --- calamares branding ---
B=/etc/calamares/branding/debian
if [ -f $B/branding.desc ]; then
  sed -i -E 's/(productName|shortProductName|bootloaderEntryName): .*/\1: "LuminaOS"/;
             s/(version|shortVersion): .*/\1: "'"$VERSION"'"/;
             s/(versionedName|shortVersionedName): .*/\1: "LuminaOS '"$VERSION"'"/;
             s/(productUrl|supportUrl|knownIssuesUrl|releaseNotesUrl): .*/\1: "https:\/\/www.debian.org\/"/;
             s/^( *productLogo:).*/\1 "lumina-logo.png"/;
             s/^( *productIcon:).*/\1 "lumina-logo.png"/;
             s/^( *productWelcome:).*/\1 "lumina-welcome.png"/;
             s/^( *sidebarBackground:).*/\1 "#16161c"/;
             s/^( *sidebarText:).*/\1 "#ffffff"/;
             s/^( *sidebarTextSelect:).*/\1 "#ff375f"/' $B/branding.desc
  cp /usr/share/lumina/brand/logo-256.png $B/lumina-logo.png
  cp /usr/share/lumina/brand/welcome.png $B/lumina-welcome.png
  for i in 1 2 3; do cp /usr/share/lumina/brand/slide$i.png $B/slide$i.png; done
  [ -f $B/show.qml ] && sed -i -E 's/slide[0-9]+\.(png|svg)/slide1.png/' $B/show.qml || true
fi
# --- installed system: grub theme + plymouth ---
mkdir -p /etc/default/grub.d
cat > /etc/default/grub.d/lumina.cfg <<'G'
GRUB_DISTRIBUTOR="LuminaOS"
GRUB_TIMEOUT=1
GRUB_CMDLINE_LINUX_DEFAULT="quiet splash loglevel=3"
GRUB_GFXMODE=1920x1080,1280x800,1024x768,auto
GRUB_GFXPAYLOAD_LINUX=keep
GRUB_THEME="/boot/grub/themes/lumina/theme.txt"
G
plymouth-set-default-theme lumina 2>/dev/null || ln -sf /usr/share/plymouth/themes/lumina/lumina.plymouth /etc/alternatives/default.plymouth
# --- misc ---
locale-gen >/dev/null 2>&1 || true
update-locale LANG=en_US.UTF-8 || true
gtk-update-icon-cache -f /usr/share/icons/hicolor >/dev/null 2>&1 || true
gtk-update-icon-cache -f /usr/share/icons/Papirus-Dark >/dev/null 2>&1 || true
fc-cache -f >/dev/null 2>&1 || true
update-desktop-database /usr/local/share/applications /usr/share/applications 2>/dev/null || true
# File associations: refreshed MIME database and desktop caches for the daily-driver apps.
update-mime-database /usr/share/mime 2>/dev/null || true
update-desktop-database /usr/share/applications 2>/dev/null || true
glib-compile-schemas /usr/share/glib-2.0/schemas 2>/dev/null || true
python3 -m compileall -q /usr/share/lumina/lib >/dev/null 2>&1 || true
# Register the live-session cleanup step in Calamares' exec sequence.
python3 /tmp/calamares-add-cleanup.py /etc/calamares/settings.conf
grep -q lumina-cleanup /etc/calamares/settings.conf
rm -f /tmp/calamares-add-cleanup.py
# No offline apt pool is shipped, so drop Debian's medium-source steps
# (sources-media* would run apt-get update against a medium without dists/).
python3 /tmp/calamares-no-media-sources.py /etc/calamares/settings.conf
! grep -qE '^[[:space:]]*-[[:space:]]+(sources-media|sources-media-unmount|sources-final)[[:space:]]*$' /etc/calamares/settings.conf
rm -f /tmp/calamares-no-media-sources.py
# List the Urdu (ur) xkb layout wrapper in evdev.xml for layout choosers.
python3 /tmp/add-xkb-ur.py || true
rm -f /tmp/add-xkb-ur.py
systemctl enable NetworkManager lightdm lumina-autologin >/dev/null 2>&1 || true
# Keep the clock accurate after suspend/hibernate and on real hardware
systemctl enable systemd-timesyncd >/dev/null 2>&1 || true
# First-boot swapfile + resume= so Hibernate works on freshly installed systems
systemctl enable lumina-swap-setup.service >/dev/null 2>&1 || true
# Daily-driver services: printing (CUPS) and Bluetooth (BlueZ)
systemctl enable cups bluetooth >/dev/null 2>&1 || true
# Load the USB Bluetooth transport at boot so adapters appear without a manual
# modprobe (some laptops do not auto-load btusb before bluetoothd starts).
mkdir -p /etc/modules-load.d
printf 'btusb\nbluetooth\n' > /etc/modules-load.d/lumina-bluetooth.conf
# Android (Waydroid) container manager; the binder module is loaded at boot by
# /etc/modules-load.d/lumina-binder.conf with options from modprobe.d.
systemctl enable waydroid-container >/dev/null 2>&1 || true
# Faster boot: LuminaOS uses none of these units, and snapd.seeded and
# blueman-mechanism sat on the critical path to graphical.target (seconds).
# accounts-daemon and udisks2 are D-Bus activated when something asks for them.
systemctl mask snapd.service snapd.seeded.service snapd.socket snapd.apparmor.service \
  blueman-mechanism.service e2scrub_reap.service >/dev/null 2>&1 || true
systemctl disable accounts-daemon.service udisks2.service >/dev/null 2>&1 || true
# daily security updates (enable the timer, not the oneshot service)
systemctl enable lumina-auto-updates.timer >/dev/null 2>&1 || true
# host firewall: enabled by default with deny incoming / allow outgoing
systemctl enable ufw.service >/dev/null 2>&1 || true
# Flatpak is preinstalled; register the system-wide Flathub remote so the
# Compatibility Wizard and Store can install apps without an extra setup pass.
if command -v flatpak >/dev/null 2>&1; then
  flatpak remote-add --system --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo >/dev/null 2>&1 || true
fi

# Optional local LLM runtime (off by default; NOUS_API cloud or local diagnostics).
# Never enables or starts an AI daemon: LuminaOS core features never require AI.
if [ -n "${INSTALL_OLLAMA:-}" ]; then
  echo "==> Installing Ollama runtime (optional, local user models)..."
  curl -fsSL https://ollama.ai/install.sh | bash >/dev/null 2>&1 || true
fi

# 1.0.1 fix-port: VirtualBox Guest Additions userspace (shared clipboard,
# host drag & drop, automatic resizing).  Debian's kernel already provides
# the modules.
if [ -f /usr/share/virtualbox/VBoxGuestAdditions.iso ]; then
  /usr/libexec/lumina/lumina-vbox-setup >/dev/null 2>&1 || true
  systemctl enable vboxadd.service vboxadd-service.service >/dev/null 2>&1 || true
  # lumina-session starts the guest additions clients itself (display helper
  # first); the XDG autostart copy would start a second set.
  rm -f /etc/xdg/autostart/vboxclient.desktop
fi
# 1.0.1 fix-port: polkit rules — Debian 13's polkit only scans vendor + /run
# rule dirs, so mirror the vendor rule into /etc as well.
mkdir -p /etc/polkit-1/rules.d
cp -f /usr/share/polkit-1/rules.d/49-lumina.rules /etc/polkit-1/rules.d/49-lumina.rules 2>/dev/null || true
systemctl set-default graphical.target >/dev/null 2>&1 || true
passwd -l root >/dev/null
update-initramfs -u -k all >/dev/null 2>&1
chmod 0755 /etc/grub.d/45_lumina_recovery 2>/dev/null || true
update-grub >/dev/null 2>&1 || true
chmod 0644 /boot/grub/grub.cfg 2>/dev/null || true
apt-get clean
rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/* /root/.cache
echo "customize: done"
CUST
sudo chroot "$CH" bash /tmp/customize.sh
# Software bill of materials + build record inside the image (Master Plan section 23)
GIT_REV="$(git -C "$HERE" rev-parse HEAD 2>/dev/null || echo unknown)"
sudo mkdir -p "$CH/usr/share/lumina"
sudo chroot "$CH" python3 /root/build-manifest.py sbom /usr/share/lumina/sbom.json
sudo test -s "$CH/usr/share/lumina/sbom.json"
printf '{"format":"lumina-build-info","version":"%s","codename":"%s","built":"%s","gitRevision":"%s","sbom":"/usr/share/lumina/sbom.json"}\n' \
  "$VERSION" "$CODENAME" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$GIT_REV" | sudo tee "$CH/usr/share/lumina/build-info.json" >/dev/null
sudo rm -f "$CH/root/build-manifest.py"
umnt; trap - EXIT
sudo rm -f "$CH/etc/resolv.conf"; sudo touch "$CH/etc/resolv.conf"

echo "==> ISO tree"
mkdir -p "$ISO/live" "$ISO/boot/grub/themes"
stage_offline_pool
sudo cp "$CH"/boot/vmlinuz-* "$ISO/live/vmlinuz"; sudo cp "$CH"/boot/initrd.img-* "$ISO/live/initrd.img"
sudo chown -R "$USER" "$ISO"
rm -rf "$ISO/boot/grub/themes/lumina"; cp -r "$BRAND/grub/lumina" "$ISO/boot/grub/themes/"
rm -f "$ISO/boot/grub/background.png"
cp "$HERE/iso-grub.cfg" "$ISO/boot/grub/grub.cfg"
echo "LuminaOS $VERSION \"$CODENAME\" - built $(date -u +%F)" > "$ISO/LUMINAOS"

echo "==> squashfs (xz)"
rm -f "$ISO/live/filesystem.squashfs"
sudo mksquashfs "$CH" "$ISO/live/filesystem.squashfs" -comp xz -Xbcj x86 -b 1M -noappend -no-progress \
  -wildcards -e 'proc/*' 'sys/*' 'dev/*' 'run/*' 'tmp/*' 'var/cache/apt/archives/*.deb'
sudo chown "$USER" "$ISO/live/filesystem.squashfs"

echo "==> Hybrid BIOS + UEFI ISO"
grub-mkrescue -o "$OUT" "$ISO" -- -volid LUMINAOS
( cd "$HERE" && sha256sum "$(basename "$OUT")" ) > "$OUT.sha256"
# Release manifest: ISO digest + source revision + SBOM summary (Master Plan section 23)
python3 "$HERE/tools/build-manifest.py" iso "$OUT" "$OUT.manifest.json" \
  --sbom "$CH/usr/share/lumina/sbom.json" --version "$VERSION" --codename "$CODENAME" --repo "$HERE" \
  --pool "$ISO/pool" --pool-dists "$ISO/dists"
if [ -n "${LUMINA_GPG_KEY:-}" ]; then
  echo "==> Signing ISO (GPG)"
  bash "$HERE/tools/sign-iso.sh" "$OUT"
elif [ "${LUMINA_REQUIRE_SIGNATURE:-0}" = "1" ]; then
  echo "ERROR: LUMINA_REQUIRE_SIGNATURE=1 requires LUMINA_GPG_KEY; refusing to produce an unsigned release ISO." >&2
  exit 1
fi
ls -lh "$OUT"
echo "Done: $OUT"
