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
`~/.cache/lumina/api-port` (0600). `/api/auth/token` requires same-origin
browser proof; all POSTs require `X-Lumina-Token`.

## Reasons
Master Plan section 7 requires ownership to come from the authenticated
session, not from a field a client chooses.

## Disadvantages
Port discovery is a little more complex; clients must read `api-port` or
inherit `LUMINA_PORT`. The browser same-origin proof for `/api/auth/token`
relies on forgeable request headers (`Sec-Fetch-Site` / `Referer`), so it
stops cross-site pages and DNS rebinding but not a local process that forges
them; a per-user Unix socket with `SO_PEERCRED` is the planned replacement
(see `KNOWN-ISSUES.md`).

## Evidence
`src/lib/lumina/api.py`, `src/bin/lumina-ctl`, `src/bin/lumina-shell`,
`tools/test-security.py`, `docs/security/SESSION-ISOLATION.md`.

## Reconsider when
A per-user Unix domain socket with SO_PEERCRED replaces loopback HTTP for
native clients (still needed for WebKit same-origin pages), or full
multi-user/fast user switching is tested and enabled.
