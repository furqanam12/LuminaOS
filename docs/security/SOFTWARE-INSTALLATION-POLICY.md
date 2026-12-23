# Software Installation Policy

**Owner:** Release / packaging subsystem owner
**Review trigger:** changes to Store, `lumina-pkg`, APT sources or Flatpak integration.
**Compliance tests:** `tools/test-security.py`, `tools/test-features.py`, `tools/test-security-policy.py`

## Principles

1. Prefer established packaging: APT/Debian packages, Flatpak, AppImage — no custom package
   format or custom repository protocol.
2. **Store installations** run through `lumina-pkg install <pkg...>` via `pkexec`
   (`auth_admin`). Package names are validated against `[a-zA-Z0-9.+_:-]`; core packages
   (`lumina-shell`, `lightdm`, `systemd`, `apt`, `dpkg`, `sudo`, `network-manager`, ...)
   are protected from removal.
3. **Removal** uses the same helper and refuses protected packages.
4. **Archive extraction** (`install-file` for tarballs) refuses absolute paths and `..`
   traversal, extracts with `--no-same-owner` into a fresh `/opt` directory.
5. **AppImages** are copied to the invoking user's `~/.local/bin` (never root-owned) when
   invoked via sudo.
6. **Windows/Android** compatibility is best-effort: Wine/Flatpak/Waydroid installation is
   explicit, requires internet, and Android setup is refused in the live session or when the
   kernel lacks binder support.
7. **Software sources** must be signed. The Security Centre scans APT source files for
   `trusted=yes`, `allow-insecure`, `allow-unauthenticated` and insecure APT options and
   reports "Requires review" when found.
8. **Update recovery**: interrupted package transactions are repaired with
   `lumina-pkg recover` (`dpkg --configure -a` + `apt-get -f install`); the update journal
   records state so a restart shows recovery guidance instead of silently continuing.
9. **Automatic security updates** run through `lumina-auto-updates.timer`; toggling it uses
   `lumina-pkg auto-updates-enable|disable` and re-reads the effective timer state before
   reporting success.

## Live vs installed

In the live session only, a temporary passwordless rule for `lumina-pkg` exists so the demo
works without a password. It is removed by `lumina-live-cleanup` during installation; the
installed system uses polkit `auth_admin`.
