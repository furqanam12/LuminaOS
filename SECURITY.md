# Security Policy

## Threat model

The LuminaOS local API (`127.0.0.1:7700`) can read files, spawn processes,
change settings and install packages on behalf of the logged-in desktop
user.  The protected-against adversaries are:

1. **Web pages opened in any browser on the machine** (drive-by localhost
   attacks: cross-origin `fetch`, DNS rebinding, CSRF-style form posts)
2. **Other local users' processes** reading the token file from disk (mode
   `0600`) or calling data/POST endpoints without a token

It is *not* a boundary against code already running as the desktop user —
that user can read the token file by design. The token bootstrap
(`GET /api/auth/token`) is gated only by browser same-origin headers
(`Sec-Fetch-Site: same-origin` or a matching `Referer`), which stops
cross-site pages and DNS rebinding, but any local process of any user that
forges those headers can obtain the session token. See `KNOWN-ISSUES.md`.

## Controls

| Control | Mechanism |
|---|---|
| DNS rebinding | `Host` must be `127.0.0.1:7700` / `localhost:7700` / `[::1]:7700` |
| Cross-origin reads | `Origin` allowlist; no wildcard `Access-Control-Allow-Origin` anywhere |
| Cross-site requests | `Sec-Fetch-Site: cross-site` refused |
| Form-post CSRF | POST/PUT/DELETE bodies must be `application/json` |
| Data access | per-session token (`X-Lumina-Token` header or `?token=`), created with `secrets.token_urlsafe(32)` and rotated each session, stored 0600, compared with `hmac.compare_digest` |
| Endpoint coverage | POST is default-deny; data GETs require the token; only `/api/health` is fully open, and `/api/auth/token` plus pixel endpoints (`/api/icon`, `/api/fs/thumb`, wallpapers, window icons) allow tokenless browser same-origin loads for `<img>`/CSS consumers |
| Rate limiting | sliding window per client IP: 60/10 s default, 30/10 s mutating, 10/60 s auth |
| Audit trail | every request logged (path only — never query strings) to `~/.cache/lumina/audit.log` |
| Static files | `/ui/` confined via realpath + separator-safe prefix check |
| Privileged code | single sudo-granted helper (`lumina-pkg`): package-name validation, archive member checks, `--no-same-owner`, AppImages to `~/.local/bin` |
| Content headers | hardened CSP, `X-Content-Type-Options: nosniff` on every response |
| Process spawning | `/api/app/open` validates app ids and uses execve; `/api/launch` and `/api/open-url` are token-gated |

## Release integrity

ISO signing is opt-in through `LUMINA_GPG_KEY`: `tools/sign-iso.sh` writes a
detached ASCII-armored `LuminaOS-<ver>-amd64.iso.asc` and immediately verifies
it with `gpg --verify`.  `build.sh` and `tools/build-release.sh` call it when
the variable is set, and the CI tag build signs when `GPG_KEY_ID` /
`GPG_PRIVATE_KEY` repository secrets are configured.  Verify a published ISO
with:

```sh
gpg --verify LuminaOS-1.1-amd64.iso.asc LuminaOS-1.1-amd64.iso
sha256sum -c LuminaOS-1.1-amd64.iso.sha256
```

LUKS and btrfs snapshot helpers keep privileged operations behind the single
`lumina-pkg` sudo entry; snapshot names are restricted to
`[A-Za-z0-9._-]{1,64}` and must not start with a dot.

## Verification

`python3 tools/test-security.py` locks in every control above and runs in
CI on every push through `tools/run-tests.sh`.

## Reporting

Found something? Open a GitHub issue or security advisory against this
repository. Please include the endpoint, the request you sent, and the
response.
