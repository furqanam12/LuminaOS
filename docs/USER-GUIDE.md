# LuminaOS 1.1 — User Guide (English)

LuminaOS is a Debian 13-based desktop with a familiar, calm interface. Core
features work offline with no account and no internet connection.

## First start
- **Welcome tour** (live session, first sign-in): choose Dark or Light, an accent
  colour and a wallpaper, see where apps come from (Lumina Store, Windows
  programs through Wine, experimental Android through Waydroid), review the
  handy shortcuts, then choose **Get started** (or **Install LuminaOS** from the
  live session). It opens once; the **Welcome** app can be opened again from
  Start, Launchpad or search.
- **LuminaOS Setup** (installed system, first sign-in): a short, optional wizard
  for your password, device name, time zone, appearance, accent colour and
  performance preset, ending with an installed-system check and **Get Store
  essentials**. Finishing writes `~/.config/lumina/setup-complete` so it does
  not reopen. Reopen it any time from Settings → Accounts → First-run setup →
  **Open**.
- **Settings** is the single place for everything else; every change is saved as
  a reversible revision (Settings → Backup → Settings history).

## Desktop
- **Start** menu (Super): pinned apps, search, All Apps and power actions.
- **Dock**: frequently used and running apps; right-click for options.
- **Control Centre** (Super + A or the top-bar tray): network, dark mode,
  Bluetooth, Focus, volume, brightness, Night light, Task view, Snip, Settings,
  Lock, Power, Desktops and **Spaces**.
- **Spaces** (Settings → Spaces, or Control Centre → Spaces): saved desktops.
  Each Space remembers the wallpaper, pinned apps, focus mode and performance
  preset. **Activate** applies it to the desktop right away, **Save current**
  stores your current desktop into that Space, and **Restore previous desktop**
  undoes the last activation. Spaces change how the desktop looks and behaves,
  not which files or accounts you can open.
- **Desktop widgets**: a right-hand column of frosted-glass cards — **Clock**
  (time, date, greeting, day progress, week, uptime), **System** (CPU, memory,
  storage, CPU graph, network rates, processes, temperature), **Calendar**
  (month grid with ‹ › navigation; click the title to jump to today) and
  **Quick notes** (saved automatically). Toggle them from the desktop
  right-click menu → **Show desktop widgets**, or Settings → Personalisation →
  **Desktop widgets**. They slide aside while the notification centre or
  Control Centre is open.
- **Task View** (Super + Tab): thumbnails of open windows with close buttons,
  plus workspace buttons. Click a window to switch to it, click a workspace to
  switch, Esc closes. Workspaces can also be switched from Control Centre →
  Desktops.
- **Launchpad** (Super + G, or the Launchpad button on the dock): full
  application grid with search; type to filter, Enter launches the first match,
  Esc closes.
- **Notification Centre** (click the clock, or Super + N): notifications with
  action buttons, **Snooze** (15 minutes), **Clear all**, the **Activity** tab
  (Activity Centre: progress of backups, restores, installs and updates), a
  Focus switch (silence banners) and a calendar.
- **Lens / Spotlight search** (Super + S, Super + Space, or the top-bar search
  field): local search, calculator, apps, files and actions.
- **Command palette** (Ctrl + K): searchable list of apps, settings and actions.
- **Performance overlay** (Super + P): live FPS and system readout.

## Keyboard shortcuts
The X-level bindings are defined in
`system/etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfce4-keyboard-shortcuts.xml`.

| Shortcut | Action |
|---|---|
| Super | Start menu |
| Super + S, Super + Space | Search (Lens / Spotlight) |
| Super + A | Control Centre |
| Super + N | Notification Centre |
| Super + G | Launchpad |
| Super + E | Files |
| Super + I | Settings |
| Super + L | Lock screen |
| Super + P | Performance overlay |
| Super + Tab | Task View |
| Super + D | Show desktop |
| Super + ← / → | Tile window left / right |
| Super + ↑ / ↓ | Maximize / hide window |
| Super + 1…4 | Switch to workspace 1…4 |
| Ctrl + Super + ← / → | Previous / next workspace |
| Ctrl + Super + Shift + ← / → | Move window to previous / next workspace |
| Alt + Tab / Alt + Shift + Tab | Switch windows / backwards |
| Alt + F4 | Close window |
| Alt + F7 / F8 / F10 / Space | Move / resize / maximize / window menu |
| Ctrl + K | Command palette |
| Ctrl + Alt + T | Terminal |
| Ctrl + Shift + Esc | Task Manager |
| Ctrl + Alt + Delete, Power key | Power menu |
| Print, Super + Shift + S | Snip a region |
| Shift + Print | Snip the full screen |
| Brightness up / down keys | Increase / decrease screen brightness |
| Volume up / down keys | Increase / decrease volume |
| Mute key | Mute / unmute audio |
| Microphone mute key | Mute / unmute microphone |
| Sleep key | Suspend |
| Esc | Close the open panel or cancel |

## Files
Browse, copy/move, rename, search, archive, trash/restore and open with. Large
folders load incrementally (200 items at a time) so 50,000-file directories stay
responsive. **Details** is a toolbar button that opens the properties pane;
hidden files are toggled from the toolbar **…** menu (**Show hidden items**).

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
Switching to اردو sets right-to-left layout, the Noto Nastaliq Urdu font and
Urdu desktop-entry names, but the interface strings themselves are not yet
translated — most apps still show English text (see `KNOWN-ISSUES.md`).

## Data Saver
Reduces optional downloads on metered connections; security updates stay visible.

## Offline documentation
- English guide: `/usr/share/doc/lumina-os/USER-GUIDE.md`
- Urdu guide: `/usr/share/doc/lumina-os/USER-GUIDE-UR.md`
- AI Assistant: `/usr/share/doc/lumina-os/AI_ASSISTANT_README.md` and
  `/usr/share/doc/lumina-os/AI_QUICKSTART.md`

The same files are in `docs/` and the repository root in the source tree.
