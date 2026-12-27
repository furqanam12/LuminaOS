# Software Installation Policy

**Owner:** Release / packaging subsystem owner
**Review trigger:** changes to Store, `lumina-pkg`, APT sources or Flatpak integration.
**Compliance tests:** `tools/test-security.py`, `tools/test-features.py`, `tools/test-security-policy.py`
**Status labels:** see `SECURITY.md` (enforced / partially enforced / policy only).

## Principles

1. Prefer established packaging: APT/Debian packages, Flatpak, AppImage — no
   custom package format or custom repository protocol. — **policy only**
   (design principle; no test enforces it).
2. **Store installations** run through `lumina-pkg install <pkg...>` via
   `pkexec` (`auth_admin`). Package names are validated against
   `[a-zA-Z0-9.+_:-]` (no leading `-`); core packages (`lumina-shell`,
   `lightdm`, `systemd`, `apt`, `dpkg`, `sudo`, `network-manager`, ...) are
   protected from removal. — **enforced**.
3. **Removal** uses the same helper and refuses protected packages.
   — **enforced**.
4. **Archive extraction** (`install-file` for tarballs) refuses absolute paths
   and `..` traversal in member names, extracts with `--no-same-owner` into a
   fresh `/opt/<name>` directory. — **enforced** (member-name check, not a full
   archive sandbox).
5. **AppImages** are copied to the invoking user's `~/.local/bin` (never
   root-owned) when invoked via sudo; when invoked without `SUDO_USER` (for
   example via `pkexec`) they go to `/usr/local/bin`. — **enforced**.
6. **Windows/Android** compatibility is best-effort: Wine/Flatpak/Waydroid
   installation is explicit, requires internet, and Android setup is refused in
   the live session or when the kernel lacks binder support. Waydroid is
   preinstalled from Debian `trixie-backports` (signed by the Debian archive
   key); the `repo.waydro.id` fallback uses a dedicated validated keyring. —
   **enforced** (helper checks; runtime validation pending).
7. **Software sources** must be signed. The Security Centre scans
   `/etc/apt/sources.list`, `sources.list.d/*.list`, `*.sources` and
   `apt.conf.d/*` for `trusted=yes`, `allow-insecure`, `allow-unauthenticated`,
   `Acquire::AllowInsecureRepositories` and
   `Acquire::AllowDowngradeToInsecureRepositories`, and reports "Requires
   review" when found. — **partially enforced** (advisory scan; it does not
   block `apt`).
8. **Update recovery**: interrupted package transactions are repaired with
   `lumina-pkg recover` (`dpkg --configure -a` + `apt-get -f install`); the
   update journal records state so a restart shows recovery guidance instead of
   silently continuing. — **enforced**.
9. **Automatic security updates** run through `lumina-auto-updates.timer`;
   toggling it uses `lumina-pkg auto-updates-enable|disable` and re-reads the
   effective timer state before reporting success. — **enforced**.

## Live vs installed

In the live session only, a temporary passwordless rule for `lumina-pkg` exists
(`/etc/sudoers.d/lumina-live`, mode `0440`) so the demo works without a
password. It is removed by `lumina-live-cleanup` during installation; the
installed system uses polkit `auth_admin`. — **enforced** (source/config tests;
runtime install check pending).
