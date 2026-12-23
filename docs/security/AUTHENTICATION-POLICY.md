# Authentication Policy

**Owner:** Security subsystem owner
**Review trigger:** changes to LightDM, PAM usage, API tokens, password endpoints, lock screen.
**Compliance tests:** `tools/test-security.py`, `tools/test-security-policy.py`

## Desktop sign-in

- Installed systems sign in through **LightDM + slick-greeter** (PAM). Automatic sign-in is
  **off by default** and only happens if the user explicitly opts in by creating
  `/etc/lumina/autologin-user` (Settings → Users) naming an existing non-demo account.
- The temporary live account `lumina` (password `live`) exists only in the live session.
  `lumina-live-cleanup` removes it, its home and its autologin drop-in from the installed
  target. `lumina-autologin` strips any stray autologin lines on installed systems and
  logs the cleanup.
- Password changes (`/api/password`) verify the current password through PAM and apply the
  new password through `lumina-pkg user-passwd`.

## Session API authentication

- A random 256-bit token (`secrets.token_urlsafe(32)`) is generated at every session start
  (`ensure_token(rotate=True)`), written atomically to `~/.cache/lumina/api-token` with mode
  0600. Stale tokens from previous sessions are invalid.
- Every POST requires `X-Lumina-Token` compared with `hmac.compare_digest`; data GETs
  require the token via header or `?token=` (EventSource cannot set headers).
- Tokenless GETs are limited to `/api/health` and same-origin browser bootstrap/asset loads
  (`Sec-Fetch-Site: same-origin` or `Referer` from our own origin). These headers are
  forgeable by local processes; the bootstrap is not a boundary against other local
  processes of the same user or a process that forges the header (see `KNOWN-ISSUES.md`).
- Rate limits: 60 data requests/10 s, 30 mutations/10 s, 10 password attempts/60 s, separate
  1200/10 s asset budget.
- Audit log (`~/.cache/lumina/audit.log`, mode 0600, rotated at 512 KB) records time,
  address, method, path and result — never query strings, passwords or request bodies.

## Screen locking

- Runtime lock uses **light-locker** with the LightDM greeter (PAM). It survives a shell
  crash, restart, SIGTERM or VT switch.
- `xss-lock --transfer-sleep-lock -- lumina-ctl lock` locks on idle DPMS blank and before
  suspend. `lumina-ctl lock` calls `light-locker-command --lock` then `dm-tool lock`; if no
  trusted locker exists it exits non-zero and the UI reports an honest error.
- The retired in-shell HTML password box is not used as a security boundary.

## AI service authentication

- `/api/ai/*` runs in-process in the main API under the same token gate.
- The optional standalone wrapper refuses to run as root, requires `X-Lumina-Token`, refuses
  browser `Origin` requests and sends no CORS headers.
