# Changelog

> **History note (26 December 2026).** The repository history was rewritten to remove a tooling
> co-author trailer from commit messages, so every commit hash changed. Hashes recorded in the
> built ISO manifests are kept as they are: the 1.1 ISO's `gitRevision 226bf53` is the same tree
> as `591c482` in this history, and the archived builds' `1fe92a0`, `8916ec5` and `900f37a` are now
> `231211d`, `36175a2` and `ef5f365`. Branch `1.1.1` commit hashes in the docs have been updated to
> the rewritten hashes.

## Android support integrated (27 December 2026)

- **Kernel binder loads at boot.** Debian's kernel ships `binder_linux`
  (`CONFIG_ANDROID_BINDER_IPC=m`, `CONFIG_ANDROID_BINDERFS` disabled,
  `CONFIG_ANDROID_BINDER_DEVICES="binder"`), but nothing loaded it.
  `system/etc/modprobe.d/lumina-binder.conf` passes
  `devices="binder,hwbinder,vndbinder"` and
  `system/etc/modules-load.d/lumina-binder.conf` loads the module at boot, so
  `/dev/binder`, `/dev/vndbinder` and `/dev/hwbinder` exist on every boot.
- **Waydroid is preinstalled.** `packages.list` adds `waydroid`; `build.sh`
  enables Debian `trixie-backports` and installs `waydroid` (1.6.3 +
  `python3-gbinder` + `libgbinder1` + `libglibutil1`, built for trixie's
  Python 3.13) from there with `-t trixie-backports`, and enables
  `waydroid-container`. Android remains unavailable in the live session by
  design (runtime checks in `api.py`, `catalog.py`, `lumina-pkg android-setup`
  and `lumina-android`).
- **`android-setup` works end to end.** It loads `binder_linux` with all
  three device nodes when needed, prefers Debian backports (falling back to
  the signed `repo.waydro.id` repository with the existing key validation),
  runs `waydroid init -f` to download the Android system image and starts
  `waydroid-container`.
- **Compatibility status is honest and complete.** `/api/compat` reports
  `binder` only when binderfs is available or all three binder nodes exist,
  plus `binderfs`/`binderDevices`; `waydroidImage` requires the config and
  rootfs. `/api/readiness` and the Compatibility Centre report Android Ready
  only when Waydroid, the Android image and binder are present on an installed
  system. The Compatibility Wizard and Settings → Windows programs & Android
  show an overall Android support row and the Android system image state.
  `lumina-android` refuses the live session and checks all binder nodes.
- **Android display profile.** Settings → Windows programs & Android and the
  Compatibility Wizard offer an Android display profile selector. The
  "Samsung Galaxy S25 Ultra (phone)" profile runs Android apps in a
  phone-shaped window (19.5:9, sized to the screen) by setting Waydroid's
  `persist.waydroid.width`/`height` and the nested Weston window size; the
  window title becomes "Samsung Galaxy S25 Ultra".
- **Nested Weston runs without its panel.** `lumina-android` starts Weston
  with `[shell] panel-position=none`. Waydroid maximizes its window and sets
  the surface to the full output size; with Weston's 32px panel the maximized
  area was 32px shorter, Weston rejected the geometry (`xdg_wm_base` error 4),
  the Android composer crashed and the window stayed empty grey. A stale
  Waydroid session bound to an old Wayland display is now stopped and
  restarted instead of being reused.
- **Tests:** `tools/test-features.py` (+2), `tools/test-stage5.py`,
  `tools/test-cli-tools.py` (+1), `tools/test-updates-security.py` (+1).

## Final 1.1.1 docs sync and evidence redaction (27 December 2026)

- **Docs synced to the merged 1.1.1 numbers.** All 41 `fix/*` branches are
  merged into `1.1.1` (tip `85ebdab`). `bash tools/run-tests.sh` passes
  **1002 checks across 31 suites** at `85ebdab` (653 checks / 23 suites at
  `226bf53`, the 1.1 release state); the en/ur catalogue holds **2487 keys**
  each; the release gate reads **40 closed / 29 implemented but untested /
  2 pending hardware** (69 of 71 evidenced, 97.18%; 28 valid gate-evidence
  entries, 0 problems; 0 valid evidence records, 1 problem — the stale ISO
  build record). Updated `README.md` (status block now states `NOT READY FOR
  STABLE`), `KNOWN-ISSUES.md`, `FINAL_SYSTEM_REPORT.md`, `REPORT.md`,
  `CONTRIBUTING.md`, `docs/TECHNICAL-DELIVERABLES.md`, `release/README.md`,
  `release/RELEASE_STATUS.md`, `release/RELEASE_NOTES.md`,
  `release/RELEASE_NOTES_1.1.1.md`, `release/RELEASE_CHECKLIST.md`,
  `release/QA_MATRIX.md`, `release/BUILD_AND_ACCEPTANCE.md`,
  `release/ARTIFACT_MANIFEST.md`, `release/EVIDENCE_SCHEMA.md`,
  `release/VERIFICATION-1.1.1.md`, `release/MERGE-STATUS.md`,
  `release/RELEASE_RUNBOOK_1.1.1.md`, `release/evidence/README.md` and this
  changelog; regenerated `release/evidence/release-gate.json`/`.md`.
- **Test-VM password hashes redacted.** The two yescrypt hashes of the
  test-VM account in `release/evidence/install/calamares-session.log` and
  `release/evidence/install-diagnostic/calamares-session.log` are replaced
  with `[redacted-hash]` (working tree only; git history is not rewritten).

## Documentation corrections (27 December 2026)

- **Memory and endurance claims corrected.** The 2 h endurance run is
  `observed`, not a pass. The quiet window (18:00–19:14Z, 149 samples, 74 min)
  drifted from 914.2 to 983.2 MiB: OLS +36.8 MiB/h (95% CI ±6.2, R² 0.48),
  Theil–Sen +32.2 MiB/h, endpoint +69.0 MiB (+56.0 MiB/h). The whole-run
  linear trend of −316.95 MiB/h is dominated by test apps closing in the first
  ~45 min and is not evidence of memory being freed. The quiet rise is not
  monotonic (+68 MiB step at 18:12–18:13Z with 18–30% CPU, then decay and a
  slow climb; last 15 min flat), and it is not proven to be a leak (no
  per-process attribution, 74 min only; an 8 h+ run with per-process sampling
  is needed). Idle RAM is 72.8% (1436 MiB) vs 57.2% (1128 MiB) on 1.0 — about
  310–315 MiB more at idle. Docs updated: `KNOWN-ISSUES.md`,
  `FINAL_SYSTEM_REPORT.md`, `release/RELEASE_STATUS.md`,
  `release/RELEASE_NOTES.md`, `README.md`, `CHANGELOG.md`,
  `release/evidence/reliability/README.md`, `endurance-summary.md/.json`.
- **Runtime deep-test cases documented as not crashes.** Thunderbird's "window
  disappeared" on the installed system was a harness timing race (first-run
  window replaced during settle; process alive, main window on screen, closed
  cleanly via the API; on live it was a slow start on 2 GB). Android apps'
  "process not alive" is expected: Waydroid is not installed on a default
  install and `lumina-android` exits 1 with a notification to run Android setup
  in the Compatibility Wizard. Both are documented in `KNOWN-ISSUES.md`.

## 1.1 "Aurora" — final ISO build and validation (25 December 2026)

- **Final ISO built.** `E:\LuminaOS\Artifacts\LuminaOS-1.1-amd64.iso` —
  2,653,388,800 bytes, SHA-256
  `795b7ae8a3d0d2522d0d298500c66be047e2dddc68dc1acc414f4c3bf8160993`,
  manifest gitRevision `226bf531f3c5fbeed9d32e916b1178b696ef0e1c`, 2069
  packages, built 2026-12-25T21:33:18+0500. `.sha256` and `.manifest.json` sit
  alongside it; older builds (`2025-11-20`, `1fe92a0`, `42ed9f86`, `ea06af85`)
  are archived in `E:\LuminaOS\Artifacts\archive\`.
- **Installed-boot fix.** `GRUB_GFXMODE` now includes 1024x768 and
  `GRUB_GFXPAYLOAD_LINUX=keep` is set, so the installed system boots from disk
  to the greeter at 1024x768 instead of falling back to 640x480.
- **Installer shortcut cleanup.** `lumina-live-cleanup` removes
  `/home/*/Desktop/Install LuminaOS.desktop`, so the live installer shortcut no
  longer leaks into the installed desktop.
- **Store and Update Centre on installed systems.** The polkit
  `org.luminaos.pkg` action carries the `allow_gui` annotation, so Store
  install/remove and Update Centre authenticate correctly on installed systems.
- **Validated on the final ISO:** BIOS and UEFI live desktop
  (`tools/validate-guest.py` 38/38, Calculator opens, 65 apps); offline
  Calamares installation (37/37 jobs in 14 min 29 s at 2048 MB guest RAM);
  post-install boot from disk to the greeter at 1024x768 and the desktop;
  installation media removal; `tools/verify-installed-system.py` reports
  `ok: true`; UX checks F-02, F-08, F-09, F-10, F-11 and E-02, F-05 pass on
  the installed system.
- **Tests and gate (1.1 release state `226bf53` and branch `1.1.1`):**
  `bash tools/run-tests.sh` passes 1002 checks across 31 suites at `1.1.1`
  (`85ebdab`); 653 checks across 23 suites at `226bf53` (the 1.1 release
  state; see `FINAL_SYSTEM_REPORT.md`). `tools/release-gate.py` reports 71 checks with an honest
  three-number headline: **40 closed** (a recorded passing result exists),
  **29 implemented but untested** (code/spec exists, runtime test pending) and
  **2 pending hardware** (A-08 physical installation, C-11 battery behavior).
  69 of 71 checks have some recorded evidence (97.18%); of those, 40 are closed
  with a passing result and 29 are implemented but still waiting on a runtime
  test; 2 need physical hardware. The compatibility fields read 69 evidenced,
  2 pending, 0 failed (`NOT READY FOR STABLE`); `evidenced` means some recorded
  evidence exists — source-level or runtime — not a runtime pass. The 12
  runtime performance/reliability/endurance checks (C-01, C-02, C-03, C-05,
  C-06, C-07, C-08, C-10, D-07, D-08, D-09, D-12) are closed with passing
  results from runs on the installed system from this ISO (artifacts in
  `release/evidence/perf/` and `release/evidence/reliability/`); 31 checks
  remain `runtimePending` and the gate evidence holds 28 valid entries.
- **Post-ISO fixes on branch `1.1.1`.** Branch `1.1.1` carries the post-ISO
  fixes for the next build, which are **not** in the 1.1 ISO: `e52045d` (LUMI-61: surface swallowed backend error-handling failures),
  `ca6169d` (release test assertions for the final ISO docs), `713300d`
  (LUMI-60: localize UI strings, fix accessibility gaps, surface UI errors),
  `3109216` (LUMI-66: Task Manager Processes page blank fix), `1ab5885`
  (LUMI-67: Kali Terminal first-run sudo journal noise; misplaced greeter
  `lightdm_greeter_set_resettable()` call that logged a CRITICAL on every
  greeter start), `de889e3` (LUMI-71: separate desktop widget cards: tighter
  card shadow, wider gap), `9da96df` (LUMI-72: redesigned This PC and Trash
  desktop icons), `1327c82` (LUMI-71: match widget glass to the taskbar:
  translucent blurred glass), plus the merged `fix/*` branches:
  `fix/build-pool` `acf8c6d` (LUMI-88: document the offline build pool, log
  its status, record its checksum in the manifest), `fix/gate-honesty`
  `90fdf8b` (LUMI-80: release gate reports closed / implemented-untested /
  pending-hardware), `fix/ops-hardening` `ccdbbef` (LUMI-82: harden
  Operation Manager: save retry, bounded pool, watchdog, archive rotation,
  word-boundary scrubber, schema version), `fix/security-docs` `400186e`
  (LUMI-93: rewrite security docs with real threat model and enforcement
  status), `fix/lib-modules` `35eced7` (LUMI-89: harden remaining
  src/lib/lumina modules), `fix/a11y` `fe4a06f` (LUMI-95: accessibility
  audit and fixes: AT-SPI, labels, focus, contrast), `fix/ui-audit`
  `d140f04` (LUMI-99: fix UI blank states, swallowed errors and empty
  states), `fix/error-shape` `9754069` (LUMI-123: consistent API error shape
  (ok:false + error) and proper statuses), `fix/evidence-tooling` `61d7df2`
  (LUMI-91: map rewritten build revision, warn on unreachable gitRevision,
  reject gate verdict as evidence), `fix/claims-crashes` `a0e77d7` (LUMI-84:
  honest memory numbers and deep-test crash investigation),
  `fix/release-runbook` `313f4e4` (1.1.1 release runbook: merge, tag, build,
  sign, validate, publish), `fix/final-verify` `bd53e86`/`0931ea4` (1.1.1
  verification report and post-snapshot note), `fix/repo-polish` `18ef483`
  (LUMI-116: issue and PR templates, SECURITY.md link),
  `fix/reports-accuracy` `e25edfb` (LUMI-119: correct FINAL_SYSTEM_REPORT
  and REPORT against release evidence), `fix/arch-docs` `67ff10b` (LUMI-121:
  sync architecture docs and ADRs with current code), `fix/memory` `68ec1fb`
  (LUMI-97: memory analysis: idle RAM 57.2% -> 72.8% and quiet-period +37
  MiB/h, not a leak), `fix/test-audit` `36b8dc6` (LUMI-90: audit test suite
  and add behavioural checks), `fix/packaging-review` `5256fe1` (LUMI-108:
  fix .deb packaging versioning, contents, maintainer scripts and
  reproducibility), `fix/shell-perf` `e0b35b8` (LUMI-105: shell startup/idle
  performance: splash first, lazy API import, relaxed polling),
  `fix/installer-review` `5861d1e` (LUMI-102: Calamares installer config
  review: password policy, LVM, welcome, branding, patchers),
  `fix/urdu-guide` `23e0379` (LUMI-114: align Urdu user guide with English
  guide and real UI), `fix/release-notes` `4446510` (1.1.1 release notes
  draft), `fix/api-docs` `3da9c63`/`37aaf64` (LUMI-111: API.md audit and
  /api/app/open clarification), `fix/merge-dryrun` `13c6bb5`/`6b63eca`
  (LUMI-124: merge status table for fix/* branches), `fix/js-errors`
  `51fa401` (LUMI-120: handle promise rejections and remove console.error in
  shell UI JS), `fix/rtl-i18n` `53dfbe5` (LUMI-96: i18n fallback chain,
  plural forms and RTL bidi isolation), `fix/updates-review` `2fea8b8`
  (LUMI-103: harden update path: lumina-pkg, updates.py, APT, Update
  Centre), `fix/backup-review` `d896596` (LUMI-104: harden backup/restore
  and snapshot CLI), `fix/asset-audit` `f775f2b` (LUMI-122: losslessly
  recompress UI wallpapers and noise texture), `fix/code-quality` `eb39873`
  (LUMI-113: static code-quality scan; log silent excepts and drop unused
  imports in tools), `fix/real-tests` `4ee4c3a` (LUMI-86: add pytest API
  integration tests and mechanical security policy checks),
  `fix/runtime-hardening` `a15b9f5` (LUMI-87: harden AI request timeouts,
  supervise API server, log greeter errors), `fix/system-overlay` `483b4b8`
  (LUMI-101: harden system/ overlay: polkit, udev, autologin, display
  setup), `fix/boot-review` `4e22f43` (boot chain review: installed GRUB
  recovery entries, live hook mode, btrfs swap setup), `fix/infra-tail`
  `5c5abe9` (LUMI-92: harden build/infra helper scripts: atomic writes,
  timeouts, traversal, bounded threads), `fix/cli-audit` `a02f826`
  (LUMI-118: harden CLI tool error handling), `fix/api-hardening` `d17726d`
  (LUMI-83: harden api.py request pool, SSE reaper, rate buckets, imports,
  locks), `fix/api-auth` `fbbe16b` (LUMI-81: remove forgeable
  /api/auth/token bootstrap; inject token into shell pages),
  `fix/cross-review` `3510ec2`/`13183df`/`669c509` (LUMI-107: docs
  consistency pass and regenerated gate), `fix/secrets-scan` `2a579b4`
  (LUMI-112: secrets scan of tracked files and git history, report),
  `fix/docs-accuracy` `ff4f976` (LUMI-117: update ROADMAP, CONTRIBUTING and
  CODEOWNERS for the 1.1.1 state). `1.1.1` also includes master's
  release-state docs and evidence (merge `20d447e`); `master` is the release
  state (`226bf53` plus evidence, docs and tests only).
- **Boot chain review fixes (1.1.1).** Installed GRUB recovery entries
  (`/etc/grub.d/45_lumina_recovery`) now point at `/boot/vmlinuz-*` /
  `/boot/initrd.img-*` when `/boot` is on the root filesystem (and at
  `/vmlinuz-*` only for a separate `/boot` partition), pick the newest kernel
  (version-sorted) with the second newest as "previous kernel", and no longer
  call `recordfail`, which Debian's grub-mkconfig does not define. The live
  hook `system/usr/lib/live/config/2000-lumina` is executable in git so
  live-config can run it on a clean Linux checkout. `lumina-swap-setup` strips
  the btrfs subvolume suffix from the root source and sets `chattr +C` on a new
  swapfile. The live ISO GRUB menu adds 1366x768 to its mode list.

## 1.1 daily-driver work suite (this tree, unreleased)

- **Aurora lock screen (custom LightDM greeter).** The sign-in screen is now
  LuminaOS's own Cairo-drawn greeter (`/usr/libexec/lumina/lumina-greeter.py`,
  launched by the `/usr/libexec/lumina/lumina-greeter` wrapper and selected by
  `greeter-session=lumina-greeter` in `50-lumina.conf` and
  `60-lumina-session.conf`, with `/usr/share/xgreeters/lumina-greeter.desktop`):
  a frosted Aurora backdrop (`/usr/share/lumina/lock/aurora-lock.jpg`,
  regenerated by `tools/mk-lock-backdrop.py`) with slow drifting rose, violet
  and teal blooms, a large Inter clock and date, a glass sign-in card with the
  account's avatar (user image or monogram) inside a rose-violet-teal ring and
  a breathing halo, a time-of-day greeting, a glass password pill with a rose
  focus ring and glow, animated dots and caret, caps-lock hint, error shake and
  message, "Unlocking…" spinner, welcome fade, a "Locked" pill and keyboard
  layout chip (click to cycle when several layouts exist), multi-user avatar
  chips, restart / shut down buttons with tooltips and a confirm sheet (Esc
  cancels, Enter confirms), keyboard navigation (Tab / Shift+Tab, Enter, Space,
  Esc), real user avatars from LightDM, and a staggered entrance. It is driven
  through `liblightdm-gobject` via ctypes (no extra packages) and repaints only
  the regions that change (caret, colon, halo, field glow, status) with the
  backdrop+blooms cached at quarter resolution, so it stays smooth on software
  rendering (full frame ~26 ms, dirty-rect ticks 0.6-4.5 ms on the test VM).
  If the greeter exits non-zero for any reason the wrapper execs slick-greeter,
  so the account can always be unlocked; `lumina-autologin` and
  `lumina-live-cleanup` also pin `greeter-session` in `/etc/lightdm/lightdm.conf`
  (read after `lightdm.conf.d`) and `build.sh` / `packaging/build-packages.sh`
  install the greeter, wrapper, xgreeters entry and backdrop.
- **Lock screen first on boot, and a faster restart.** Installed systems now
  boot to the LightDM greeter (slick-greeter) and start the Lumina session
  only after the password: `lumina-autologin` regenerates
  `60-lumina-session.conf` without autologin, strips stray autologin lines
  from other drop-ins and removes the legacy `60-lumina-autologin.conf`; the
  live ISO still signs in as `lumina`, and `/etc/lumina/autologin-user` stays
  the explicit opt-in. The greeter is styled as a lock screen: centred account
  card with the user's name and password box (`greeter-hide-users=false`,
  `content-align=center`, `theme-name=Lumina-Lock`), the Aurora wallpaper, the
  Lumina mark as logo, Inter 11 and the clock. Boot is shorter: GRUB timeout 3s -> 1s
  (ISO 6s -> 3s), `snapd*`, `blueman-mechanism` and `e2scrub_reap` masked and
  `accounts-daemon`/`udisks2` left to D-Bus activation (snapd.seeded and
  blueman-mechanism were on the critical path to graphical.target), and the
  screen comes up at the host size from the start: `lumina-display-setup`
  starts `VBoxClient --vmsvga` from LightDM's display/greeter setup scripts
  and waits for the mode change, so the greeter and the desktop never show
  1024x768 and never resize mid-boot (no 1024x768 wallpaper cache miss).
  `lumina-session` starts the guest additions clients itself (display helper
  first, reusing the one LightDM started), runs the xfconf dock-shadow fix in
  the background and waits for xfwm4 with a short bounded poll instead of a
  fixed sleep. `lumina-shell` maps the Cairo splash before importing WebKit
  and creating any view, creates only the desktop WebKit view at boot, builds
  the top bar/dock/overlay/toast/perf views after the desktop's first paint,
  pre-warms the screen-sized wallpaper and blur cache in a background thread,
  and logs `[boot]` milestones to `~/.cache/lumina-shell.log`; `api.py`
  serialises the wallpaper/blur cache writes through a temp file so a racing
  request can never serve a half-written image.
- **Faster password → desktop.** The desktop curtain holds 320 ms and fades
  300 ms (was 900 + 420) and reports `boot-lifted` as soon as it is removed
  from the DOM (the two rAFs + 500 ms fallback cost ~0.9 s on llvmpipe); the
  shell creates the top bar/dock/overlay/toast/perf views after `boot-lifted`
  instead of 450 ms after `booted`, so their ~0.5 s creation no longer freezes
  the curtain fade; `lumina-session` starts the shell right after `xfwm4`
  instead of polling for the WM (the splash maps ~1.3 s later and is adopted
  if xfwm4 is late); the splash draws at ~12 fps once its entrance settles so
  the desktop page load and the API server get the CPU; `lumina-display-setup`
  caps its mode-change wait near 1 s and restores the CRTC when headless
  VirtualBox makes VBoxClient --vmsvga turn it off (preferred mode, re-checked
  in the background for ~20 s after the helper starts, so
  `xrandr --listmonitors` stays 1 and gamma/brightness keep working). On
  the boot side `systemd-user-sessions`
  and `ssh.service` are overridden without `After=network.target` (sshd
  listens on a wildcard socket) and `accounts-daemon` is left to D-Bus
  activation again, so NetworkManager no longer holds the session/greeter
  chain.
- **A world-class boot & splash experience ("First Light / Aurora").** The
  Lumina mark (`src/ui/img/apps/logo.svg`) is re-rendered as a jewel: multi-stop
  rose-to-crimson gradients per petal, a top-left specular sheen, soft inner
  shading and a luminous core, using only paths and gradients so it stays crisp
  at 16px (top bar), 48px (dock) and 128-256px (splash). The shell boot curtain
  (`SplashWindow` in `lumina-shell`) is a full Cairo composition scaled from
  screen height: midnight gradient with a breathing rose bloom and drifting
  violet/teal blooms, grain and vignette, a 16%-height mark with glow halo,
  orbiting light arc and masked light sweep, Inter wordmark, tracked
  "STARTING UP", a hairline comet bar and the "LuminaOS 1.1 · Aurora" footer,
  with staggered entrance choreography and a 420ms zoom-fade exit. The desktop
  `#boot` curtain mirrors the same composition, keeps the top bar and dock
  unmapped until the wallpaper is actually on screen, and sends `booted` only
  after the curtain has painted so the handoff is seamless. Plymouth and GRUB
  share the composition: `tools/gen-brand.sh` now calls
  `tools/brand-render.py` (Pillow + Inter) to render the baked 1920x1080
  Plymouth screen, logo/glow/comet sprites, the GRUB background and glass/rose
  9-slice panels; the Plymouth script theme animates the glow and comet and
  keeps the status/password prompts. `tools/run-tests.sh` stays green (391
  checks across 16 suites).
- **Preinstalled work apps.** The ISO now ships LibreOffice (Writer, Calc,
  Impress, Draw, GTK3, en-GB), Thunderbird, VLC, Evince, Simple Scan/SANE,
  GIMP, Transmission, FileZilla, Remmina (RDP/VNC), OpenSSH, Git,
  build-essential, Python pip/venv, Node.js/npm, vim, nano, tmux, htop, zip,
  CUPS + printer drivers + system-config-printer, BlueZ, pavucontrol,
  xdg-desktop-portal(-gtk), Samba/CIFS, exFAT/NTFS, OpenVPN/WireGuard, UFW,
  Intel/Realtek/Atheros/non-free firmware, Intel/AMD microcode, Wine/Wine64,
  Winetricks, binfmt-support and Weston.  `build.sh` enables `cups` and
  `bluetooth`, refreshes MIME/desktop caches.
- **File associations** for Office documents, PDF, video/audio, archives,
  Windows `.exe`/`.msi`, `mailto:`, torrents and RDP/VNC/SSH schemes in both
  `mimeapps.list` files.
- **Working Settings pages.** Printers (list, add, set default, remove,
  discover network printers), Bluetooth & devices (radio toggle, paired
  devices, connect/disconnect/remove, scan and pair), Sound (output device
  selector), Accounts (create with full name and password, change password,
  delete).  All privileged actions run through new validated `lumina-pkg`
  helper commands (`printer-setup|add|default|remove|uri`, `audio-devices`,
  `audio-sink`, `bt-setup|enable|disable|pair|connect|disconnect|remove`,
  `user-add|remove|passwd`); the API no longer calls `useradd`/`userdel`/
  `lpadmin` directly.
- **Android on X11.** New `lumina-android` launcher (nested Weston on X11,
  `.apk` install, app list), `android-setup` downloads the Waydroid image and
  registers the container service, Compatibility Wizard has an "Open Android
  apps" button and reports image/session state.
- **System Check.** New Start → System Check app (`lumina-app check`) backed
  by `GET /api/readiness`: grouped readiness report for System, Work, Media,
  Compatibility, Hardware and Security with hints for missing items.
- **API additions:** `/api/readiness`, `/api/printers/{add,default,remove,discover}`,
  `/api/audio/outputs`, `/api/audio/output/set`, `/api/users/{list,password}`,
  Bluetooth device actions on `POST /api/bt`, printer/Bluetooth setup in
  `/api/compat/setup`.  Tests, UI harness, UI audit cases and docs updated.

## 1.1 platform & release improvements (this tree, unreleased)

- **Unified local test runner** (`tools/run-tests.sh`) runs syntax checks and
  every suite: security, security policy, import smoke, features, platform,
  stages 2-6, QA pyramid, AI, installer, release, motion, Python performance
  and JavaScript performance.  CI, the release wrapper and the build docs now
  use it; the JS performance suite was updated for the new motion CSS/desktop
  startup timers and all 25 JS / 99 Python performance checks pass (389 checks
  total across 16 suites).
- **GPG-signed ISO support.** `tools/sign-iso.sh` creates and verifies a
  detached ASCII-armored `.asc` signature.  `build.sh` and
  `tools/build-release.sh` sign when `LUMINA_GPG_KEY` is set; CI imports an
  optional `GPG_PRIVATE_KEY` / `GPG_KEY_ID` and publishes the `.asc`.  The
  build manifest records `iso_gpg_signature`.
- **LUKS encryption in Calamares.** Added a complete
  `system/etc/calamares/modules/partition.conf` enabling LUKS in automated
  partitioning (LUKS1 for GRUB compatibility), offering ext4/btrfs/xfs, and
  installed `cryptsetup` + `cryptsetup-initramfs`.
- **btrfs snapshots.** New `lumina-snapshot` CLI, `snapshot-create` /
  `snapshot-delete` subcommands in the privileged `lumina-pkg` helper,
  `GET`/`POST /api/snapshots`, and a Settings → Storage → System snapshots
  card.  Snapshots are read-only subvolumes in `/.snapshots`, with validation
  of names and clear errors when the root is not btrfs.
- **Orca screen-reader support.** Added `orca`, `at-spi2-core`,
  `speech-dispatcher` and `espeak-ng`; removed the unconditional
  `NO_AT_BRIDGE=1` from `lumina-session`; added a `screenReader` setting with
  an Accessibility switch that starts/stops Orca at runtime and at login.
- **Flatpak / Wine / Waydroid improvements.** Flatpak operations now use the
  system-wide installation and Flathub remote (and the image pre-registers
  Flathub at build time), Wine setup exits non-zero instead of silently
  succeeding when installation fails, and Waydroid setup installs from its
  signed Debian repository instead of piping a remote script into `sh`
  (with `weston` for the nested-Wayland fallback).  `/api/compat` reports
  `sessionType`/`wayland`, and the Compatibility Wizard shows the Wayland
  requirement honestly.

## 1.1-acceptance UI follow-up (this tree, unreleased)

> **Later change:** the in-shell HTML lock overlay described in this entry was
> retired; session locking is now delegated to `light-locker` / the LightDM
> greeter (see `docs/security/SESSION-ISOLATION.md`).

- **An installed session now opens on the lock screen.** LuminaOS signs the
  desktop user in automatically (the live ISO depends on it), so the desktop
  used to appear with no password. `lumina-shell` now marks the overlay with
  `lock=1` when `lockOnStartup` is on and the session is not the live ISO; the
  overlay opens the Lumina lock layer and focuses the password field before
  the desktop is usable. The clock, wallpaper and account name come from the
  same session data as Super+L. Accounts gains a "Require password at
  startup" switch. The lock also keeps the keyboard: a first-boot Welcome
  window or an autostart app that maps behind it can no longer take focus,
  and the first password can be typed without clicking the field (WebKit
  gives the page focus after `showAuth()` and resets DOM focus to `<body>`;
  the page now refocuses on focus and routes stray keys into the field).
- **The boot curtain never drew on Debian 13.** `SplashWindow` called
  `cairo.Context.set_source_pixbuf()`, which pycairo does not have; the draw
  handler aborted every frame, so a fresh session showed a bare root window
  until WebKit painted (measured 10-25 s on the 2 GB acceptance VM). It now
  uses `Gdk.cairo_set_source_pixbuf`, goes true fullscreen (a positioned
  splash window was pushed below the top bar strut, leaving a strip of
  desktop visible), and with the startup lock the curtain stays up until the
  lock page reports its own first paint (`lock-ready`) rather than fading on
  the hidden desktop's paint; a 14 s safety still lifts it if the overlay is
  broken.
- **Selecting a wallpaper did nothing on the installed 1.0 desktop.** The
  client's `post()` sent no API token, so `/api/settings` and
  `/api/wallpaper/upload` answered 401 and the click handler discarded the
  failure. The 1.1 client sends `X-Lumina-Token`, fetches `/api/auth/token`
  once on the first 401 and retries.
- **Own pictures were misrouted when the path was not absolute.** A target
  like `~/Pictures/a.jpg` or `Pictures/a.jpg` fell into the bundled-name
  branch, so a name that does not exist was saved and the desktop kept the
  old background. `L.wallpaper()` now expands `~`, treats anything with a
  directory component as a file, and resolves relative paths against the
  home folder (Windows drive paths included for the test harness).
- **User pictures showed as broken thumbnails in the picker.** They were
  painted from token-protected `/api/fs/raw`, which an `<img>` cannot
  authenticate. A new open, cached `/api/wallpaper/preview` endpoint serves
  a 520x360 crop and is used by `/api/wallpapers`.
- **A missing wallpaper is now an error, not a silent no-op.**
  `set_settings` validates the target through `wallpaper_file()` and returns
  "That picture could not be found". `wallpaper_file()` also confines
  `user:` names to the wallpaper folder.
- **This PC icon artwork.** The grey bar became a monitor showing a miniature
  Lumina aurora wallpaper, with a coral power light and a proper stand. The
  Devices and drives view uses a new matching disk icon (`drive.svg`) for
  each drive instead of repeating the PC icon; `tools/gen-icons.py` generates
  both.
- **Renames finished.** Source root, both VirtualBox VMs/folders/configs, and
  the SSH key now use LuminaOS names; the VM still boots as `luminaos-pc`.
- Verified the full picker flow in Chromium against the real 1.1 API and a
  clean profile: bundled tile, Browse photos with a `~/Pictures/...` path,
  user thumbnail preview, invalid path error, and the desktop repainting over
  SSE. No failed requests.
- Tests: 146 pass (security 42, features 17, installer 8, release 7,
  motion 14, performance 58) plus the import smoke test.

## 1.1-acceptance UI repair (this tree, unreleased)

Booted the 1.1 acceptance VM at 1920x1080 and fixed the defects visible on
the first desktop (all reproduced in the live VM before and after the fix):

- **The shell rate-limited itself.** All GETs shared one 60/10s per-IP bucket,
  including the ~40 `<img>` requests the dock and desktop paint at login and
  the wallpaper image. Measured on the VM: 60x200 then 20x429 within 10s. The
  tail of the burst -- the icons and the wallpaper -- got 429, so WebKit drew
  its broken-image glyph in every dock/desktop button and the desktop went
  black. `/ui/*` is now unthrottled and icons/wallpapers/thumbnails/SSE use a
  separate 1200/10s `asset` bucket; data endpoints keep the 60/10s limit.
  Icons also retry a transient failure before falling back, and a wallpaper
  that never loads falls back to a gradient instead of a black screen.
- **The event streams starved ordinary requests.** Every one of the six shell
  windows opened its own `/api/events`, and every app window added another.
  WebKit allows six connections per host, so `/api/fs/places` and `/api/apps`
  could hang forever (no desktop icons, a dock with only one or two buttons).
  The desktop window now owns one stream and mirrors events to the other
  windows over a `BroadcastChannel`.
- **App windows and the shell crashed on WebKitGTK 2.54.** `Settings.set_cache_model`
  was removed in 2.46 and `set_allow_modaldialogs` was renamed to
  `set_allow_modal_dialogs`; either call raised `AttributeError` during window
  construction. All version-specific setters are probed with `hasattr`.
- **The first-run Welcome window painted only a small clipped box.** An endless
  transform animation on a filtered logo and the animated `background-clip:text`
  shimmer produced mis-sized composited layers on llvmpipe. Both effects were
  replaced with static equivalents (glow via `text-shadow`); the window now
  renders at its full 892x612 size with the footer buttons.
- **The dock could stay blank or show a single button after a shell restart.**
  The pill was permanently composited by `transform: translateX(-50%)` and
  gained its items after the first paint. It is now centred by a flex wrapper,
  and the shell periodically re-sends geometry/redraws its shell views so a
  missed first paint self-heals.
- Security suite: 42 tests (new asset-bucket regression test), import smoke,
  feature suite and JS syntax checks all pass.

## 1.1-hardening (this tree, unreleased)

Everything below was verified against the shipped 1.0.1 tarball
(FIXES-1.0.1.md) and the 1.1 feature tree, and is covered by
`tools/test-security.py`.

### Ported 1.0.1 fixes (were missing from the 1.1 tree)

| Fix | What it restores |
|---|---|
| autologin service | installed systems always reach the desktop |
| vboxadd handling + guest userspace | shared clipboard, drag & drop, auto-resize |
| polkit rules (etc + vendor) | timezone / hostname / service settings work |
| `priv_prefix()` | Store installs and System Update work (broken `sudo -n true` probe) |
| GPU renderer detection (120 s cache) | About panel shows llvmpipe/hardware; `/api/sys` 168 ms → 22 ms |
| WebKit tuning | WebGL off + DOCUMENT_VIEWER cache model (idle RAM −~440 MB) |
| network IP fallback | `nmcli` → `ip` → `hostname -I`; iproute2/iputils-ping in the image |
| display primary fallback | first connected output is primary when xrandr flags none |
| **GPU policy correction** | `NEVER` is never auto-selected in VMs (llvmpipe black-desktop bug) — the 1.1 tree had re-introduced it |

### Security rebuild

- `Access-Control-Allow-Origin: *` removed from all response paths; the
  origin is echoed only for the real UI (`_origin_allowed()`: loopback Host,
  same Origin, no cross-site Sec-Fetch, JSON-only POST bodies)
- POST auth inverted to **default-deny**; data GETs now require the
  per-boot token as well (headers, or `?token=` for SSE / `<img>` URLs)
- CSP hardened (`object-src 'none'`, `frame-ancestors 'none'`,
  `base-uri`/`form-action 'self'`); `X-Content-Type-Options: nosniff`
  everywhere
- request logging no longer writes query strings (SSE token hygiene)
- `/ui/` static serving confined with realpath + separator-safe prefix
- new `/api/app/open` launches built-in apps through execve with a
  validated id instead of `sh -c` via `/api/run`
- all remaining `shell=True` string commands in api.py converted to
  argument lists
- `lumina-pkg`: archive members checked before extraction
  (absolute/`..` refused, `--no-same-owner`), AppImages install to
  `~/.local/bin` under `sudo`, `mktemp -d` for macOS archive inspection
- `lumina-ctl` sends the per-boot token

### Client

- `lumina.js`: `get()` attaches the token and bootstraps it on first 401;
  SSE connects with `?token=`; new `tokenUrl()` for `<img>` endpoints;
  `L.app()` uses `/api/app/open`
- `lumina-app`: same WebKit hardening as the shell

### Engineering

- git is the single source of truth; releases are tags, not patch zips
- `tools/test-security.py` (41 tests) + `tools/test-import-smoke.py`
- CI: full test matrix on every push; reproducible ISO on every tag

### Dead/broken features found and fixed (second sweep)

- **Clipboard history was 100% non-functional**: nothing ever called
  `clipboard_add()`; the bash `lumina-clipboard-daemon` meant to record
  was never installed by build.sh — and it wiped the whole history file
  whenever the clipboard was empty, and used the opposite ordering of the
  API code.  The daemon is deleted; a Python `_clipboard_watcher()` now
  runs inside the shell process (opt-out via `LUMINA_CLIPBOARD=0`)
- clipboard storage hardened: 0600 file / 0700 dir (history can hold
  passwords), 8 KB per-entry cap, atomic writes, consecutive dedupe
- **the Settings "Delete" button crashed**: the UI sent the item index as
  a string (from a DOM id) and `clipboard_clear` compared `0 <= "0"` →
  TypeError → 500.  Indexes are now coerced with `int()`
- **"Copy top item" copied the oldest entry**: history/copy/clear are now
  consistent — index 0 is always the newest entry
- **`lumina-auto-updates.service` was doubly broken**: `ExecStart` used
  `&&`/`|` which systemd (not a shell!) passes to apt-get as literal
  arguments *and* build.sh never installed the units.  ExecStart now
  wraps in `/bin/sh -c` (and actually updates instead of `--dry-run`,
  with safe conffile handling), units are installed and the timer
  enabled
- `lumina-session` crash-supervisor backoff; audit log size-capped;
  guest validation + benchmark tools send the per-boot token

### UI repair sweep (third pass — "nothing happens" bugs)

Every fix below was a control that rendered correctly but did nothing when
used.  Verified statically: all inline scripts parse (`node:vm`), every
`/api/*` the UI calls exists (47 GET / 59 POST routes), and no lookup
targets an element id that the page never creates.

**Whole surfaces that were dead**

- **Task View was completely non-functional.**  `taskview.html` shadowed
  `window.Lumina` with `{}`, never loaded `js/lumina.js`, and called
  `window.parent.L`.  The shell also pushed raw `{cmd:"windows"}` JSON and
  waited for a `ready` message that has no handler.  Page rewritten to use
  the shared library, render token'd `/api/winthumb` previews, and
  activate / close / dismiss on Esc and click-outside; the shell now
  creates the window once, reuses it, guards its timer and pushes
  `send("windows", …)` events.
- **The performance overlay never updated.**  Same shadowing bug, and
  `_perf_tick` fed `{"cmd":"perf-tick",…}` straight into
  `evaluate_javascript` — which is not an expression — while sending
  absolute byte counters.  Page rewritten around `L.on('perf')`; the shell
  now emits `cpu/mem/disk/rx/tx/uptime` with per-interval network deltas.
- **File Explorer's right-click menu never opened.**  `itemMenu()` tested
  an undeclared `n`, so every contextmenu threw before building the menu.
  Replaced with `!multi`.

**Settings**

- the `display` page was defined **twice** in the `PAGES` object; the
  second definition won, so brightness, night light, theme, animation
  effects and the resolution auto-revert prompt were unreachable.  Merged
  into a single page: brightness, night light, theme, per-output
  resolution with a 12-second keep/revert prompt, animation effects.
- **Power page: five dead controls.**  Lock, Sleep, Restart, Shut down and
  "Turn off screen after" rendered with no handlers at all.  Wired to
  `/api/power` (with confirm dialogs for restart/shutdown) and to a new
  `blank` setting.
- **Bluetooth switch was fake** — hardcoded `true`, unwired, and
  `bt_get()` returned only `available`.  It now reports the real radio
  state, `POST /api/bt` toggles it through `rfkill`, and the switch reverts
  if the call fails.

**Window chrome and launcher**

- double-clicking a titlebar did nothing: `mousedown` *and* `dblclick`
  each sent a `maximize`, so the two toggles cancelled.  The `dblclick`
  handler is gone.
- titlebars rendered `<img src="">` (broken-image glyph) whenever an app
  passed no icon.
- Start / Launchpad launched unpinned apps **twice**: `overlay.launch()`
  calls `L.ui('dock-launch')` *and* `L.launch()`, and the dock's handler
  launched again.  `bounce()` is now separate from `launch()` and
  `dock-launch` only bounces.
- the dock's item click handler ran a bare `L.ripple;` property read where
  a ripple call was intended.
- the Control Centre's "Task view" tile had no click handler while every
  sibling tile did.
- `Super`+`L` / `Super`+`D` sent native `lock` / `desktop` messages the
  shell has no branch for; they now go through `/api/ui` like
  `lumina-ctl` does.

**Dialogs and editors**

- `L.dialog()` only honoured Enter/Escape when it had a text field, and the
  global Escape handler returns early — so modal confirmations could not be
  dismissed from the keyboard at all.  Every dialog now gets a
  capture-phase key handler, resolves exactly once, can be dismissed by a
  timer via `bg.close()`, and focuses its primary button.
- Notepad's `closeDoc()` treated **Cancel as "don't save"** and closed the
  tab (the cancel branch was an empty `if` stub).  Cancel and Escape now
  keep the tab open.
- toast banners could run their close animation twice (auto-timer plus a
  click), producing a negative margin and a stray hit-region update.

**Backend glue added for the above**

- `apply_blank()` (xset screensaver/DPMS) + `blank` setting default,
  applied at login and on change
- `bt_set()` and `POST /api/bt` (rfkill block/unblock), `bt_get()` now
  reports `enabled`

### Live boot + render sweep (fourth pass)

Booted the installed VM and rendered every shell/app surface again at 1920x1080
with a local API mock (`tools/ui-harness.py`, `tools/ui-shot.py`), then fixed:

- **Start / Search panels had a fixed 660 px height** — a short Pinned grid and
  two search results left hundreds of pixels of dead space.  The panel now fits
  the visible pane; only the scrolling All-apps list keeps the full height.
- **Control Centre's five quick tiles overflowed a four-column grid**, leaving
  "Power" alone on a second row.  All five now share one uniform row, and
  "Task view" uses the same icon-and-label markup as its neighbours.
- **The notification calendar always drew 42 cells**, so months that need only
  five weeks had a sixth row clipped by the panel.  It now draws whole weeks
  only.
- **Dock tooltips were painted over the open Start menu / Launchpad** (the dock
  is a separate always-on-top window).  Tooltips are suppressed while an
  overlay owns the screen.
- **The Performance overlay was unreachable** — no keybinding, desktop entry or
  `lumina-ctl` verb existed.  `Super+P` now toggles it.
- **Alt+Tab's switcher sent an unimplemented `window_action("present")`**, so
  Enter did nothing.  `present` now restores and activates the window, and
  `activate` also unminimises it.
- **Opening Launchpad before `/api/apps` resolved left a permanently empty
  grid**; the open surface now re-renders when the list arrives.
- **Four apps had no icon in the UI icon set** (Compatibility Wizard, Install,
  Kali Terminal, First-run setup) and fell back to a generic white document.
  Original SVGs were added to `tools/gen-icons.py`; Kali Terminal now has its
  own `.desktop` icon so it is no longer identical to Terminal.
- removed a duplicated `reduce-motion` class toggle in `applySettings()`.

## 1.1 (as shipped, before this tree)

- lumina-terminal, Kali terminal integration, waydroid/compat tooling
- GRUB safe-graphics recovery entry, installer desktop entry
- clipboard history, auto-updates timer, notification rules
- ⚠ missing all 1.0.1 fixes listed above; wildcard CORS on the API
