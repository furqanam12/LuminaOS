# LuminaOS Troubleshooting

Common issues and how to fix them.

## Boot & Installation

### Black screen after GRUB
**Cause:** Graphics driver issue in the live session.
**Fix:** At the GRUB menu, choose **"Start LuminaOS (safe graphics)"** which adds `nomodeset`. If the installed system has this problem, edit `/etc/default/grub.d/lumina.cfg` and add `nomodeset` to `GRUB_CMDLINE_LINUX_DEFAULT`, then run `update-grub`.

### QEMU shows black screen with `-vga vmware`
**Cause:** The vmwgfx driver doesn't support the resolution used by LuminaOS.
**Fix:** Use `-vga std` or virtio instead of `-vga vmware`. VirtualBox VMSVGA works fine.

### Installer shows generic Calamares launchers
**Cause:** This was fixed in the current source. If you see old launchers, rebuild from the latest `src/` tree or use the branded **"Install LuminaOS"** desktop shortcut.

## Live Session

### Wi-Fi not working
**Cause:** NetworkManager may not have started, or firmware is missing.
**Fix:** Check `nmcli networking` output. Ensure `firmware-linux` and `firmware-iwlwifi` are installed (they are in the base package list). Try `sudo systemctl restart NetworkManager`.

### SSH not reachable from host
**Cause:** LuminaOS ships only the OpenSSH client (`openssh-client`), not an SSH server, and a VirtualBox NAT adapter has no port-forward rule by default.
**Fix:** Inside the guest, install and start an SSH server (`sudo apt install openssh-server && sudo systemctl enable --now ssh`). In VirtualBox, add a NAT port-forward rule (Settings → Network → Advanced → Port Forwarding, e.g. host port 2222 → guest port 22) or switch the adapter to Bridged, then connect with `ssh -p 2222 <user>@127.0.0.1`.

## Shell & UI

### Glass/transparency is slow or CPU-bound
**Cause:** WebKit hardware acceleration is forcing GPU compositing on a VM without 3D.
**Fix:** The shell keeps WebKit hardware acceleration on by default (`LUMINA_GPU=always`), including on VMs, because forcing `never` on llvmpipe made the compositor drop the wallpaper and frosted panels and render the desktop black. To force software rendering explicitly, run:
```
LUMINA_GPU=never lumina-shell
```
or set `LUMINA_GPU=never` in the session environment. `LUMINA_GPU=always` is the default.

### Animations feel sluggish
**Cause:** Motion is set to **Full** on slower hardware.
**Fix:** Open Settings → Personalisation → Effects and set **Motion** to **Subtle** or **Off** (the search alias "Animation effects" finds the same control), or set `"motionLevel": "off"` in `~/.config/lumina/settings.json`. Settings → Accessibility and Settings → Performance expose the same Motion control.

### Settings changes don't persist
**Cause:** The settings file (`~/.config/lumina/settings.json`) may not be writable, or the shell crashed before writing.
**Fix:** Check `~/.cache/lumina-shell.log` for errors. Ensure `~/.config/lumina/` exists and is writable.

## API

### `401 authentication required` from the API
**Cause:** A POST or data GET was made without a valid `X-Lumina-Token`.
**Fix:** The JS client (`lumina.js`) gets the token from the shell/app host (`window.__LUMINA_TOKEN__`), so this normally means the page was opened outside `lumina-shell`/`lumina-app` or the token file is missing. If calling the API manually, read the per-session token from `~/.cache/lumina/api-token` (mode 0600) and send it as `X-Lumina-Token` (or `?token=` for SSE/`<img>` URLs). There is no HTTP token endpoint (`/api/auth/token` returns 404).

### API endpoint returns 500
**Cause:** A subprocess call failed (e.g. `nmcli`, `xrandr`, `systemctl` not available).
**Fix:** Check `~/.cache/lumina-shell.log` for the Python traceback. Ensure the required tool is installed (`nmcli`, `xrandr`, `maim`, `xclip`, etc. are in `packages.list`).

## Store & Updates

### "No internet connection" when installing from Store
**Cause:** Network is down or `nmcli networking` is disabled.
**Fix:** Check connectivity with `nmcli networking`. If offline, connect to Wi-Fi from Settings → Network first.

### Waydroid / Android setup fails
**Cause:** Waydroid is preinstalled from Debian `trixie-backports` (a signed Debian repository) and needs the kernel `binder_linux` module (`/dev/binder`, `/dev/vndbinder`, `/dev/hwbinder`; loaded at boot by `/etc/modules-load.d/lumina-binder.conf`), a Wayland compositor (the `lumina-android` launcher starts a nested Weston window on X11) and an installed system — setup refuses the live session. The first setup also downloads the Android system image (about 1 GB) and needs internet.
**Fix:** Run `lumina-pkg android-setup` (or Settings → Windows programs & Android → Android setup) on an installed system with network access; check the job log under `~/.cache/lumina/job-*.log` if it fails. If `/dev/binder` exists but `/dev/vndbinder`/`/dev/hwbinder` are missing, reboot so the module loads with the configured device list. On the live session or a kernel without binder, Android support is reported as unavailable by design.

## Building

### `build.sh` fails at debootstrap
**Cause:** Missing build dependencies or no network access to Debian mirrors.
**Fix:** Install the host tools listed in `build.sh` (`debootstrap`, `squashfs-tools`, `xorriso`, `grub-pc-bin`, etc.) and ensure you can reach `deb.debian.org`.

### ISO build is large or runs out of disk
**Cause:** Firefox ESR and the full daily-driver package set are included; the build needs at least 8 GiB free on the build filesystem (see `README.md`).
**Fix:** Remove optional packages from `packages.list` (e.g. `firefox-esr`) and rebuild.

## Logs

| Log | Location |
|-----|----------|
| Shell output | `~/.cache/lumina-shell.log` |
| API errors | Printed to shell stdout (captured in shell log) |
| App errors | Printed per-app to `~/.cache/` (per-app log) |
| Store job logs | `~/.cache/lumina/job-*.log` |

Still stuck? Open an issue with your `REPORT.md` version, hardware details (VM or bare metal), and relevant log excerpts.