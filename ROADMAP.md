# LuminaOS Roadmap — maturity milestones, not feature dates

Master Plan section 49 / Assessment section 21. Each version is unlocked by
evidence, not by a calendar date. Security, recovery, accessibility and update
foundations begin immediately rather than waiting for a version number.

| Version | Codename | Primary objective | Exit evidence |
|---|---|---|---|
| 1.0 | Aurora | Original working desktop | Archived live/install ISO |
| 1.1 | Aurora | Validated performance improvements | Source patch stage; security/reliability/packaging work underway |
| 1.2 | Sentinel | Security and account protection | Full security assessment, trusted lock, live/install separation, signed updates on a built ISO |
| 1.3 | Anchor | Reliability and recovery | Shell recovery, Safe Mode, Rescue, settings revisions, backup/restore, endurance run |
| 1.4 | Foundation | Packaging and update infrastructure | Versioned `.deb` packages, signed local repository, tested upgrade path |
| 1.5 | Horizon | Physical hardware and laptops | 18-field hardware certification DB populated from real devices |
| 1.6 | Prism | Design system and accessibility | Prism tokens across all surfaces, keyboard/screen-reader/RTL validation |
| 1.7 | Forge | Essential application maturity | Files/Settings/Store/Task Manager audit against the 16-point checklist |
| 1.8 | Unity | Localization and productivity | Full English/Urdu coverage, localized installer, Data Saver |
| 1.9 | Eclipse | Next-generation platform validation | Optional Wayland preview behind the display capability seam |
| 2.0 | Nova | Mature daily-use OS | All 71 release checks evidenced on real hardware + support policy |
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

## Immediate milestone: LuminaOS 1.1 RC1
An actually built, booted, independently measured and thoroughly documented
engineering candidate. See `tools/release-gate.py` and `KNOWN-ISSUES.md`.
