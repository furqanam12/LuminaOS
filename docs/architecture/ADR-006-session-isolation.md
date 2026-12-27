# ADR-006-session-isolation — Per-session API ownership and token rotation

Status: Accepted (2026-12-23)

## Original problem
A fixed machine-wide loopback endpoint (`127.0.0.1:7700`) with an open
`/api/auth/token` and a persistent token could not distinguish simultaneous
users or prevent a local non-browser process from taking over a session.

## Options considered
1. Keep fixed port and open token bootstrap.
2. Per-session loopback port selection, per-session token rotation, and
   browser same-origin proof (`Sec-Fetch-Site` / `Referer`) for tokenless GETs.

## Decision
Option 2. `serve()` rotates `ensure_token(rotate=True)`, binds a free port
starting from `LUMINA_PORT` (default 7700), exports `LUMINA_PORT` and writes
`~/.cache/lumina/api-port` (0600). All POSTs and data GETs require
`X-Lumina-Token`. The token is injected into the shell's own WebKit pages by
`lumina-shell` and `lumina-app` at document start (`window.__LUMINA_TOKEN__`,
restricted to the loopback origin); native clients read the `0600` token file.

## Reasons
Master Plan section 7 requires ownership to come from the authenticated
session, not from a field a client chooses.

## Disadvantages
Port discovery is a little more complex; clients must read `api-port` or
inherit `LUMINA_PORT`. The boundary is the user account, not the process:
processes of the same user can read the `0600` token file by design. A
per-user Unix socket with `SO_PEERCRED` for native clients remains future
hardening (see `KNOWN-ISSUES.md`).

## Amendment (2026-12-27)
The original browser same-origin bootstrap (`GET /api/auth/token` gated by
`Sec-Fetch-Site` / `Referer`) was removed: those headers are forgeable by any
local process, including another local user, so the endpoint handed out the
session token to anyone who asked. `/api/auth/token` now returns `404`; the
token reaches the UI only through host injection into the shell's own WebKit
pages. Tokenless GETs remain only for `/api/health` and confined pixel routes
(icons, wallpapers, thumbnails) consumed by `<img>`/CSS.

## Evidence
`src/lib/lumina/api.py`, `src/bin/lumina-ctl`, `src/bin/lumina-shell`,
`src/bin/lumina-app`, `src/ui/js/lumina.js`, `tools/test-security.py`,
`docs/security/SESSION-ISOLATION.md`.

## Reconsider when
A per-user Unix domain socket with SO_PEERCRED replaces loopback HTTP for
native clients (still needed for WebKit same-origin pages), or full
multi-user/fast user switching is tested and enabled.
