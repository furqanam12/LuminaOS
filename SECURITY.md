# Security Policy

**Status labels used here and in `docs/security/`:**

- **enforced** — implemented in code and covered by an automated check
  (`tools/test-security.py`, `tools/test-security-policy.py`, or another suite
  in `tools/run-tests.sh`), or structurally guaranteed.
- **partially enforced** — implemented in code with a known gap or limitation,
  or not covered by an automated check.
- **policy only** — a process or aspiration that no code or test enforces.

## Threat model

The LuminaOS local API (`127.0.0.1:7700`, or the next free port) can read files,
spawn processes, change settings and install packages on behalf of the
logged-in desktop user.

### Protected against

| Attack | Protection | Status |
|---|---|---|
| Web pages in any browser on the machine (cross-origin `fetch`, CSRF form posts, reading the token bootstrap) | `Origin` allowlist, no wildcard CORS, `Sec-Fetch-Site: cross-site` refused, POST/PUT/DELETE require a JSON content type and a JSON object body, bootstrap requires same-origin headers | **enforced** |
| DNS rebinding | `Host` must be `127.0.0.1:<port>`, `localhost:<port>` or `[::1]:<port>` when the header is present | **enforced** |
| Other local users reading the token file from disk | `~/.cache/lumina/api-token` is mode `0600` in the user's home and is rotated each session | **enforced** |
| Other local users calling data/POST endpoints | Token required for data GETs and all POSTs — **but the HTTP bootstrap below is forgeable today** | **partially enforced** today; target model (LUMI-81) **enforced** |
| Local processes forging same-origin headers on tokenless pixel routes | Routes are confined to icons, wallpapers and thumbnails; `/api/fs/thumb` can render 256 px thumbnails of image files under the desktop user's home | **partially enforced** (residual disclosure) |

### Not protected against

- **Code running as the desktop user.** It can read the `0600` token file, call
  the API with the token, read the user's files and ptrace the user's
  processes. This is by design; the token is not a boundary inside one user
  account.
- **Other local users today (1.1.1).** `GET /api/auth/token` is gated only by
  browser same-origin headers (`Sec-Fetch-Site: same-origin` or a matching
  `Referer`). Any local process — including another local user's process — can
  forge those headers and obtain the session token. The `0600` token file stops
  disk reads, not the HTTP bootstrap. See `KNOWN-ISSUES.md`.
- **Residual exposure after the target model (LUMI-81, branch `fix/api-auth`).**
  The bootstrap endpoint is removed (returns 404); `lumina-shell` and
  `lumina-app` inject the token into their own WebKit pages as
  `window.__LUMINA_TOKEN__`; native clients (`lumina-ctl`, tools) read the
  `0600` file. A process that cannot read the file cannot obtain the token.
  Tokenless pixel routes (`/api/icon`, `/api/fs/thumb`, `/api/winicon`,
  `/api/wallpaper/*`) remain gated by the same forgeable headers: they expose
  only confined pixel data, but `/api/fs/thumb` can render thumbnails of images
  under the desktop user's home to any local process that forges the header.
  Treat that as a residual disclosure, not a token boundary.
- **Native X11/GTK applications.** Not sandboxed; per-app camera/mic controls
  are not enforceable (listed honestly in the Privacy Centre).
- **Root, physical access, malicious Debian packages, or a compromised signing
  key.** The kernel, Debian packages and Flatpak carry their own security
  maintenance. Secure Boot is not claimed as tested.
- **The release ISO signature.** Signing is optional today (see below).

## Controls

| Control | Mechanism | Status |
|---|---|---|
| DNS rebinding | `Host` allowlist for the session port (checked when the header is present) | **enforced** |
| Cross-origin reads | `Origin` allowlist; CORS header echoed only for allowed origins; no wildcard `Access-Control-Allow-Origin` anywhere | **enforced** |
| Cross-site requests | `Sec-Fetch-Site: cross-site` refused | **enforced** |
| Form-post CSRF | POST/PUT/DELETE with a non-JSON `Content-Type` refused; body must parse as a JSON object (max 4 MiB) | **enforced** |
| Data access | per-session token (`secrets.token_urlsafe(32)`), rotated at session start (`ensure_token(rotate=True)`), atomic `0600` write, `hmac.compare_digest`; `X-Lumina-Token` header, or `?token=` for GET/SSE | **enforced** |
| Endpoint coverage | POST is default-deny; data GETs require the token; `/api/health` is fully open; `/api/auth/token` and pixel routes (`/api/icon`, `/api/fs/thumb`, `/api/winicon`, `/api/wallpaper/{blur,file,preview,sized}`) allow tokenless same-origin browser loads | **enforced** (gate) / **partially enforced** (boundary: forgeable headers; see threat model) |
| Token bootstrap | Current 1.1.1: `GET /api/auth/token` gated by `Sec-Fetch-Site: same-origin` or matching `Referer` — forgeable by any local process. Target (LUMI-81): endpoint removed; token injected into shell/app WebKit pages; native clients read the `0600` file | **partially enforced** today; target **enforced** |
| Rate limiting | in-memory sliding window: 60/10 s default, 30/10 s mutating, 10/60 s auth, 1200/10 s asset; keyed by token digest when authenticated, else per client IP | **enforced** (per process; resets on restart) |
| Audit trail | API GET/POST logged to `~/.cache/lumina/audit.log` (`0600`, rotated at 512 KB, one generation): time, address, method, path, result, short detail; query strings, passwords and request bodies are never logged. Static `/ui/` files and OPTIONS are not logged; writes are buffered and best-effort | **partially enforced** |
| Static files | `/ui/` confined via `realpath` + separator-safe prefix check | **enforced** |
| Privileged code | single sudo/pkexec helper (`lumina-pkg`): package-name validation, archive member checks, `--no-same-owner`, AppImages to the invoking user's `~/.local/bin` when run via sudo (else `/usr/local/bin`); `install-file` accepts a local file path chosen by the user behind `pkexec` `auth_admin` | **enforced** |
| Content headers | CSP on HTML (`default-src 'self'`; `script-src`/`style-src` also allow `'unsafe-inline'`; `object-src 'none'`; `frame-ancestors 'none'`), `X-Content-Type-Options: nosniff` on API/file responses, `Referrer-Policy: same-origin` | **enforced** |
| Process spawning | `/api/app/open` validates app ids and spawns `lumina-app` via an argv list (no shell); `/api/launch` and `/api/open-url` are token-gated; `/api/open-url` accepts only `http`/`https` | **enforced** |
| AI service | `/api/ai/*` runs in-process under the token gate; closed allowlist of fixed argv, exact match, `shell=False`, sanitized environment, read-only, refuses `euid == 0`; standalone wrapper refuses root, requires `X-Lumina-Token`, loopback `Host`, refuses any `Origin`, sends no CORS headers | **enforced** |
| Privilege boundaries | polkit rule allows only a fixed settings list for an active local session (no `manage-units`); `org.luminaos.pkg` is `auth_admin`; live-only passwordless sudoers rule is created by the live hook and removed by `lumina-live-cleanup`; installed autologin requires the explicit `/etc/lumina/autologin-user` opt-in | **enforced** (source/config tests; runtime verification pending per release gate B-02/B-04/B-06/B-07) |
| Release signing | `tools/sign-iso.sh` signs and verifies when `LUMINA_GPG_KEY` is set; `build.sh`/`tools/build-release.sh` call it when set; CI signs when `GPG_KEY_ID`/`GPG_PRIVATE_KEY` secrets are configured; `tools/verify-release.sh` verifies a signature when present and only warns when absent | **partially enforced** (optional; no signed ISO published) |
| Policy checks | `tools/check-policies.py` (LUMI-86, not in this tree yet) wired into `tools/run-tests.sh` and CI: every mutating route requires the token, no secrets are logged, release signing is required for tagged builds | **policy only** today; target **enforced** |

## Release integrity

ISO signing is opt-in through `LUMINA_GPG_KEY`: `tools/sign-iso.sh` writes a
detached ASCII-armored `LuminaOS-<ver>-amd64.iso.asc` and immediately verifies
it with `gpg --verify`. `build.sh` and `tools/build-release.sh` call it when
the variable is set, and the CI tag build signs when `GPG_KEY_ID` /
`GPG_PRIVATE_KEY` repository secrets are configured. **No signed ISO has been
published yet**; the 1.1 ISO `795b7ae8…` is checksum-only.
`tools/verify-release.sh` checks the SHA-256 and manifest when present and
verifies the signature when present, but a missing `.asc` is a warning, not a
failure. Target: LUMI-86's `tools/check-policies.py` requires signing for
tagged builds.

Verify a published ISO with:

```sh
gpg --verify LuminaOS-1.1-amd64.iso.asc LuminaOS-1.1-amd64.iso
sha256sum -c LuminaOS-1.1-amd64.iso.sha256
```

btrfs snapshot helpers (`snapshot-create`/`snapshot-delete`) run through
`lumina-pkg`; the API restricts snapshot names to `[A-Za-z0-9._-]{1,64}` and
not starting with a dot, and `lumina-pkg` re-validates the character set and
leading dot. LUKS encryption is configured by the Calamares installer
(`system/etc/calamares/modules/partition.conf`, `luksGeneration: luks1`), not by
a runtime `lumina-pkg` command; the Security Centre only reports whether the
root filesystem is encrypted.

## Verification

`python3 tools/test-security.py` and `python3 tools/test-security-policy.py`
run in CI on every push and pull request through `tools/run-tests.sh`. They are
source-level regression suites (AST-extracted functions and source/config
contracts), not a live HTTP integration test. LUMI-86 adds a pytest API
integration suite (`tools/test-api-integration.py`) and `tools/check-policies.py`
to CI. Runtime checks that still need a booted image are tracked in the release
gate (B-02, B-04, B-06, B-07).

## Reporting

Report vulnerabilities privately: use GitHub's "Report a vulnerability"
security advisory on this repository if available, or contact the maintainer
directly. Do not open a public issue with exploit details before a fix is
available. See `docs/security/INCIDENT-RESPONSE.md`.
