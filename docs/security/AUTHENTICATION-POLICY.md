# Authentication Policy

**Owner:** Security subsystem owner
**Review trigger:** changes to LightDM, PAM usage, API tokens, password endpoints, lock screen.
**Compliance tests:** `tools/test-security.py`, `tools/test-security-policy.py`
**Status labels:** see `SECURITY.md` (enforced / partially enforced / policy only).

## Desktop sign-in

- Installed systems sign in through **LightDM** with the Lumina greeter
  (`lumina-greeter`, a liblightdm-gobject greeter; it falls back to
  `slick-greeter` if it cannot start). Authentication is LightDM/PAM.
  — **enforced** (config + greeter code; runtime PAM test pending, gate B-06).
- Automatic sign-in is **off by default**. It happens only if the user
  explicitly creates `/etc/lumina/autologin-user` naming an existing non-demo
  account (`lumina-autologin` validates the name and rejects `lumina`). There is
  no Settings → Users control that creates this file yet; it is a manual opt-in.
  — **enforced** (source/config tests).
- The temporary live account `lumina` (password `live`) exists only in the live
  session. `lumina-live-cleanup` removes it, its home, the live autologin
  drop-in and `/etc/sudoers.d/lumina-live` from the installed target;
  `lumina-autologin` strips stray autologin lines on installed systems and logs
  the cleanup. — **enforced** (source/config tests; runtime install check pending).
- Password changes (`/api/password`) verify the current password through PAM
  (`pam_auth`, service `login`), validate the new password (non-empty, ≤256
  chars, no newline/NUL) and apply it through `lumina-pkg user-passwd` with the
  password on stdin (never in argv). — **enforced** (argv test; runtime PAM pending).

## Session API authentication

- A random 256-bit token (`secrets.token_urlsafe(32)`) is generated at every
  session start (`ensure_token(rotate=True)`), written atomically to
  `~/.cache/lumina/api-token` with mode `0600`. Stale tokens from previous
  sessions are invalid. — **enforced**.
- Every POST requires `X-Lumina-Token` (header only) compared with
  `hmac.compare_digest`; data GETs require the token via header or `?token=`
  (EventSource and `<img>` consumers cannot set headers). — **enforced**.
- Tokenless GETs are limited to `/api/health` and same-origin browser loads
  (`Sec-Fetch-Site: same-origin` or a `Referer` from our own origin) for
  `/api/auth/token` and the pixel routes (`/api/icon`, `/api/fs/thumb`,
  `/api/winicon`, `/api/wallpaper/{blur,file,preview,sized}`). Those headers are
  forgeable by any local process, including another local user: today
  `/api/auth/token` hands the session token to any process that forges them.
  — **partially enforced**.
- **Target model (LUMI-81, branch `fix/api-auth`):** `/api/auth/token` is
  removed (404); `lumina-shell` and `lumina-app` inject the token into their own
  WebKit pages as `window.__LUMINA_TOKEN__`; `lumina-ctl` and native tools read
  the `0600` file. A process that cannot read the file cannot obtain the token.
  The pixel routes stay same-origin-gated and remain forgeable (confined pixel
  data only; `/api/fs/thumb` can render thumbnails of images under the desktop
  user's home). — target **enforced** for the token; **partially enforced** for
  pixel routes.
- Rate limits (in-memory sliding window, per process): 60 data requests/10 s,
  30 mutations/10 s, 10 auth requests/60 s (`POST /api/auth`, `/api/password`,
  `/api/users/password`, `/api/users/add`, `/api/users/remove`), separate
  1200/10 s asset budget. Authenticated requests are keyed by a token digest;
  unauthenticated ones by client IP. — **enforced**.
- Audit log (`~/.cache/lumina/audit.log`, mode `0600`, rotated at 512 KB with
  one generation kept) records time, address, method, path, result and a short
  detail — never query strings, passwords or request bodies. Static `/ui/` files
  and OPTIONS preflights are not logged; writes are buffered and best-effort.
  — **partially enforced**.

## Screen locking

- Runtime lock uses **light-locker** with the LightDM greeter (PAM). It is a
  separate process from `lumina-shell` and survives a shell crash, restart,
  SIGTERM or VT switch. — **enforced** (source/config tests; runtime crash/VT
  test pending, gate B-07).
- `xss-lock --transfer-sleep-lock -- lumina-ctl lock` locks on idle DPMS blank
  and before suspend. `lumina-ctl lock` calls `light-locker-command --lock`
  then `dm-tool lock`; if no trusted locker exists it exits non-zero and the UI
  reports an honest error. — **enforced**.
- The retired in-shell HTML password box is not used as a security boundary.
  — **enforced** (test asserts the lock path does not depend on the shell).

## AI service authentication

- `/api/ai/*` runs in-process in the main API under the same token gate.
  — **enforced**.
- The optional standalone wrapper refuses to run as root, requires
  `X-Lumina-Token`, requires a loopback `Host`, refuses any request with an
  `Origin` header and sends no CORS headers. — **enforced**.
