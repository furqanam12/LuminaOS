# Contributing to LuminaOS

Thank you for wanting to contribute to LuminaOS! This guide covers how to get started, the project structure, and the conventions we follow.

## Project Overview

LuminaOS is a desktop operating system built on Debian 13 (trixie) with a custom shell written in Python (GTK3 + WebKitGTK 4.1) and HTML/CSS/JS for the UI.

**Design languages:** Windows 11 layout, macOS motion, HarmonyOS softness.

```
GRUB ─► Plymouth ─► LightDM autologin ─► lumina-session
                                    │
                                    xfwm4 (window manager)
                                    lumina-shell (Python + GTK3 + WebKitGTK)
                                      ├─ desktop / topbar / dock / overlay
                                      ├─ API (HTTP + SSE on 127.0.0.1:7700)
                                      └─ lumina-app (per-app WebKit windows)
```

## Repository Layout

```
LuminaOS-1.1-tree/
├── build.sh                  # ISO builder (debootstrap chroot → squashfs → grub-mkrescue)
├── iso-grub.cfg              # GRUB menu entries
├── packages.list             # Extra Debian packages for the live system
├── README.md                 # Project overview, status and layout
├── API.md                    # HTTP + SSE API reference
├── CONTRIBUTING.md           # This file
├── KNOWN-ISSUES.md           # Honest disclosure of open gates
├── TROUBLESHOOTING.md        # Common issues and fixes
├── FINAL_SYSTEM_REPORT.md    # Engineering status report
├── ROADMAP.md                # 1.0 → 3.0 milestones
├── SECURITY.md               # Security model and reporting policy
├── REPORT.md                 # 1.0 project report
├── CHANGELOG.md              # Release history
├── CODEOWNERS                # Subsystem ownership map (see docs/OWNERSHIP.md)
├── docs/
│   ├── architecture/         # ADR-001..011 (including ADR-011 motion system)
│   ├── security/             # 10 security policy documents
│   ├── USER-GUIDE.md         # English user guide
│   ├── USER-GUIDE-UR.md      # Urdu user guide
│   ├── PRISM-DESIGN-SYSTEM.md
│   ├── MOTION-SYSTEM.md      # Aurora motion specification
│   ├── GRAPHICS-COMPATIBILITY.md
│   ├── PACKAGING.md
│   ├── OWNERSHIP.md
│   └── TECHNICAL-DELIVERABLES.md
├── src/
│   ├── bin/                  # lumina-shell, lumina-app, lumina-ctl, lumina-session,
│   │                         # lumina-install, lumina-terminal, lumina-android, lumina-snapshot
│   ├── lib/lumina/           # api.py + platform modules (ai_service, backup, catalog,
│   │                         # data_saver, display_backend, i18n, lens, lifecycle,
│   │                         # live_policy, luminabench, ops, privacy, rescue, spaces, updates)
│   ├── libexec/              # lumina-pkg, lumina-rescue, lumina-live-cleanup,
│   │                         # lumina-ai-service (+ systemd units)
│   ├── ui/
│   │   ├── desktop.html      # Desktop window (icons, widgets, wallpaper)
│   │   ├── topbar.html       # Top bar (search field, tray, clock)
│   │   ├── dock.html         # Dock
│   │   ├── overlay.html      # Start / Control Centre / Launchpad / Task View / notifications
│   │   ├── toasts.html       # Toast notifications and OSD
│   │   ├── taskview.html     # Task View window
│   │   ├── perf.html         # Performance overlay
│   │   ├── css/              # lumina.css (Prism + motion tokens), overlay.css, window.css
│   │   ├── js/               # lumina.js (client, L.ui, L.motion), window.js
│   │   ├── apps/             # files, settings, store, taskmgr, notepad, calculator, photos,
│   │   │                     # snip, welcome, setup, about, compat, updates, security,
│   │   │                     # maintenance, ai-assistant, check, rescue, performance
│   │   └── img/              # icons and artwork
│   └── data/
│       ├── store.json        # Lumina Store catalog
│       ├── applications/     # .desktop files for built-in apps
│       ├── i18n/             # en.json / ur.json catalogue
│       └── samples/          # sample documents installed to Documents/Lumina Samples
├── system/                   # filesystem overlay (LightDM, polkit, udev, autologin,
│                             # VBox guest setup, xsession, sudoers, GRUB, Calamares, APT)
├── packaging/                # build-packages.sh (6 versioned .deb packages)
├── tools/                    # tests (run-tests.sh, test-*.py), generators, release scripts
├── virtualbox/               # VM creators (Windows PowerShell + Linux/macOS sh)
├── release/                  # release engineering docs (checklists, QA matrix, evidence)
└── .github/workflows/ci.yml  # tests on every push, ISO build on every tag
```

## How to Contribute

### 1. Get the Tree

This repository is the single canonical tree. Work on a branch rather than directly on `master`:

```sh
git switch -c fix/short-description
```

`master` is the 1.1 release state; branch `1.1.1` carries the post-ISO fixes for the next build. The canonical remote is `origin` (`https://github.com/furqanam12/LuminaOS.git`, where `master` is published as `main`). If you are working from a copy without a configured remote, copy the tree and initialise git in it; commits and patches are still the unit of contribution.

### 2. Make Changes

- **Python API changes:** Edit `src/lib/lumina/api.py` and the platform modules under `src/lib/lumina/`
- **Shell changes:** Edit `src/bin/lumina-shell`
- **App entry points:** Edit `src/bin/lumina-app`, `lumina-ctl`, `lumina-session`, etc.
- **UI changes:** Edit files under `src/ui/` (HTML, CSS, JS)
- **Package helper:** Edit `src/libexec/lumina-pkg`
- **System overlay:** Edit files under `system/` (LightDM, polkit, udev, GRUB, Calamares)
- **Build changes:** Edit `build.sh`, `packages.list`, `iso-grub.cfg`
- **Documentation:** Edit `README.md`, `docs/`, `release/*.md`, `TROUBLESHOOTING.md`, `KNOWN-ISSUES.md`

### 3. Conventions

- **Python:** Follow PEP 8. Use 4-space indentation. Wrap subprocess calls in try/except. Return `{"ok": True/False, ...}` dicts from API functions.
- **JavaScript:** Use the existing `Lumina` object pattern (`window.Lumina`). Keep functions small and focused. Use `L.get()` / `L.post()` for API calls.
- **CSS:** Use CSS custom properties from `lumina.css` — Prism spacing/radius tokens and the `--m-*` motion duration tiers. Follow the existing BEM-like naming (`.block__element--modifier`).
- **Shell scripts:** Use `set -e`. Validate all user input in `lumina-pkg` (package names are whitelisted).
- **Commits:** Keep commits focused and stage only the files you changed (`git add <paths>`).

### 4. Testing

Run the complete local matrix with one command (Windows or Linux):

```sh
bash tools/run-tests.sh
```

It runs the full local matrix (1040 checks across 31 suites on branch `1.1.1` at `85ebdab`; 653 checks across 23 suites at the 1.1 release state `226bf53` — see `release/RELEASE_NOTES_1.1.1.md`): Python/shell/JS syntax checks, the security regression suite, update-path security tests, security policy suite and enforcement checks, module import smoke test, feature tests, platform module tests, systemd/swap tests, stage 2–6 tests, QA pyramid tools (journeys, endurance, release gate, evidence reader), AI Assistant tests, installer tests, release tests, motion contract tests, API error-shape consistency tests, Python performance tests, JavaScript performance tests, built-in app page tests, hardware/i18n tests, accessibility audit, stability tests, lib module hardening tests, backend i18n tests, static code-quality scan, API integration tests and CLI tool error-handling tests.

Useful individual commands:

```sh
python3 tools/test-security.py            # one suite
python3 tools/test-release.py
node tools/test-performance.js
python3 tools/release-gate.py             # 71-check stable release gate
python3 tools/evidence.py validate        # validate release evidence records
python3 -m py_compile src/lib/lumina/api.py
sh -n src/libexec/lumina-pkg
node --check src/ui/js/lumina.js
```

The full ISO build is a separate, heavier check: `sudo bash build.sh` on Debian/Ubuntu with ~8 GB free disk and sudo, then boot the ISO in VirtualBox. See `release/BUILD_AND_ACCEPTANCE.md`.

### 5. Submitting Changes

- Commit your work on a branch with a clear message describing what changed and why.
- Run `bash tools/run-tests.sh` before submitting and include the result in your description.
- Push the branch to `origin` (or a fork) and open a pull request against the target branch (`1.1.1` for post-ISO fixes, `master` for release-state changes). If you are working from a copy without a remote, share the branch as a patch series (`git format-patch`) or a unified diff (`git diff master...HEAD`) with a description of what changed and why.
- Do not include build artifacts, ISO files, `__pycache__` or large local evidence logs in commits; schema-valid evidence records in `release/evidence/records/` are small and may be committed.

## Where Help Is Useful

These are the genuine open items from `KNOWN-ISSUES.md` and `ROADMAP.md`:

- **ISO build and guest validation** — build the next ISO from branch `1.1.1` on Debian/Ubuntu, boot it (BIOS + UEFI), run `tools/validate-guest.py`, install and run `tools/verify-installed-system.py --root /`.
- **Physical hardware validation** — Wi-Fi, Bluetooth, suspend/resume, battery, printers and audio on real laptops (A-08 physical installation and C-11 battery behavior are the 2 pending-hardware gate checks); populate the hardware certification database (`tools/hw-cert.py`).
- **Native-app and external text** — native GTK apps, package names, command output, file names and external D-Bus notifications stay English; the LuminaOS UI and backend-generated strings are localized (2527-key catalogue).
- **Native Wayland / GTK4 / WebKitGTK 6.0 session** — the shell currently targets X11 + GTK3 + WebKitGTK 4.1.
- **Documentation** — keep the user guides, troubleshooting and release docs in step with the code.

## License

LuminaOS is original artwork and code. No third-party trademarks or code are used. The base Debian system remains under its own licenses. Wallpapers are CC BY-SA / CC BY / Unsplash licensed (see `REPORT.md` for credits).
