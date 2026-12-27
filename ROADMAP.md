# LuminaOS Roadmap — maturity milestones, not feature dates

Master Plan section 49 / Assessment section 21. Each version is unlocked by
evidence, not by a calendar date. Security, recovery, accessibility and update
foundations begin immediately rather than waiting for a version number.

| Version | Codename | Primary objective | Exit evidence |
|---|---|---|---|
| 1.0 | Aurora | Original working desktop | Archived live/install ISO |
| 1.1 | Aurora | Validated performance improvements | Final ISO `795b7ae8` built and validated in VirtualBox; 71-check gate: 40 closed, 29 implemented-untested, 2 pending hardware; post-ISO fixes on branch `1.1.1` |
| 1.2 | Sentinel | Security and account protection | Full security assessment, trusted lock, live/install separation, signed updates on a built ISO |
| 1.3 | Anchor | Reliability and recovery | Shell recovery, Safe Mode, Rescue, settings revisions, backup/restore, endurance run |
| 1.4 | Foundation | Packaging and update infrastructure | Versioned `.deb` packages, signed local repository, tested upgrade path |
| 1.5 | Horizon | Physical hardware and laptops | 18-field hardware certification DB populated from real devices |
| 1.6 | Prism | Design system and accessibility | Prism tokens across all surfaces, keyboard/screen-reader/RTL validation |
| 1.7 | Forge | Essential application maturity | Files/Settings/Store/Task Manager audit against the 16-point checklist |
| 1.8 | Unity | Localization and productivity | Full English/Urdu coverage, localized installer, Data Saver |
| 1.9 | Eclipse | Next-generation platform validation | Optional Wayland preview behind the display capability seam |
| 2.0 | Nova | Mature daily-use OS | All 71 release checks closed with passing results on real hardware + support policy |
| 2.1 | Orbit | Spaces and productivity | Activity-based Spaces + Lens with privacy controls |
| 2.2 | Bridge | Compatibility and connectivity | Verified Wine/Flatpak profiles, hardware database |
| 2.3 | Insight | Optional intelligent assistance | Optional, permissioned AI with local-first defaults |
| 3.0 | Beyond | Integrated platform ecosystem | Long-term maintained release family |

> **Codename note:** the Master Plan's roadmap table uses "Breeze" for 1.1, while
> this project ships 1.1 as **"Aurora"** (its own name, matching `build.sh`,
> `README.md`, `FINAL_SYSTEM_REPORT.md` and the release documents). The two
> source reports also disagree with each other on the 1.4–1.7 codenames
> (Master Plan: 1.4 Foundation, 1.5 Horizon, 1.6 Prism, 1.7 Forge; Assessment:
> 1.4 Horizon, 1.5 Prism, 1.6 Forge, 1.7 Pulse); this roadmap follows the
> Master Plan.

## Current milestone: LuminaOS 1.1.1 (post-ISO fixes)

LuminaOS 1.1 "Aurora" is built and validated in VirtualBox: the final ISO
`795b7ae8` (gitRevision `226bf53`, 2,653,388,800 bytes, 2069 packages, built
2026-12-25) passed BIOS + UEFI live desktop, offline Calamares installation,
post-install boot, media removal, installed-system checks and the UX checks.
The 71-check release gate reads **40 closed** (a recorded passing result
exists), **29 implemented but untested** (code/spec exists, runtime test
pending) and **2 pending hardware** (A-08 physical installation, C-11 battery
behavior); 69 of 71 checks have some recorded evidence (97.18%) and the
verdict is **NOT READY FOR STABLE**.

`master` is the 1.1 release state. Branch `1.1.1` carries the post-ISO fixes
for the next build, which are **not** in the 1.1 ISO — including the Task
Manager Processes page blank fix, the Kali Terminal first-run sudo noise and
greeter CRITICAL log line fixes, UI localization/accessibility fixes, desktop
widget and icon updates, backend error-handling fixes, and the fix-wave
branches merged into `1.1.1` (gate honesty, ops hardening, security docs,
offline build pool, API/UI hardening, i18n/RTL, tests and docs). The full
list is in `release/RELEASE_NOTES_1.1.1.md`.

Next: close the 29 implemented-but-untested runtime checks, validate A-08 and
C-11 on physical hardware, GPG-sign the ISO, and re-run `tools/run-tests.sh`
on the installed 1.1 system before 1.2 Sentinel. See
`release/RELEASE_STATUS.md`, `KNOWN-ISSUES.md` and `tools/release-gate.py`.
