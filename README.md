# LuminaOS 1.1 "Aurora" — Source Tree

LuminaOS is a Debian 13 (trixie) based desktop operating system with an
original shell: a Windows 11 / macOS / HarmonyOS inspired desktop written in
Python + GTK3 + WebKitGTK, with its own apps (Files, Settings, Store, Task
Manager, Notepad, Calculator, Photos, Snip), a local API, a Calamares
installer, and a one-click VirtualBox experience.

This repository is the **single canonical tree**. Releases are git tags; the
CI pipeline builds the ISO from a tag. No more patch zips.

The 1.1 release briefing — a 15-slide interactive deck, a 40-slide master deck,
reports and the evidence pack — lives in
[LuminaOS-Presentation](https://github.com/furqanam12/LuminaOS-Presentation).

## Layout

```
build.sh                 reproducible ISO builder (Debian/Ubuntu host, sudo)
packages.list            runtime packages added on top of the Debian base
src/bin/                 lumina-shell, lumina-app, lumina-ctl, lumina-session,
                         lumina-install, lumina-terminal, lumina-android, lumina-snapshot
src/lib/lumina/api.py    the local HTTP + SSE API (127.0.0.1, default port 7700)
src/lib/lumina/          platform modules (ai_service, backup, catalog, data_saver,
                         display_backend, i18n, lens, lifecycle, live_policy,
                         luminabench, ops, privacy, rescue, spaces, updates)
src/libexec/             lumina-pkg (privileged helper for Store / Updates /
                         Compatibility), lumina-rescue, lumina-live-cleanup,
                         lumina-ai-service (+ systemd units)
src/ui/                  shell + app front-ends (HTML/CSS/JS), lumina.js client
src/data/                Store catalog, .desktop entries, i18n catalogue, samples
system/                  filesystem overlay (LightDM, polkit, udev, autologin,
                         VBox guest setup, xsession, sudoers, GRUB, Calamares)
packaging/               versioned .deb package builder (6 packages)
tools/                   artwork generators, build/release scripts, tests
virtualbox/              VM creators (Windows PowerShell + Linux/macOS sh)
release/                 release engineering docs (checklists, QA matrix, evidence)
docs/                    design system, motion, ADRs, security policies, user guides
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

### Offline package pool (optional)

`build.sh` can copy a pre-downloaded apt pool into the ISO so the Calamares
installer can install packages without network access. By default it looks
for `../orchardos/work/iso/pool` (with a sibling `dists/` directory) next to
the source tree; set `ORCHARDOS_POOL=/path/to/pool` to use a pool stored
elsewhere (its sibling `dists/` directory is copied alongside it). When the
pool is present the build log says so and the release manifest
(`LuminaOS-1.1-amd64.iso.manifest.json`) records the pool's file list and
SHA-256 checksum under `pool`. When it is absent the build log says the
installer will fetch packages online during installation; the build still
succeeds. Run `bash build.sh --help` for the full usage.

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

The shell UI and every app talk to a local API on `127.0.0.1` (default port 7700).

- **Origin/Host policy** — requests with a non-loopback `Host` (DNS
  rebinding), a foreign `Origin`, `Sec-Fetch-Site: cross-site`, or a
  non-JSON POST body are refused with 403 before routing.
- **Per-session token** — every mutating request and every data GET requires
  `X-Lumina-Token` (or `?token=` for the SSE stream and `<img>` endpoints).
  The token is rotated at shell start and stored 0600 in `~/.cache/lumina`.
  `lumina-shell` and `lumina-app` inject it into their own WebKit pages at
  document start; there is no HTTP token bootstrap endpoint (`/api/auth/token`
  is removed and returns 404). This protects against other local users,
  cross-site pages and DNS rebinding, but not against processes of the same
  user that can read the 0600 token file (see `KNOWN-ISSUES.md`).
- **Default-deny POST** — new endpoints require the token automatically.
- **Privileged helper** — `lumina-pkg` is the only sudo-granted binary;
  package names are validated, archives are member-checked before
  extraction, AppImages install into the user's `~/.local/bin`.

See [SECURITY.md](SECURITY.md) for the full model and reporting policy.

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
  preinstalled from Debian `trixie-backports` with the kernel binder module
  loaded at boot and a documented Wayland / nested-Weston requirement.

## Daily-driver work suite

LuminaOS ships the tools most people need on a normal working day instead of
asking them to install basics first:

- **Documents & office** — LibreOffice Writer, Calc, Impress and Draw (with
  English (UK) language pack), Thunderbird with English (UK) language pack,
  Evince PDF viewer, Simple Scan with SANE and eSCL/AirScan drivers, GIMP.
- **Media** — VLC (Qt UI), Transmission and the built-in Photos/Notepad apps.
- **Development & remote** — Git, `build-essential`, Python `pip`/`venv`,
  Node.js and npm, vim, nano, tmux, htop, zip/unzip, OpenSSH client, Remmina
  with RDP/VNC plugins, FileZilla, CIFS/SMB client utilities (`cifs-utils`,
  `smbclient`).
- **Filesystems & network** — exFAT, NTFS (ntfs-3g), OpenVPN and WireGuard
  tools, NetworkManager OpenVPN editor, UFW helper.
- **Hardware** — CUPS printing stack with `printer-driver-all` and
  `system-config-printer`, BlueZ Bluetooth service, PipeWire/PulseAudio tools
  including `pavucontrol`, xdg-desktop-portal (GTK), firmware for Intel Wi-Fi,
  Realtek, Atheros and common non-free hardware, Intel/AMD microcode.
- **File associations** — `system/etc/xdg/mimeapps.list` and
  `system/usr/share/applications/mimeapps.list` map Office documents to
  LibreOffice, PDFs to Evince, video/audio to VLC, archives to Files, Windows
  executables to Wine, `mailto:` to Thunderbird, torrents to Transmission and
  RDP/VNC/SSH to Remmina.  `build.sh` refreshes the MIME and desktop caches.
- **Printers** — Settings → Printers lists CUPS printers, sets the default,
  removes printers and discovers network printers through the privileged
  helper (`printer-setup`, `printer-add`, `printer-default`, `printer-remove`,
  `printer-uri`).
- **Bluetooth** — Settings → Bluetooth & devices shows the radio state, paired
  devices, connect/disconnect/remove and scans/pairs new devices through
  `bt-setup`, `bt-enable`, `bt-disable`, `bt-pair`, `bt-connect`,
  `bt-disconnect`, `bt-remove`.
- **Sound output** — Settings → Sound picks the default output sink through
  `audio-devices` / `audio-sink` (PipeWire or PulseAudio).
- **User accounts** — Settings → Accounts creates real sudo-capable accounts
  with a full name and password, changes passwords and deletes accounts via
  `user-add`, `user-remove`, `user-passwd` (never raw `useradd`/`userdel` in
  the API).
- **Android on X11** — Waydroid and Weston are preinstalled (Debian
  `trixie-backports`) and the kernel binder module loads at boot. The
  `lumina-android` launcher starts Waydroid with a nested Weston window on an
  X11 desktop, can install `.apk` files and lists installed Android apps.
  `lumina-pkg android-setup` downloads the Android system image during setup;
  it refuses the live session and kernels without binder. Settings → Windows
  programs & Android offers an Android display profile: "Samsung Galaxy S25
  Ultra (phone)" runs Android apps in a phone-shaped window (19.5:9) titled
  "Samsung Galaxy S25 Ultra". The nested Weston runs without its panel so the
  maximized Waydroid window matches the full output size.
- **System Check** — a built-in app (Start → System Check, `lumina-app check`)
  and `GET /api/readiness` report, grouped by System / Work / Media /
  Compatibility / Hardware / Security, what this PC can do today and what to
  install for anything missing.
- **Power-button & service wiring** — `build.sh` enables `cups` and `bluetooth`
  alongside NetworkManager, LightDM, the auto-update timer and VirtualBox
  services, and installs the `lumina-android` and `lumina-check` desktop
  entries.

## History

- **1.0** — first release (see `REPORT.md`)
- **1.0.1** — fix & hardening pass (see the 1.0.1 release's FIXES log)
- **1.1** — new features (terminal, Kali/waydroid/compat tooling, recovery
  boot entry); **all 1.0.1 fixes ported and the security model rebuilt** in
  this tree — see `CHANGELOG.md`

## Remaining platform work

- Native Wayland / GTK4 / WebKitGTK 6.0 session (the shell currently targets
  X11 + GTK3 + WebKitGTK 4.1; a full GTK4 rewrite is a separate project)
- Guest validation of the LUKS, btrfs snapshot, Orca, Waydroid, CUPS printing,
  Bluetooth pairing, audio output switching, user creation, Wine and the
  daily-driver application launch flows on the final ISO (the final ISO
  `795b7ae8` was validated for BIOS/UEFI live desktop, offline Calamares
  installation, post-install boot, media removal, installed-system checks and
  the UX/update checks listed below; the flows in this bullet were not
  exercised yet)

## Current status (27 December 2026)

```
Implementation:               In progress (all 7 implementation stages complete in source)
Automated source tests:       Passed — 1040 checks across 31 suites on Windows at 85ebdab
                              (branch 1.1.1, post-ISO fixes); 653 checks across 23 suites
                              at 226bf53 (the 1.1 release state); last Debian 13 guest run:
                              389, pre-fix-round; re-run pending
Linux runtime verification:   Partial — 6 .deb packages built, systemd units verified,
                              /proc benchmarks + installed-system check run; final ISO
                              795b7ae8 built and validated in VirtualBox
VM validation:                BIOS + UEFI live desktop (validate-guest.py 38/38, Calculator
                              opens, 65 apps); offline Calamares install 37/37 jobs in
                              14m29s at 2048 MB; post-install boot from disk to the greeter
                              at 1024x768 and desktop; media removal; verify-installed-system.py
                              ok; UX checks F-02, F-08, F-09, F-10, F-11 and E-02, F-05 pass
Physical hardware validation: Pending (A-08 physical installation, C-11 battery)
Release approval:             Pending — NOT READY FOR STABLE (71-check gate: 40 closed,
                              29 implemented but untested, 2 pending hardware; 69 of 71 have
                              some recorded evidence, 97.18%)
```

Final ISO: `E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso` — 2,653,388,800 bytes,
SHA-256 `795b7ae8a3d0d2522d0d298500c66be047e2dddc68dc1acc414f4c3bf8160993`,
manifest gitRevision `226bf531f3c5fbeed9d32e916b1178b696ef0e1c`, 2069 packages,
built 2026-12-25T21:33:18+0500. `.sha256` and `.manifest.json` sit alongside it;
older builds are archived in `E:\LuminaOS\Artifacts\archive\`.

The release gate's honest headline is three numbers: **40 closed** (a recorded
passing result exists), **29 implemented but untested** (code/spec exists,
runtime test pending) and **2 pending hardware** (A-08 physical installation,
C-11 battery behavior). 69 of 71 checks have some recorded evidence (97.18%);
of those, 40 are closed with a passing result and 29 are implemented but still
waiting on a runtime test; 2 need physical hardware. In the gate's
compatibility fields, `evidenced` means some recorded evidence exists —
source-level or runtime — not that every check has a passing runtime result
(the gate reads 69 evidenced, 2 pending, 0 failed, 31 runtimePending). The 12
runtime performance/reliability/endurance checks are closed with passing
results from runs on the installed system from the final ISO
(`release/evidence/perf/`, `release/evidence/reliability/`). Branch `1.1.1`
carries the post-ISO fixes for the next build, which are **not** in the 1.1
ISO: `e52045d` (LUMI-61: surface swallowed backend error-handling failures),
`ca6169d` (release test assertions for the final ISO docs), `713300d`
(LUMI-60: localize UI strings, fix accessibility gaps, surface UI errors),
`3109216` (LUMI-66: Task Manager Processes page blank fix), `1ab5885`
(LUMI-67: Kali Terminal first-run sudo journal noise; misplaced greeter
`lightdm_greeter_set_resettable()` call that logged a CRITICAL on every
greeter start), `de889e3` (LUMI-71: separate desktop widget cards: tighter
card shadow, wider gap), `9da96df` (LUMI-72: redesigned This PC and Trash
desktop icons), `1327c82` (LUMI-71: match widget glass to the taskbar:
translucent blurred glass), plus the merged `fix/*` branches: `fix/build-pool`
`acf8c6d` (LUMI-88: document the offline build pool, log its status, record
its checksum in the manifest), `fix/gate-honesty` `90fdf8b` (LUMI-80: release
gate reports closed / implemented-untested / pending-hardware),
`fix/ops-hardening` `ccdbbef` (LUMI-82: harden Operation Manager: save retry,
bounded pool, watchdog, archive rotation, word-boundary scrubber, schema
version), `fix/security-docs` `400186e` (LUMI-93: rewrite security docs with
real threat model and enforcement status), `fix/lib-modules` `35eced7`
(LUMI-89: harden remaining src/lib/lumina modules), `fix/a11y` `fe4a06f`
(LUMI-95: accessibility audit and fixes: AT-SPI, labels, focus, contrast),
`fix/ui-audit` `d140f04` (LUMI-99: fix UI blank states, swallowed errors and
empty states), `fix/error-shape` `9754069` (LUMI-123: consistent API error
shape (ok:false + error) and proper statuses), `fix/evidence-tooling`
`61d7df2` (LUMI-91: map rewritten build revision, warn on unreachable
gitRevision, reject gate verdict as evidence), `fix/claims-crashes` `a0e77d7`
(LUMI-84: honest memory numbers and deep-test crash investigation),
`fix/release-runbook` `313f4e4` (1.1.1 release runbook: merge, tag, build,
sign, validate, publish), `fix/final-verify` `bd53e86`/`0931ea4` (1.1.1
verification report and post-snapshot note), `fix/repo-polish` `18ef483`
(LUMI-116: issue and PR templates, SECURITY.md link), `fix/reports-accuracy`
`e25edfb` (LUMI-119: correct FINAL_SYSTEM_REPORT and REPORT against release
evidence), `fix/arch-docs` `67ff10b` (LUMI-121: sync architecture docs and
ADRs with current code), `fix/memory` `68ec1fb` (LUMI-97: memory analysis:
idle RAM 57.2% -> 72.8% and quiet-period +37 MiB/h, not a leak),
`fix/test-audit` `36b8dc6` (LUMI-90: audit test suite and add behavioural
checks), `fix/packaging-review` `5256fe1` (LUMI-108: fix .deb packaging
versioning, contents, maintainer scripts and reproducibility),
`fix/shell-perf` `e0b35b8` (LUMI-105: shell startup/idle performance: splash
first, lazy API import, relaxed polling), `fix/installer-review` `5861d1e`
(LUMI-102: Calamares installer config review: password policy, LVM, welcome,
branding, patchers), `fix/urdu-guide` `23e0379` (LUMI-114: align Urdu user
guide with English guide and real UI), `fix/release-notes` `4446510` (1.1.1
release notes draft), `fix/api-docs` `3da9c63`/`37aaf64` (LUMI-111: API.md
audit and /api/app/open clarification), `fix/merge-dryrun` `13c6bb5`/`6b63eca`
(LUMI-124: merge status table for fix/* branches), `fix/js-errors` `51fa401`
(LUMI-120: handle promise rejections and remove console.error in shell UI JS),
`fix/rtl-i18n` `53dfbe5` (LUMI-96: i18n fallback chain, plural forms and RTL
bidi isolation), `fix/updates-review` `2fea8b8` (LUMI-103: harden update path:
lumina-pkg, updates.py, APT, Update Centre), `fix/backup-review` `d896596`
(LUMI-104: harden backup/restore and snapshot CLI), `fix/asset-audit`
`f775f2b` (LUMI-122: losslessly recompress UI wallpapers and noise texture),
`fix/code-quality` `eb39873` (LUMI-113: static code-quality scan; log silent
excepts and drop unused imports in tools), `fix/real-tests` `4ee4c3a`
(LUMI-86: add pytest API integration tests and mechanical security policy
checks), `fix/runtime-hardening` `a15b9f5` (LUMI-87: harden AI request
timeouts, supervise API server, log greeter errors), `fix/system-overlay`
`483b4b8` (LUMI-101: harden system/ overlay: polkit, udev, autologin, display
setup), `fix/boot-review` `4e22f43` (boot chain review: installed GRUB
recovery entries, live hook mode, btrfs swap setup), `fix/infra-tail`
`5c5abe9` (LUMI-92: harden build/infra helper scripts: atomic writes,
timeouts, traversal, bounded threads), `fix/cli-audit` `a02f826` (LUMI-118:
harden CLI tool error handling), `fix/api-hardening` `d17726d` (LUMI-83:
harden api.py request pool, SSE reaper, rate buckets, imports, locks),
`fix/api-auth` `fbbe16b` (LUMI-81: remove forgeable /api/auth/token bootstrap;
inject token into shell pages), `fix/cross-review`
`3510ec2`/`13183df`/`669c509` (LUMI-107: docs consistency pass and regenerated
gate), `fix/secrets-scan` `2a579b4` (LUMI-112: secrets scan of tracked files
and git history, report), `fix/docs-accuracy` `ff4f976` (LUMI-117: update
ROADMAP, CONTRIBUTING and CODEOWNERS for the 1.1.1 state). `1.1.1` also includes master's release-state docs and
evidence (merge `20d447e`); `master` is the release state (`226bf53` plus
evidence, docs and tests only).

**Memory and endurance (honest numbers):** the 2 h endurance run on the
installed system is `observed`, not a pass. The quiet window (18:00–19:14Z,
149 samples, 74 min) drifted from 914.2 to 983.2 MiB — OLS +36.8 MiB/h
(95% CI ±6.2, R² 0.48), Theil–Sen +32.2 MiB/h, endpoint +69.0 MiB — while the
whole-run −316.95 MiB/h is dominated by test apps closing in the first
~45 min. The quiet rise is not monotonic (+68 MiB step at 18:12–18:13Z, then
decay and a slow climb; last 15 min flat) and is not proven to be a leak (no
per-process attribution, 74 min only; an 8 h+ run with per-process sampling is
needed). Idle RAM is 72.8% (1436 MiB) vs 57.2% (1128 MiB) on 1.0 — about
310–315 MiB more at idle. The runtime deep-test cases that look like crashes
(Thunderbird's window disappearing, the Android apps process exiting) are
documented in `KNOWN-ISSUES.md`; neither is a crash.

See `KNOWN-ISSUES.md` for honest disclosure of every open gate.

## The Ten Principles of LuminaOS

1. **User data comes first.** No visual or performance improvement justifies preventable data loss.
2. **Security is continuous.** Every release must consider permissions, dependencies, authentication and update safety.
3. **Performance must be measured.** No unsupported speed or efficiency claims.
4. **The desktop must remain usable without visual effects.**
5. **Every major feature must have a defined failure state.**
6. **Users should understand what their operating system is doing.**
7. **Essential functionality should not require unnecessary internet access.**
8. **Accessibility is part of the architecture, not an optional decoration.**
9. **Existing reliable technology should be integrated rather than unnecessarily reinvented.**
10. **Every release must be maintainable after publication.**

## Engineering documentation

- `docs/PRISM-DESIGN-SYSTEM.md` — Lumina Prism tokens, components, RTL/Urdu rules.
- `docs/MOTION-SYSTEM.md` — Aurora motion specification: tokens, choreography, per-surface timings.
- `docs/GRAPHICS-COMPATIBILITY.md` — 9-environment matrix, 5 fallback levels, capability seam.
- `docs/PACKAGING.md` — desktop-first build loop and versioned `.deb` package set.
- `docs/OWNERSHIP.md` + `CODEOWNERS` — subsystem ownership and 12-field task record.
- `docs/architecture/ADR-001..011` — architectural decision records.
- `docs/security/` — 10 living security policy documents.
- `ROADMAP.md` — 1.0 to 3.0 maturity milestones; `KNOWN-ISSUES.md` — open gates.
- `docs/USER-GUIDE.md` / `docs/USER-GUIDE-UR.md` — offline English and Urdu guides.
- `docs/TECHNICAL-DELIVERABLES.md` — implementation traceability against both PDF reports.

## Verification and build commands

```sh
bash tools/run-tests.sh                       # full local test pyramid (Windows or Linux)
python3 tools/release-gate.py                 # 71-check release gate: closed / implemented-untested / pending-hardware
python3 tools/evidence.py validate            # validate release evidence records (release/EVIDENCE_SCHEMA.md)
python3 tools/endurance.py --duration 5       # short endurance smoke (Linux)
python3 tools/luminabench.py --quick          # LuminaBench independent /proc measurement
packaging/build-packages.sh                   # versioned .deb packages (Debian host)
LUMINA_REPO_GPG_KEY=<key> tools/build-repo.sh # signed local APT repository prototype
sudo bash build.sh                            # full ISO on Debian/Ubuntu (>= 8 GB free)
tools/verify-release.sh LuminaOS-1.1-amd64.iso
```
