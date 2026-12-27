# LuminaOS 1.1 QA matrix

Status legend: **Source-pass** = automated source validation passed. **Guest-pass** = verified on the final ISO `795b7ae8` (gitRevision `226bf53`, 2,653,388,800 bytes, SHA-256 `795b7ae8a3d0d2522d0d298500c66be047e2dddc68dc1acc414f4c3bf8160993`, built 2026-12-25T21:33:18+0500). **Partial** = partly verified on the final ISO. **Guest-pending** = not yet verified on a booted 1.1 ISO.

| ID | Area | Test case | Expected result | Status |
|---|---|---|---|---|
| BUILD-01 | Build | Build source on Debian/Ubuntu x86-64 | `LuminaOS-1.1-amd64.iso` created | Guest-pass — ISO `795b7ae8` built with `build.sh` (2069 packages) |
| BUILD-02 | Build | Verify ISO checksum | `sha256sum -c` passes | Guest-pass — `795b7ae8…0993` matches `.sha256` |
| TEST-00 | Automation | `tools/run-tests.sh` | 1002 checks pass across 31 suites at `1.1.1` (`85ebdab`); 653 checks pass across 23 suites at `226bf53` (the 1.1 release state) | Source-pass |
| TEST-01 | Automation | `tools/test-features.py` | 49/49 pass | Source-pass |
| TEST-02 | Automation | `tools/test-installer.py` | 17/17 pass | Source-pass |
| TEST-03 | Automation | `tools/test-performance.py` | 154/154 pass | Source-pass |
| TEST-04 | Automation | `tools/test-performance.js` | 30/30 pass | Source-pass |
| TEST-05 | Automation | `tools/test-pyramid.py` (journeys, endurance, gate, evidence reader) | 29/29 pass | Source-pass |
| BOOT-01 | Live ISO | Standard GRUB entry | Boots to usable desktop | Guest-pass — BIOS and UEFI live desktop; `validate-guest.py` 38/38; Calculator opens; 65 apps |
| BOOT-02 | Live ISO | Safe-graphics GRUB entry | Boots to usable desktop with `nomodeset` | Guest-pending — not exercised on the final ISO (gate D-10 source-evidenced only) |
| BOOT-03 | Live ISO | Automatic sign-in | User `lumina` signed in | Guest-pass — live session auto-login `lumina` on both BIOS and UEFI boots |
| UI-01 | Desktop | Installer shortcut | Shows “Install LuminaOS” and launches Calamares | Partial — shortcut present in the live session (`validate-guest.py` 38/38); launching Calamares from the shortcut not separately recorded |
| UI-02 | Shell | Dock/top bar/Control Centre | Render and respond correctly | Guest-pass — top bar, dock, desktop icons, widgets and Welcome render; Calculator launches; keyboard navigation opens Start, Control Centre, Files, Settings and Task view (F-08) |
| INST-01 | Installer | Full installation to virtual disk | Completes without error | Guest-pass — offline Calamares install, 37/37 jobs in 14 min 29 s at 2048 MB guest RAM |
| INST-02 | Installed boot | Boot from installed disk | Boots without ISO | Guest-pass — media removed; boots from disk to the greeter at 1024x768 and the desktop |
| INST-03 | Recovery | Installed safe-graphics entry | Present in GRUB and boots | Guest-pending — not exercised on the final ISO |
| SETUP-01 | First run | Setup opens on first installed login | Opens exactly once | Partial — first-run setup wizard opened on first installed login; exactly-once behavior not re-verified |
| SETUP-02 | First run | Account and system setup | Password, hostname, timezone and appearance apply | Guest-pending |
| SETUP-03 | First run | Completion marker | `setup-complete` exists; wizard does not reopen | Guest-pending |
| PERF-01 | Performance | Balanced preset | Effects restored | Guest-pass — balanced preset restored and measured on the installed system (gate C-02 evidenced; `release/evidence/perf/luminabench-balanced.md`) |
| PERF-02 | Performance | VM / low-power preset | Effects reduced, compositor remains on | Guest-pass — low-power preset applied and measured on the installed system (gate C-03 evidenced; `release/evidence/perf/luminabench-lowpower.md`) |
| PERF-03 | Performance | Idle benchmark | Baseline and low-power JSON archived | Guest-pass — 1.0 baseline and 1.1 balanced/low-power JSON archived (gate C-01/C-02/C-03 evidenced; `release/evidence/perf/`) |
| A11Y-01 | Accessibility | UI scale | Built-in apps scale; shell input regions remain correct | Guest-pending |
| A11Y-02 | Accessibility | High contrast | Text and borders readable | Guest-pending |
| A11Y-03 | Accessibility | Strong focus | Keyboard focus clearly visible | Guest-pending |
| A11Y-04 | Accessibility | Keyboard navigation | Tab / Enter / Space work in common controls | Guest-pending — full keyboard traversal recorded under gate F-08; accessibility-specific checks not exercised |
| CMD-01 | Command palette | Ctrl+K | Palette opens | Guest-pending |
| CMD-02 | Command palette | Search and keyboard selection | Results filter and launch correctly | Guest-pending |
| FILE-01 | Files | Undo / redo | Reversible operations restore state | Guest-pending |
| FILE-02 | Files | Split view | Independent navigation and drag/drop copy | Guest-pending |
| FILE-03 | Files | Conflict dialog | Keep both / Replace / Skip behave correctly | Guest-pending |
| FILE-04 | Files | Archives | ZIP/TAR extract; ZIP create | Guest-pending |
| FILE-05 | Files | Permissions | Octal mode reads and applies | Guest-pending |
| FILE-06 | Files | Address editing | Ctrl+L and click-edit navigate correctly | Guest-pending |
| NOTIF-01 | Notifications | Action buttons | Actions run and notification clears | Guest-pending |
| NOTIF-02 | Notifications | Snooze | Banners silenced for 15 minutes | Guest-pending |
| NOTIF-03 | Notifications | Quiet hours | Overnight schedule works | Guest-pending |
| NOTIF-04 | Notifications | App rules | Normal / Silent / Off honored | Guest-pending |
| COMPAT-01 | Compatibility | Wizard checks | Environment status accurate | Guest-pending |
| COMPAT-02 | Compatibility | Wine setup | Wine initializes and settings open | Guest-pending |
| COMPAT-03 | Compatibility | Flatpak / Store | Store opens from wizard | Guest-pending |
| COMPAT-04 | Compatibility | Waydroid guard | Live session reports unsupported | Guest-pending |
| REL-01 | Release | Sign-off | All blocking items resolved or accepted | Pending — gate `NOT READY FOR STABLE` (40 closed, 29 implemented but untested, 2 pending hardware; 69 of 71 have some recorded evidence, 97.18%; compatibility fields: 69 evidenced, 2 pending, 0 failed; pending hardware: A-08, C-11) |

## Verified on the final ISO (`795b7ae8`)

These release-gate checks are evidenced with artifacts from runs on the final ISO (see `release/evidence/release-gate.md`):

| Check | Requirement | Result |
|---|---|---|
| A-01 | Clean build succeeds | Evidenced — ISO `795b7ae8`, gitRevision `226bf53`, 2069 packages |
| A-04 | BIOS boot verified | Evidenced — live desktop, `validate-guest.py` 38/38, Calculator opens |
| A-05 | UEFI boot verified | Evidenced — live desktop, `validate-guest.py` 38/38, Calculator opens |
| A-06 | Live desktop functional | Evidenced — 65 apps, Calculator opens |
| A-07 | Installation to disposable disk verified | Evidenced — 37/37 jobs in 14 min 29 s at 2048 MB |
| A-09 | Offline installation verified | Evidenced — network adapter removed during install |
| A-10 | Post-installation boot verified | Evidenced — greeter at 1024x768, desktop |
| A-11 | Live-session defaults absent from installed system | Evidenced — `verify-installed-system.py` `ok: true` |
| A-12 | Correct personal account created | Evidenced — `furqan` uid 1000, no `lumina` user |
| A-13 | Installation media removal verified | Evidenced — ISO detached, boots from disk |
| C-01 | 1.0 baseline recorded | Evidenced — 1.0 ISO `16a8802f` live VM baseline archived |
| C-02 | 1.1 Balanced benchmark recorded | Evidenced — LuminaBench balanced on the installed system |
| C-03 | 1.1 Low-power benchmark recorded | Evidenced — LuminaBench low-power on the installed system |
| C-05 | Idle CPU documented | Evidenced — 60 s `/proc/stat` idle probe |
| C-06 | Memory documented | Evidenced — memory/PSS snapshot on the installed system |
| C-07 | Application launch times measured | Evidenced — 8 apps, cold/warm |
| C-08 | Frame consistency measured | Evidenced — 6 animations × 2 profiles |
| C-10 | Long-duration memory behavior evaluated | Evidenced — 2 h endurance run |
| D-07 | Low memory tested | Evidenced — memhog to MemAvailable < 200 MiB, shell survived |
| D-08 | Sleep and resume tested | Evidenced — suspend/resume, same boot id |
| D-09 | Network disconnection tested | Evidenced — NIC link off/on, graceful offline |
| D-12 | Extended endurance test passed | Evidenced — 2 h endurance run (241 samples) |
| E-02 | Upgrade workflow tested | Evidenced — Update Centre upgraded 3 packages on the installed system |
| E-06 | Previous release artifacts archived | Evidenced — `2025-11-20`, `1fe92a0`, `42ed9f86`, `ea06af85` in `E:\LuminaOS\Artifacts\archive\` |
| F-02 | Desktop shortcuts function correctly | Evidenced — Calculator shortcut launched from the desktop |
| F-05 | Store installation and removal verified | Evidenced — Store install/remove/restore on the installed system |
| F-08 | Keyboard navigation verified | Evidenced — keyboard-only traversal on the installed system |
| F-09 | Light and dark themes verified | Evidenced — theme switch light → dark |
| F-10 | Small-screen layouts verified | Evidenced — 1366x768 |
| F-11 | High-resolution display behavior verified | Evidenced — 1920x1080, 2560x1600, 150% scale |

C-01 records the 1.0 baseline measured on the published 1.0 ISO (`16a8802f`);
C-02, C-03, C-05, C-06, C-07, C-08, C-10, D-07, D-08, D-09 and D-12 were
measured on the installed system from the final ISO `795b7ae8`
(`release/evidence/perf/`, `release/evidence/reliability/`).

Pending gate checks (not yet verified): A-08 (physical installation) and C-11
(battery behavior) — both require real hardware.
