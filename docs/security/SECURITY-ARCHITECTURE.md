# LuminaOS Security Architecture

**Owner:** Security subsystem owner (see docs/OWNERSHIP.md)
**Review trigger:** any change to API authentication, privilege boundaries, session services or release signing.
**Compliance tests:** `tools/test-security.py`, `tools/test-security-policy.py`, `tools/test-platform.py`
**Status labels:** see `SECURITY.md` (enforced / partially enforced / policy only).

## Trust domains

```
Untrusted external content (web pages, files, LLM output)
        |
Ordinary application environment (desktop user, WebKitGTK apps)
        |
Trusted desktop-session services (lumina-shell API on loopback, per-session token)
        |
Explicit authorization boundary (polkit auth_admin / LightDM PAM)
        |
Privileged system services (lumina-pkg via pkexec; systemd units)
        |
Protected operating system resources
```

## Six questions for every sensitive operation

1. **Who is requesting?** The signed-in desktop user; browser-origin requests
   are limited to same-origin WebKit pages via Host/Origin/`Sec-Fetch-Site`/
   `Referer` checks. — **enforced** for browser cross-site/DNS-rebinding
   attacks; the same headers are forgeable by local processes (see below).
2. **Which session owns it?** Each `lumina-shell` rotates a per-session token
   (mode `0600`), binds its own loopback port (free-port fallback if another
   user owns 7700), and publishes it to `~/.cache/lumina/api-port`. Another
   local user cannot read the token file (mode `0600`), but today the token
   bootstrap (`/api/auth/token`) is not a boundary against a local process —
   including another local user's — that forges the same-origin headers (see
   `KNOWN-ISSUES.md`). — **partially enforced**; target model (LUMI-81, branch
   `fix/api-auth`): endpoint removed, token injected into the shell's own
   WebKit pages, native clients read the `0600` file.
3. **What exact operation?** Every state-changing route is an explicit
   `/api/...` endpoint; unknown endpoints return 404; POST is default-deny.
   — **enforced**.
4. **What permission is required?** Data GETs and all POSTs require the
   session token (constant-time compare; header, or `?token=` for GET/SSE).
   Privileged package/service actions require polkit `auth_admin` (password
   prompt via mate-polkit). Live sessions use a temporary passwordless rule
   that is removed at installation. — **enforced** (token gate and privilege
   boundary; the bootstrap gap is covered in question 2).
5. **Which trusted component performs it?** `lumina-pkg` (fixed subcommands,
   validated arguments) is the only privileged package helper. AI diagnostics
   run read-only with `shell=False` as the user; AI never runs as root.
   — **enforced**.
6. **What happens on failure?** API returns explicit `ok: false` + error (never
   fake success); privileged toggles re-read effective state; long-running
   actions go through the Operation Manager with preserved/rollback
   information. — **enforced** (`test-security.py`,
   `test-platform.py`).

## What changed from the early 1.1 tree

| Weakness found | Current design | Status |
|---|---|---|
| `/api/auth/token` and asset GETs open to any local process | Tokenless GETs require browser same-origin proof (`Sec-Fetch-Site`/`Referer`); `/api/health` is the only open endpoint. The headers are forgeable by local processes, so the bootstrap is still a gap; target LUMI-81 removes `/api/auth/token` and injects the token into the shell's WebKit pages | **partially fixed** (target: **enforced**) |
| Fixed port 7700 shared by all sessions | Per-session port selection + `LUMINA_PORT` export + `api-port` file | **enforced** |
| Token never rotated, stale file persisted | `ensure_token(rotate=True)` on every session start, atomic `0600` write | **enforced** |
| CSP only on dead `_send` branch | CSP + `Referrer-Policy: same-origin` sent on all HTML files (CSP allows `'unsafe-inline'` for script/style) | **enforced** |
| AI daemon ran as root on 7701 with CORS `*` | In-process `/api/ai/*` as the desktop user; standalone wrapper requires token, refuses root and any `Origin`, no CORS | **enforced** |
| Polkit granted `manage-units` blanket YES (local root escalation) | Rule removed; only listed settings actions for active local sessions; service management prompts for auth | **enforced** |
| Passwordless sudoers rule in shared rootfs | Live-only hook creates `/etc/sudoers.d/lumina-live`; removed from installed target by `lumina-live-cleanup` | **enforced** |
| In-shell HTML lock screen (not a security boundary) | light-locker / LightDM greeter (PAM), separate process surviving shell crashes | **enforced** (runtime crash/VT test pending) |

## Non-goals / known limits

- Native X11 applications are not sandboxed; per-app camera/mic controls are not
  enforceable and are listed honestly in the Privacy Centre.
- Secure Boot is not yet claimed as tested; the Security Centre reports the
  firmware state.
- **Token bootstrap gap (current 1.1.1):** `GET /api/auth/token` is gated by
  forgeable browser same-origin headers; it is not a boundary against other
  local processes — including another local user's process — that forge the
  header. The token file is `0600`, so other OS users cannot read it from disk.
  Target model (LUMI-81): endpoint removed; token injected into the shell's own
  WebKit pages; native clients read the `0600` file. See `KNOWN-ISSUES.md`.
- **Tokenless pixel routes:** `/api/icon`, `/api/fs/thumb`, `/api/winicon` and
  `/api/wallpaper/*` are gated by the same forgeable headers. They expose only
  confined pixel data, but `/api/fs/thumb` can render 256 px thumbnails of image
  files under the desktop user's home to any local process that forges the
  header. — **partially enforced**.
- **Release signing is optional:** `LUMINA_GPG_KEY` enables `tools/sign-iso.sh`;
  no signed ISO has been published. `tools/check-policies.py` (LUMI-86) is the
  target mechanism that requires signing for tagged builds. — **partially
  enforced** / **policy only** today.
- **Verification is source-level today:** `test-security.py` and
  `test-security-policy.py` are AST/source-contract suites; LUMI-86 adds a
  pytest API integration suite. Runtime checks B-02, B-04, B-06 and B-07 are
  still pending in the release gate.
- The kernel, Debian packages and Flatpak carry their own security maintenance.
