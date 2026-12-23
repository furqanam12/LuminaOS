# LuminaOS 1.1 — User Guide (English)

LuminaOS is a Debian 13-based desktop with a familiar, calm interface. Core
features work offline with no account and no internet connection.

## Getting started
- **Start** menu: pinned apps, search and power actions.
- **Dock**: frequently used and running apps; right-click for options.
- **Control Centre** (top bar): network, dark mode, Bluetooth, Focus, volume,
  brightness, Lock, Desktops and **Spaces**.
- **Notification Centre** (top bar): notifications, **Activity Centre** (progress
  of backups, restores, installs and updates) and calendar.
- **Super + P**: performance overlay; **Ctrl + K**: command palette.

## Files
Browse, copy/move, rename, search, archive, trash/restore and open with. Large
folders load incrementally (200 items at a time) so 50,000-file directories stay
responsive. Hidden files and file properties are available from the toolbar.

## Settings
Everything from display, sound, network and Bluetooth to privacy, security,
accessibility, language (English / اردو), Data Saver, Spaces, Lens and updates.
Every settings change is saved as a reversible revision (Settings → Backup →
Settings history).

## Backups and recovery
- **Maintenance & Recovery** creates scoped personal backups (settings and
  optionally Documents, Pictures, Desktop). Backups are verified before restore,
  staged, and use a rollback journal if applying fails. API keys and tokens are
  excluded; caches and Trash are skipped.
- **A system snapshot is NOT a personal backup.** btrfs snapshots protect OS
  files; personal folders need a personal backup.
- **Lumina Rescue** (5 levels) repairs the interface, session, interrupted package
  updates, personal data and (with explicit confirmation) launches the installer.
- GRUB recovery entries: safe graphics, minimal desktop, terminal Rescue and
  previous kernel.

## Security and privacy
Installed systems use LightDM sign-in and a trusted `light-locker` screen lock;
automatic sign-in is off unless explicitly enabled. Software installation asks
for administrator authentication through polkit. The Security Centre shows a
verified list of conditions (no arbitrary percentage). The Privacy Centre lists
every stored trace and only shows controls the system actually enforces.

## AI Assistant (optional)
Local diagnostics work offline without a key. Cloud chat is optional, requires a
Nous Portal API key stored in your keyring (or a private 0600 file), and never
executes anything without your explicit click.

## Languages
Settings → Time & language → Language: English or اردو (RTL). Keyboard layout
switching (English + Urdu) is under Time & language / Accessibility (Alt+Shift).

## Data Saver
Reduces optional downloads on metered connections; security updates stay visible.

## Offline documentation
Urdu guide: `/usr/share/doc/lumina-os/USER-GUIDE-UR.md` (also in `Docs/` in the source tree).
