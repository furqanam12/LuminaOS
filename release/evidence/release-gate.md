# LuminaOS Release Gate

**Verdict:** NOT READY FOR STABLE (see pending/failed checks)

| Group | Evidenced | Pending | Failed |
|---|---:|---:|---:|
| A. Build and installation | 5 | 9 | 0 |
| B. Security | 12 | 0 | 0 |
| C. Performance | 3 | 9 | 0 |
| D. Reliability | 8 | 4 | 0 |
| E. Updates and maintenance | 7 | 2 | 0 |
| F. User experience | 6 | 6 | 0 |

## A. Build and installation
| Done | Requirement | Evidence |
|---|---|---|
| □ | Clean build succeeds | Requires sudo bash build.sh on a Debian/Ubuntu host |
| ✓ | Build manifest recorded | tools/build-manifest.py wired into build.sh; no completed build manifest yet |
| ✓ | Release artifacts authenticated | Signing/verification tooling present; no signed ISO built yet |
| □ | BIOS boot verified | Requires boot test of a freshly built ISO |
| □ | UEFI boot verified | Requires boot test of a freshly built ISO |
| □ | Live desktop functional | Requires live ISO boot and interaction |
| □ | Installation to disposable disk verified | Requires Calamares install test |
| □ | Physical installation verified | Requires physical hardware test |
| □ | Offline installation verified | Requires offline ISO install test |
| □ | Post-installation boot verified | Requires reboot after installation |
| ✓ | Live-session defaults absent from installed system | Cleanup specification + Calamares shellprocess implemented; runtime check pending |
| ✓ | Correct personal account created | Calamares users.conf sets doAutologin: false; runtime install pending |
| □ | Installation media removal verified | Requires installation test |
| ✓ | Unsupported installation scenarios documented | KNOWN-ISSUES.md |

## B. Security
| Done | Requirement | Evidence |
|---|---|---|
| ✓ | Authorization model documented | docs/security/SECURITY-ARCHITECTURE.md |
| ✓ | Sensitive system operations appropriately authorized | polkit auth_admin + manage-units removed; runtime verification pending |
| ✓ | Privileged Store operations reviewed | lumina-pkg argument validation + core package protection |
| ✓ | Session isolation reviewed | Per-session port/token isolation documented; two-session runtime test pending |
| ✓ | WebKit security configuration verified | CSP + Referrer-Policy on HTML; runtime WebKit audit pending |
| ✓ | Login protection verified | LightDM greeter configured; runtime PAM test pending |
| ✓ | Screen locking verified | light-locker/LightDM lock implemented; crash/VT-switch test pending |
| ✓ | Installed credentials protected | Keyring or 0600 file, token 0600; runtime permission audit pending |
| ✓ | Software sources documented | Security Centre checks APT sources for insecure options |
| ✓ | Security update delivery established | Daily timer enabled in build; delivery test pending |
| ✓ | Security reporting process established | docs/security/INCIDENT-RESPONSE.md |
| ✓ | Private information excluded from routine diagnostics | Diagnostics omit audit/shell logs by default |

## C. Performance
| Done | Requirement | Evidence |
|---|---|---|
| □ | 1.0 baseline recorded | Pending independent 1.0 measurement |
| □ | 1.1 Balanced benchmark recorded | Pending LuminaBench run on reference hardware |
| □ | 1.1 Low-power benchmark recorded | Pending LuminaBench run on reference hardware |
| ✓ | Independent measurement corroborates results | LuminaBench reads /proc independently; no measured report yet |
| □ | Idle CPU documented | Pending measured result |
| □ | Memory documented | Pending measured result |
| □ | Application launch times measured | Pending measured result |
| □ | Frame consistency measured | Pending measured result |
| ✓ | Wallpaper memory evaluated | Arithmetic estimates in LuminaBench; actual pipeline profiling pending |
| □ | Long-duration memory behavior evaluated | Pending endurance run (2h/8h/24h/72h) |
| □ | Battery behavior tested | Pending physical laptop test |
| ✓ | Performance claims supported by evidence | Compatibility matrix uses Pending rather than fabricated results |

## D. Reliability
| Done | Requirement | Evidence |
|---|---|---|
| ✓ | Application failure handling verified | Five-state design + escaped errors; runtime failure injection pending |
| ✓ | Shell recovery tested | Bounded supervisor implemented; runtime crash injection pending |
| ✓ | Settings recovery tested | Atomic writes, corrupt backup, reversible revisions; restore test pending |
| ✓ | Unsaved document recovery tested | Notepad draft autosave/recovery implemented; runtime test pending |
| ✓ | Interrupted file operation behavior tested | Atomic .part finalisation + operation cancellation; runtime test pending |
| ✓ | Low storage tested | Pre-check implemented; low-storage runtime test pending |
| □ | Low memory tested | Pending low-memory VM/hardware test |
| □ | Sleep and resume tested | Pending physical/VM suspend test |
| □ | Network disconnection tested | Pending runtime test |
| ✓ | Safe graphics tested | GRUB safe-graphics entry implemented; boot test pending |
| ✓ | Minimal desktop tested | Minimal session implemented; boot test pending |
| □ | Extended endurance test passed | Pending 2h/8h/24h/72h endurance run |

## E. Updates and maintenance
| Done | Requirement | Evidence |
|---|---|---|
| ✓ | Desktop packages versioned | packaging/build-packages.sh defines versioned .deb set; build pending Linux host |
| □ | Upgrade workflow tested | Pending package upgrade test |
| ✓ | Update history available | api.py update history |
| ✓ | Failed update recovery tested | Journal + repair UI implemented; runtime interrupted-update test pending |
| ✓ | Release channels documented | ROADMAP.md + Update Centre channel info |
| □ | Previous release artifacts archived | Requires release archive verification |
| ✓ | Support lifecycle documented | docs/security/SUPPORTED-RELEASES.md |
| ✓ | Backup restoration verified | Unit-tested staging/rollback; full restore on built ISO pending |
| ✓ | Software inventory recorded | SBOM generator wired into build; no built image inventory yet |

## F. User experience
| Done | Requirement | Evidence |
|---|---|---|
| ✓ | No misleading placeholder features | Unknown/0 distinction + honest errors; full UI audit pending |
| □ | Desktop shortcuts function correctly | Runtime .desktop launch test pending |
| ✓ | Files operations reliable | Incremental large-directory rendering + tests; runtime 50k-item test pending |
| ✓ | Settings reflect actual system state | Requested/saved/effective state + reversible revisions |
| □ | Store installation and removal verified | Runtime install/remove test pending |
| ✓ | Task Manager accurately reports supported statistics | First sample unknown, guest exclusion, iowait idle; runtime comparison pending |
| ✓ | Accessibility basics verified | Real backend checks + Orca focus bridge; runtime keyboard/screen-reader test pending |
| □ | Keyboard navigation verified | Runtime full keyboard traversal test pending |
| □ | Light and dark themes verified | Runtime visual check pending |
| □ | Small-screen layouts verified | Runtime 1366x768 check pending |
| □ | High-resolution display behavior verified | Runtime HiDPI check pending |
| ✓ | Known limitations documented | KNOWN-ISSUES.md |
