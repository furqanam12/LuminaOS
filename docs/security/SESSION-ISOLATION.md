# Session Isolation Policy

**Owner:** Platform / session subsystem owner
**Review trigger:** multi-user features, fast user switching, API port/token handling.
**Compliance tests:** `tools/test-security.py`, `tools/test-security-policy.py`

## Session ownership model

- Each `lumina-shell` process runs as its own user with its own `HOME`, token file
  (`~/.cache/lumina/api-token`, mode 0600, rotated each session) and port file
  (`~/.cache/lumina/api-port`, mode 0600; also `$XDG_RUNTIME_DIR/lumina/api-port` when set).
- The API binds `127.0.0.1` on the preferred port (default 7700). If the port is already
  bound — for example by another user's session — it tries the next 24 ports and then a
  kernel-assigned free port. It never shares or talks to another session's server.
- `LUMINA_PORT` is exported to child processes (`lumina-app`, terminals) so they connect to
  the owning session only.
- Request authorization: `Host` must be loopback with the session port (DNS-rebinding
  defence); `Origin`, when present, must be our origin; `Sec-Fetch-Site: cross-site` is
  rejected; POST/PUT/DELETE bodies must be JSON (blocks simple HTML form CSRF).
- Tokenless GET access is limited to `/api/health`, and to same-origin browser loads
  (`Sec-Fetch-Site: same-origin` or a `Referer` starting with our origin) for
  `/api/auth/token` and image/thumbnail routes consumed by `<img>`/CSS. Those headers
  are forgeable by local processes: the token bootstrap is not a boundary against other
  local processes of the same user or a local process that forges the header. The token
  file is `0600`, so other OS users cannot read it from disk. See `KNOWN-ISSUES.md`.
- Logout terminates the session's systemd-logind session, which ends the shell and its API.

## What is still needed before advertising full multi-user / fast user switching

- Automated tests with two concurrent graphical sessions on one machine.
- Per-user systemd user services for optional components (for example `lumina-ai.service`).
- A documented shared system service boundary for operations that affect all users
  (currently handled through `lumina-pkg` and polkit).

## Session lock

Locking is delegated to `light-locker` and the LightDM greeter (PAM). It is a separate
process from `lumina-shell`: killing or crashing the shell, switching VTs or restarting the
shell does not remove the lock. `xss-lock` routes idle DPMS blanking and suspend through
`lumina-ctl lock`, which invokes `light-locker-command --lock` (fallback `dm-tool lock`).
The old in-shell HTML password overlay is retired and never opened from the UI.
