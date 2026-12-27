# Known Issues and Limitations (honest disclosure)

**Updated:** 27 December 2026. Every unchecked release gate is disclosed here,
never hidden behind a "stable" label (Master Plan section 53, Assessment section 24).

## Release status
LuminaOS 1.1 is **not a stable release**. The canonical source tree passes
`tools/run-tests.sh` (1002 local checks across 31 suites on branch `1.1.1` at
`85ebdab`; 653 checks across 23 suites at `226bf53`, the 1.1 release state —
see `FINAL_SYSTEM_REPORT.md`), and the
final ISO `795b7ae8` (gitRevision `226bf53`, 2,653,388,800 bytes, 2069
packages, built 2026-12-25T21:33:18+0500) was built and validated in
VirtualBox: BIOS and UEFI live desktop (`tools/validate-guest.py` 38/38,
Calculator opens, 65 apps), offline Calamares install (37/37 jobs in 14 min
29 s at 2048 MB guest RAM), post-install boot from disk to the greeter at
1024x768 and the desktop, media removal, `tools/verify-installed-system.py`
`ok: true`, and UX checks F-02, F-08, F-09, F-10, F-11 and E-02, F-05 on the
installed system. The release gate's honest headline is three numbers:
**40 closed** (a recorded passing result exists), **29 implemented but
untested** (code/spec exists, runtime test pending), and **2 pending
hardware** (A-08 physical installation, C-11 battery behavior). 69 of 71
checks have some recorded evidence (97.18%); of those, 40 are closed with a
passing result and 29 are implemented but still waiting on a runtime test;
2 need physical hardware. The gate's compatibility fields read 69 evidenced,
2 pending, 0 failed (`NOT READY FOR STABLE`); `evidenced` there means some
recorded evidence exists — source-level or runtime — not that every check
has a passing runtime result.

**Release state:** `master` is the release state — the final ISO `795b7ae8`
(gitRevision `226bf53`) plus evidence, documentation and test updates only.
Branch `1.1.1` carries the post-ISO fixes for the next build, which are
**not** in the 1.1 ISO: `e52045d` (LUMI-61: surface swallowed backend error-handling failures),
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
evidence (merge `20d447e`).

The 12 runtime performance/reliability/endurance checks (C-01, C-02, C-03,
C-05, C-06, C-07, C-08, C-10, D-07, D-08, D-09, D-12) are closed with passing
results from runs on the installed system from the final ISO
(`release/evidence/perf/`, `release/evidence/reliability/`); 31 checks remain
`runtimePending` — 29 are implemented but still waiting on a runtime test, and
2 (A-08, C-11) need physical hardware.

**Runtime deep test** (report `LUMI-63`,
`~/.capy/artifacts/captain-captain/reports/LUMI-63.md`): on the installed
system 58/65 apps pass, 28/28 Settings pages pass, and notifications, search,
Start, Control Centre and the command palette pass; on the live session 53/65
apps pass (the 12 live fails are slow-start / harness-limit cases on the 2 GB
live VM, no crashes). The one real shipped defect found is listed below; the
two deep-test cases that look like crashes (Thunderbird's window disappearing
and the Android apps process not staying alive) are investigated in
"Memory, endurance and the runtime deep test" below — neither is a crash.

## Known issues in the shipped 1.1 ISO (fixed on branch `1.1.1`)

- **Task Manager -> Processes page is blank in the 1.1 ISO (`795b7ae8`).**
  The row renderer inside `R.proc` in `src/ui/apps/taskmgr.html` was named
  `tr`, shadowing the `tr()` translation helper, so every poll threw a
  `TypeError` and no process rows rendered. Fixed on branch `1.1.1`
  (`3109216`); not in the shipped ISO; will ship in the next build.
- **Kali Terminal first-run sudo journal noise.** `lumina-terminal --kali`
  ran `sudo` without a TTY to install `/usr/local/bin/kali-tools`, adding
  `pam_unix(sudo:auth)` error lines to the journal on first launch. Fixed on
  branch `1.1.1` (`1ab5885`): the helper is written to `~/.local/bin` with no
  sudo; not in the shipped ISO.
- **Greeter CRITICAL log line.** A misplaced
  `lightdm_greeter_set_resettable()` call in
  `system/usr/libexec/lumina/lumina-greeter.py` logged a CRITICAL on every
  greeter start. Fixed on branch `1.1.1` (`1ab5885`); not in the shipped ISO.

## Memory, endurance and the runtime deep test (honest numbers)

- **2 h endurance run (C-10, D-12) — `observed`, not a pass.** On the installed
  1.1 system (final ISO `795b7ae8`, 2048 MB / 2 vCPU) the quiet window
  18:00–19:14Z (149 samples, 74 min) drifted from 914.2 to 983.2 MiB: OLS
  **+36.8 MiB/h (95% CI ±6.2, R² 0.48)**, Theil–Sen +32.2 MiB/h, endpoint
  +69.0 MiB (+56.0 MiB/h). The whole-run linear trend of −316.95 MiB/h is
  dominated by the first ~45 min, when the performance/UX test apps closed
  (1413.3 → 914.3 MiB), and is not evidence of memory being freed. The quiet
  rise is not monotonic: a +68 MiB step at 18:12–18:13Z with 18–30% CPU
  (unidentified background activity; the sampler records no per-process data),
  then decay to ~942 MiB by 18:24Z and a slow climb to 983.2 MiB; the last
  15 min were flat (−3.2 MiB/h). Processes (140–144) and FDs (4480–4640)
  stayed flat, and the run ended 430 MiB below its start. **This is not proven
  to be a leak** — there is no per-process attribution and only 74 min of quiet
  data; an 8 h+ run with per-process sampling is needed. The run must not be
  described as showing flat or non-growing memory.
- **Idle RAM is up from 1.0.** 72.8% used (1436 MiB of 1974 MiB, 537 MiB
  available) balanced and 74.0% (1460 MiB) low-power, versus 57.2% (1128 MiB)
  on 1.0 — about 310–315 MiB more at idle, because 1.1 runs 23 lumina/WebKit
  processes (PSS 1136.7 MiB) against 6 on 1.0 (159.5 MiB). On a 2 GB VM this
  leaves ~537 MiB available and 1.1 swaps (315 MiB swapped at the environment
  snapshot); the low-memory test (D-07) exercised that headroom.
- **Runtime deep-test cases that are not crashes** (report `LUMI-63`):
  - **Thunderbird (installed): "window disappeared before check" — harness
    timing race, not a crash.** The harness matched a Thunderbird window at
    5.9 s; Thunderbird's first-run window was replaced during the settle
    period, and the harness's 6 s re-check did not match the replacement. The
    process stayed alive (pid 61573, RSS 350 MB), the screenshot shows the
    Thunderbird main window on screen, and the harness then closed it through
    the API and the process exited cleanly (`processGoneAfterClose: true`). No
    LuminaOS defect is confirmed. Contributing observation: `/api/windows`
    returns `[]` when the shell's GTK main loop is busy for more than 5 s
    (`run_main` timeout in `lumina-shell` → `S.windows()` returns `None` →
    the API returns an empty list), which can make automation believe windows
    disappeared; in the same run Blender was reported closed while its window
    stayed on screen with a "Save changes before closing?" dialog. Under
    investigation as a follow-up (not fixed in 1.1.1).
  - **Thunderbird (live): no window within 60 s, process alive — slow start
    on the 2 GB live session**, the same category as GIMP, Kdenlive, Krita
    and LibreOffice on live; not a crash.
  - **Android apps (`lumina-android.desktop`): "process not alive" — expected
    on the 1.1 ISO, where Waydroid is not installed.** The 1.1 ISO does not
    include Waydroid (`validate-guest-installed.json`: `waydroid: False`);
    `src/bin/lumina-android` checks `command -v waydroid` and exits 1 with the
    notification "Android support is not installed — Open Compatibility Wizard
    to set up Waydroid." On branch `1.1.1` Waydroid is preinstalled from
    Debian `trixie-backports`, the kernel `binder_linux` module is loaded at
    boot with `/dev/binder`, `/dev/vndbinder` and `/dev/hwbinder`, and the
    Compatibility Wizard's "Set up Android support" downloads the Android
    system image (about 1 GB) and initialises Waydroid. Android support is
    still experimental and unavailable in the live session by design. Not a
    crash.

## P0 / release-blocking work still pending
- **Physical hardware validation** — A-08 (physical installation) and C-11
  (battery behavior) are the 2 pending-hardware gate checks; they require real
  hardware and remain pending. Wi-Fi, Bluetooth, suspend/resume, battery/AC
  events, backlight keys and printers have not been exercised on real laptops;
  the hardware certification DB has no verified records yet. No physical
  hardware or battery testing has been performed.
- **Runtime security validation** — polkit prompts, light-locker crash/VT-switch,
  live/install cleanup, and API token/session isolation on the booted image
  (the B checks are implemented but untested; runtime verification is pending).
- **GPG-signed release artifact** — signing/verification tooling exists, but no
  signed ISO has been published.
- **Debian guest test re-run** — the last full `tools/run-tests.sh` run on
  Debian 13 was 389 checks before the final fix rounds; re-run it on the
  installed 1.1 system.
- **Guest validation of remaining features on the final ISO** — LUKS, btrfs
  snapshots, Orca, Waydroid, CUPS printing, Bluetooth pairing, audio output
  switching, user creation, Wine and the daily-driver application launch flows
  were not exercised in the final ISO validation.

## Known architectural limitations
- Native X11/GTK applications are not sandboxed; per-app camera/mic permissions
  are not enforceable (listed honestly in the Privacy Centre).
- Wayland is not implemented; X11 + XRender compositing is the supported path
  (`docs/GRAPHICS-COMPATIBILITY.md`).
- Secure Boot is not claimed as tested; the Security Centre reports the
  firmware state accurately.
- Android (Waydroid) is experimental: Waydroid and Weston are preinstalled
  (from Debian `trixie-backports`) and the kernel binder module loads at boot,
  but the Android system image is downloaded by "Set up Android support" and
  Android is unavailable in the live session by design; disabled with an
  explanation when unsupported.
- Windows (Wine) compatibility is best-effort; no application profiles are
  marked Verified until tested and recorded in the Compatibility Centre.
- AI Assistant is optional; cloud chat needs a user-supplied Nous Portal API
  key and never executes actions without explicit confirmation.
- Full-screen screen magnification is partial (`xmag` window only).
- Reproducible binary builds are not yet verified; manifests record source
  revision, build time and SBOM for comparison.
- Endurance milestones (8/24/72 h) and the remaining LuminaBench families
  (BootBench, LoginBench, LaunchBench, FrameBench, SearchBench, StoreBench,
  RecoveryBench, BatteryBench, SuspendBench, StabilityBench) require a declared
  reference machine and are reported Pending until measured; the 2 h endurance
  run and the balanced/low-power IdleBench, MemoryBench and FileBench profiles
  were measured on the installed VM from the final ISO
  (`release/evidence/perf/`, `release/evidence/reliability/`), and application
  launch and frame consistency were measured by the separate launch/frame
  probes (C-07, C-08).
- **API token boundary is the user account, not the process.** The old
  `GET /api/auth/token` bootstrap (which handed the token to any request with
  forgeable browser same-origin headers) has been removed and now returns
  `404`. `lumina-shell` and `lumina-app` inject the per-session token into
  their own WebKit pages as `window.__LUMINA_TOKEN__` (restricted to the
  loopback origin), and native clients (`lumina-ctl`, tools) read the `0600`
  token file. This protects against other local users, cross-site pages and
  DNS rebinding. It is **not** a boundary against processes of the same user:
  they can read the `0600` token file (or inspect the shell's WebKit
  processes) by design. Tokenless pixel routes (`/api/icon`, `/api/fs/thumb`,
  wallpapers, window icons) still accept forgeable same-origin headers for
  `<img>`/CSS consumers; they are confined to pixel data and never expose the
  token. Future hardening: a per-user Unix socket with `SO_PEERCRED` for
  native clients.
- **Native GTK/X11 applications stay English.** The shell, all 26 Lumina pages,
  notifications, Store/Security/Privacy backend strings and the 23 desktop
  entries are localized through the 2527-key `en.json`/`ur.json` catalogue
  (RTL + Nastaliq), but native apps (Terminal, GTK dialogs, package names and
  command output) keep their own English interface.

## Hardware and firmware gaps (honest disclosure)
- **Firmware packages shipped:** `firmware-linux-nonfree` (pulls
  `firmware-misc-nonfree` + `firmware-amd-graphics`), `firmware-iwlwifi`,
  `firmware-realtek`, `firmware-atheros`, `firmware-brcm80211`,
  `firmware-sof-signed`, `firmware-intel-graphics`, `firmware-intel-sound`,
  `firmware-intel-misc`, `firmware-mediatek`, `firmware-cirrus`,
  `firmware-nvidia-gsp`, `firmware-linux-free`, plus `intel-microcode`,
  `amd64-microcode` and `iucode-tool`.
- **Firmware not shipped (size or niche):** `firmware-qcom-soc` (~305 MB
  installed, ARM laptops), `firmware-nvidia-tesla-535-gsp` (server GPUs),
  `firmware-b43-installer` (needs network during install), printer/scanner
  firmware and TV-capture firmware. Install them from Debian `non-free-firmware`
  if a device needs them.
- **Physical hardware is still unverified** (see P0 above): Wi-Fi, Bluetooth,
  battery/AC events, backlight keys, suspend/hibernate and touchpad gestures
  have not been exercised on a real laptop. The VirtualBox VM has no touchpad
  (only a tablet/mouse), no cpufreq driver and no hardware backlight, so
  touchpad toggles, CPU governor changes and `brightnessctl` paths are covered
  by unit tests and the API contract, not by VM hardware.
- **Touchpad controls** cover libinput tap-to-click, natural scrolling,
  disable-while-typing and scroll method (two-finger/edge/both); multi-finger
  gesture daemons (three-finger workspace swipe, pinch zoom) are not shipped.
- **Brightness** uses `brightnessctl`/sysfs backlight when present, otherwise
  xrandr software dimming, which needs an active CRTC. On a headless VM boot
  with no CRTC the API now reports an explicit error instead of pretending the
  level changed.
- **Urdu keyboard:** Debian xkb-data has no `ur` symbols file; LuminaOS ships a
  small `/usr/share/X11/xkb/symbols/ur` wrapper around `pk(urd-phonetic)` and
  registers it in `evdev.xml` at build time, falling back to `us,pk`/`pk` when
  the wrapper is not installed.
- **Time sync:** `systemd-timesyncd` is installed and enabled by `build.sh`;
  the old Nov-20 VM image predates it.

## Release gate and evidence tooling
- `tools/release-gate.py` labels every check with an `evidenceLevel`
  (`source`, `runtime`, `source+runtime`, `none`), a `runtimePending` flag and a
  `readiness` bucket (`closed`, `implemented_untested`, `pending_hardware`), so
  source-verified checks are no longer presented as runtime passes. The honest
  headline is three numbers — **40 closed**, **29 implemented but untested**,
  **2 pending hardware** — while the compatibility fields read 69 evidenced,
  2 pending, 0 failed (`NOT READY FOR STABLE`, 31 runtimePending). `evidenced`
  only means some recorded evidence exists (source-level or runtime); 69 of 71
  checks have some recorded evidence (97.18%). Runtime checks are resolved from
  validated evidence in `release/evidence/gate-evidence.json` (keyed by
  requirement, with the ISO SHA-256 and a real artifact) and from validated,
  fresh evidence records in `release/evidence/records/` (schema:
  `release/EVIDENCE_SCHEMA.md`); a `fail` overrides a `pass`, and stale or
  invalid records are rejected and listed.
- `tools/evidence.py validate` checks every record; `tools/evidence.py record`
  writes a schema-valid record with the current revision, host facts and
  artifact hash. The gate currently reads 28 valid gate-evidence entries; the
  ISO build record (`release/evidence/records/iso-build-2026-12-25.json`) is
  reported stale on this branch because its recorded revision `226bf53` is the
  pre-rewrite hash of `591c482` (same tree) and the 1.1.1 post-ISO fixes
  changed source after the ISO was built, so A-01 is evidenced from
  `gate-evidence.json` (keyed to the ISO SHA-256). The 2 pending checks are
  A-08 (physical installation) and C-11 (battery behavior).
- The package check note records that 6 `.deb` packages were built on Debian 13
  (`release/evidence/package-sha256.txt`); runtime install evidence is still
  pending.

## Verification approach
Run `python3 tools/release-gate.py` to see the full 71-check status with check
IDs, evidence levels, readiness buckets (`closed`, `implemented_untested`,
`pending_hardware`) and evidence paths; pending items are listed explicitly.
Run `python3 tools/evidence.py validate` to validate evidence records.
