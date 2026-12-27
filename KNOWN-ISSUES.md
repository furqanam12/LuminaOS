# Known Issues and Limitations (honest disclosure)

**Updated:** 27 December 2026. Every unchecked release gate is disclosed here,
never hidden behind a "stable" label (Master Plan section 53, Assessment section 24).

## Release status
LuminaOS 1.1 is **not a stable release**. The canonical source tree passes
`tools/run-tests.sh` (653 local checks across 23 suites at `226bf53`), and the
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
**not** in the 1.1 ISO: `e52045d` (surface swallowed backend error-handling
failures), `ca6169d` (release test assertions for the final ISO docs),
`713300d` (localize UI strings, fix accessibility gaps, surface UI errors),
`3109216` (Task Manager Processes page blank fix), `1ab5885` (Kali Terminal
first-run sudo journal noise; misplaced greeter
`lightdm_greeter_set_resettable()` call that logged a CRITICAL on every
greeter start), `de889e3` (separate desktop widget cards: tighter card
shadow, wider gap), `9da96df` (redesigned This PC and Trash desktop icons),
and `1327c82` (match widget glass to the taskbar: translucent blurred glass).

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
live VM, no crashes). The one real shipped defect found is listed below.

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

## P0 / release-blocking work still pending
- **Physical hardware validation** — A-08 (physical installation) and C-11
  (battery behavior) are the only pending gate checks; they require real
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
- Android (Waydroid) is experimental and gated on kernel binder, Weston and an
  installed system; disabled with an explanation when unsupported.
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
- **API token bootstrap is not a local-process boundary.** `GET /api/auth/token`
  is gated only by browser same-origin headers (`Sec-Fetch-Site: same-origin` or
  a matching `Referer`), which stops cross-site pages and DNS rebinding, and the
  token file is `0600` so other OS users cannot read it from disk. However, any
  local process of the same user — or any local process that forges the header
  (for example `curl -H 'Sec-Fetch-Site: same-origin'`) — can fetch the session
  token. Planned fix: a per-user Unix socket with `SO_PEERCRED` (or equivalent)
  for token bootstrap and native clients.
- **Native GTK/X11 applications stay English.** The shell, all 26 Lumina pages,
  notifications, Store/Security/Privacy backend strings and the 23 desktop
  entries are localized through the 2,300+ key `en.json`/`ur.json` catalogue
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
