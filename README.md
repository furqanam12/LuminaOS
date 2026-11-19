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

```sh
python3 tools/test-security.py       # security regression suite (28 tests)
python3 tools/test-import-smoke.py   # executes the whole api.py module body
python3 tools/test-features.py       # feature units (13 tests)
python3 tools/test-installer.py      # installer/build wiring (8 tests)
python3 tools/test-release.py        # release-kit contracts (5 tests)
```

CI runs all of these plus `bash -n` / `node --check` on every push.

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

## History

- **1.0** — first release (see `REPORT.md`)
- **1.0.1** — fix & hardening pass (see the 1.0.1 release's FIXES log)
- **1.1** — new features (terminal, Kali/waydroid/compat tooling, recovery
  boot entry); **all 1.0.1 fixes ported and the security model rebuilt** in
  this tree — see `CHANGELOG.md`
