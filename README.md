# LuminaOS 1.1 "Aurora" — Source Tree

LuminaOS is a Debian 13 (trixie) based desktop operating system with an
original shell: a Windows 11 / macOS / HarmonyOS inspired desktop written in
Python + GTK3 + WebKitGTK, with its own apps (Files, Settings, Store, Task
Manager, Notepad, Calculator, Photos, Snip), a local API, a Calamares
installer, and a one-click VirtualBox experience.

This repository is the **single canonical tree**. Releases are git tags; the
CI pipeline builds the ISO from a tag. No more patch zips.

## Layout

```
build.sh                 reproducible ISO builder (Debian/Ubuntu host, sudo)
packages.list            runtime packages added on top of the Debian base
src/bin/                 lumina-shell, lumina-app, lumina-ctl, lumina-session,
                         lumina-install, lumina-terminal
src/lib/lumina/api.py    the local HTTP + SSE API (127.0.0.1:7700)
src/libexec/lumina-pkg   privileged helper for Store / Updates / Compatibility
src/ui/                  shell + app front-ends (HTML/CSS/JS), lumina.js client
system/                  filesystem overlay (LightDM, polkit, udev, autologin,
                         VBox guest setup, xsession, sudoers)
tools/                   artwork generators, build/release scripts, tests
virtualbox/              VM creators (Windows PowerShell + Linux/macOS sh)
release/                 release engineering docs (checklists, QA matrix)
.github/workflows/ci.yml tests on every push, ISO build on every tag
```

## Build

On a Debian/Ubuntu x86_64 machine with sudo and ~8 GB free disk:

```sh
sudo bash build.sh        # ~15 min when the chroot is reused
sha256sum LuminaOS-1.1-amd64.iso
```

The output is a hybrid BIOS/UEFI ISO that boots live and installs via
Calamares. For the VirtualBox experience use the launchers in the release
folder or `virtualbox/create-luminaos-vm.*`.

## Test

Run the complete local matrix with one command:

```sh
bash tools/run-tests.sh
```

That covers the security regression suite, module import smoke test, feature
units, installer checks, release contracts, motion contracts, Python
performance checks and JavaScript performance checks, plus `bash -n` /
`node --check` syntax validation.  CI runs the same script on every push.

## Security model (short version)

The shell UI and every app talk to a local API on `127.0.0.1:7700`.

- **Origin/Host policy** — requests with a non-loopback `Host` (DNS
  rebinding), a foreign `Origin`, `Sec-Fetch-Site: cross-site`, or a
  non-JSON POST body are refused with 403 before routing.
- **Per-boot token** — every mutating request and every data GET requires
  `X-Lumina-Token` (or `?token=` for the SSE stream and `<img>` endpoints).
  The token is created at shell start, stored 0600 in `~/.cache/lumina`.
- **Default-deny POST** — new endpoints require the token automatically.
- **Privileged helper** — `lumina-pkg` is the only sudo-granted binary;
  package names are validated, archives are member-checked before
  extraction, AppImages install into the user's `~/.local/bin`.

See `SECURITY.md` for the full model and reporting policy.

## Disk features

- **LUKS full-disk encryption** — Calamares offers encryption in automated and
  manual partitioning (`system/etc/calamares/modules/partition.conf` plus the
  `cryptsetup` / `cryptsetup-initramfs` packages).
- **btrfs snapshots** — choose btrfs in the installer, then use
  `lumina-snapshot create|list|delete|status`, the Settings → Storage →
  System snapshots card, or `GET`/`POST /api/snapshots`.  Snapshots are
  read-only btrfs subvolumes stored in `/.snapshots`.
- **GPG-signed ISOs** — set `LUMINA_GPG_KEY` when running `build.sh` or
  `tools/build-release.sh` to produce and verify `LuminaOS-1.1-amd64.iso.asc`.
  CI signs tagged builds when the `GPG_KEY_ID` / `GPG_PRIVATE_KEY` secrets are
  configured.
- **Accessibility** — the Settings → Accessibility page can start/stop the
  Orca screen reader; `at-spi2-core`, `speech-dispatcher` and `espeak-ng` are
  installed and `NO_AT_BRIDGE=1` is no longer forced in the session.
- **Compatibility layers** — Flatpak uses a system-wide Flathub remote, Wine
  installation reports failures instead of claiming success, and Waydroid is
  installed from its signed Debian repository with a documented Wayland /
  nested-Weston requirement.

## History

- **1.0** — first release (see `REPORT.md`)
- **1.0.1** — fix & hardening pass (see the 1.0.1 release's FIXES log)
- **1.1** — new features (terminal, Kali/waydroid/compat tooling, recovery
  boot entry); **all 1.0.1 fixes ported and the security model rebuilt** in
  this tree — see `CHANGELOG.md`

## Remaining platform work

- Native Wayland / GTK4 / WebKitGTK 6.0 session (the shell currently targets
  X11 + GTK3 + WebKitGTK 4.1; a full GTK4 rewrite is a separate project)
- Guest validation of the LUKS, btrfs snapshot, Orca and Waydroid flows on a
  built ISO (no ISO has been built from this tree yet in this environment)
