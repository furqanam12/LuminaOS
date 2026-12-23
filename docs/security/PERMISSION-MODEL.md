# Application Permission Model

**Owner:** Security subsystem owner
**Review trigger:** new privileged helper command, new polkit action, new API endpoint.
**Compliance tests:** `tools/test-security.py`, `tools/test-security-policy.py`

## Rules

1. Desktop applications and built-in apps run as the **ordinary desktop user**. They never
   run as root.
2. Built-in apps talk to `lumina-shell` over `http://127.0.0.1:<session-port>` with the
   per-session token (`X-Lumina-Token`). The token bootstrap (`/api/auth/token`) is gated
   by browser same-origin headers (`Sec-Fetch-Site: same-origin` or a matching `Referer`),
   which stops cross-site pages and DNS rebinding, and the token file is `0600` so other
   OS users cannot read it from disk. It is **not** a boundary against other local
   processes of the same user or a local process that forges the header; see
   `KNOWN-ISSUES.md`.
3. **Privileged operations** (install/remove packages, update, firewall, automatic-update
   timer, users, printers, Bluetooth, snapshots, snapshot restore) go through
   `/usr/libexec/lumina/lumina-pkg` using `pkexec` (polkit action `org.luminaos.pkg`,
   defaults `auth_admin`). On installed systems the user is prompted for their password.
4. `lumina-pkg` validates every argument (package names, MAC addresses, printer names/URIs,
   usernames, snapshot names, audio sinks) and never evaluates user text in a shell.
5. **AI actions** are a closed allowlist of fixed `argv` vectors, exact-match only,
   `shell=False`, sanitized environment, read-only, refused when `euid == 0`.
6. **Live sessions** use a temporary passwordless sudoers rule for `lumina-pkg` only
   (`/etc/sudoers.d/lumina-live`, mode 0440). It is created by the live hook and deleted from
   the installed target by `lumina-live-cleanup`.
7. Polkit rules (`/usr/share/polkit-1/rules.d/49-lumina.rules`) allow only a fixed list of
   settings actions for an **active local session** (`subject.local && subject.active &&
   subject.session`). `org.freedesktop.systemd1.manage-units` is deliberately **not**
   granted: it includes `StartTransientUnit`, which would allow `systemd-run` as root.

## Honest limitations

- X11 has no per-application permission sandbox for native apps. Flatpak apps are sandboxed
  by Flatpak and their permissions are managed by Flatpak/Store.
- WebKitGTK pages are confined by CSP (`default-src 'self'`), disabled file:// access,
  disabled universal access and `frame-ancestors 'none'`.
- The API token bootstrap is not a local-process boundary: a local process that forges
  the browser same-origin headers can fetch the session token (see `KNOWN-ISSUES.md`).
