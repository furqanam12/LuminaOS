# Application Permission Model

**Owner:** Security subsystem owner
**Review trigger:** new privileged helper command, new polkit action, new API endpoint.
**Compliance tests:** `tools/test-security.py`, `tools/test-security-policy.py`
**Status labels:** see `SECURITY.md` (enforced / partially enforced / policy only).

## Rules

1. Desktop applications and built-in apps run as the **ordinary desktop user**.
   They never run as root. — **enforced** (apps are launched by `lumina-shell`
   as the user; AI actions refuse `euid == 0`).
2. Built-in apps talk to `lumina-shell` over `http://127.0.0.1:<session-port>`
   with the per-session token (`X-Lumina-Token`). Today the token bootstrap
   (`/api/auth/token`) is gated by browser same-origin headers
   (`Sec-Fetch-Site: same-origin` or a matching `Referer`), which stops
   cross-site pages and DNS rebinding; the token file is `0600` so other OS
   users cannot read it from disk. It is **not** a boundary against other local
   processes — including another local user's process — that forge the header.
   — **partially enforced**.
   **Target model (LUMI-81, branch `fix/api-auth`):** the bootstrap endpoint is
   removed; `lumina-shell`/`lumina-app` inject the token into their own WebKit
   pages as `window.__LUMINA_TOKEN__`; native clients read the `0600` file.
   — target **enforced** for the token (pixel routes remain forgeable; see
   `SECURITY.md`).
3. **Privileged operations** (install/remove packages, update, firewall,
   automatic-update timer, users, printers, Bluetooth, snapshots, snapshot
   restore) go through `/usr/libexec/lumina/lumina-pkg` using `pkexec` (polkit
   action `org.luminaos.pkg`, defaults `auth_admin` / `auth_admin_keep` for
   active sessions). On installed systems the user is prompted for their
   password via `mate-polkit`. In the live session a temporary passwordless
   sudoers rule for `lumina-pkg` is used instead. — **enforced** (source/config
   tests; runtime polkit prompt pending, gate B-02).
4. `lumina-pkg` validates package names (`[a-zA-Z0-9.+_:-]`, no leading `-`),
   MAC addresses, printer names/URIs, usernames, snapshot names and audio
   sinks, and never evaluates user text in a shell (no `eval`; arguments are
   quoted). `install-file` accepts a local file path chosen by the user (still
   behind `pkexec` `auth_admin`); `.tar.*` archives are checked for absolute and
   `..` member names and extracted with `--no-same-owner` into a fresh
   `/opt/<name>` directory. — **enforced**.
5. **AI actions** are a closed allowlist of fixed `argv` vectors, exact-match
   only, `shell=False`, sanitized environment, read-only, refused when
   `euid == 0`. — **enforced**.
6. **Live sessions** use a temporary passwordless sudoers rule for `lumina-pkg`
   only (`/etc/sudoers.d/lumina-live`, mode `0440`:
   `%sudo ALL=(root) NOPASSWD: /usr/libexec/lumina/lumina-pkg`). It is created
   by the live hook and deleted from the installed target by
   `lumina-live-cleanup` (and again by `lumina-autologin` on first boot).
   — **enforced** (source/config tests; runtime install check pending).
7. Polkit rules (`/usr/share/polkit-1/rules.d/49-lumina.rules`, mirrored to
   `/etc/polkit-1/rules.d/` at build time) allow only a fixed list of settings
   actions for an **active local session** (`subject.local && subject.active &&
   subject.session`). `org.freedesktop.systemd1.manage-units` is deliberately
   **not** granted: it includes `StartTransientUnit`, which would allow
   `systemd-run` as root. — **enforced**.

## Honest limitations

- X11 has no per-application permission sandbox for native apps. Flatpak apps
  are sandboxed by Flatpak and their permissions are managed by Flatpak/Store.
- WebKitGTK pages are confined by CSP (`default-src 'self'`; `script-src` and
  `style-src` also allow `'unsafe-inline'`), disabled `file://` access, disabled
  universal access and `frame-ancestors 'none'`. — **enforced**.
- The API token bootstrap is not a local-process boundary today: a local
  process that forges the browser same-origin headers can fetch the session
  token (see `KNOWN-ISSUES.md`). LUMI-81 removes the endpoint (target model).
- Tokenless pixel routes (`/api/icon`, `/api/fs/thumb`, `/api/winicon`,
  `/api/wallpaper/*`) are gated by the same forgeable headers; they expose
  confined pixel data, and `/api/fs/thumb` can render thumbnails of images under
  the desktop user's home. — **partially enforced**.
