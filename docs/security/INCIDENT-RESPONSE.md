# Security Incident Response Process

**Owner:** Project maintainer / security owner
**Review trigger:** after any security report or release incident; reviewed annually.
**Compliance tests:** process review (manual); audit-log rotation tested by `tools/test-security.py`; diagnostics gating tested by `tools/test-security-policy.py`.
**Status labels:** see `SECURITY.md` (enforced / partially enforced / policy only).

## Reporting

- Report vulnerabilities privately to the project maintainer — use GitHub's
  "Report a vulnerability" security advisory on this repository if available,
  or contact the maintainer directly. Do not open a public issue with exploit
  details before a fix is available. — **policy only** (no dedicated security
  email or monitored channel is configured in the repository).
- Include: affected version/commit, steps to reproduce, impact, and any
  suggested fix. — **policy only**.

## Triage

1. **Confirm** the report against the current `master` and the latest release.
   — **policy only**.
2. **Classify** severity:
   - **Critical:** local privilege escalation, remote code execution,
     authentication bypass, session takeover across users, data loss without
     confirmation.
   - **High:** XSS with API access, path traversal outside the user's home,
     secret leakage.
   - **Medium:** information disclosure to the same user's other apps, denial
     of service.
   - **Low:** hardening gaps with limited impact.
   — **policy only**.
3. **Contain** — for critical issues, prepare a patched source commit and
   advisory; do not publish details until a fixed build is available.
   — **policy only**.

## Response steps

- Fix on a private branch, add a regression test that fails before and passes
  after. — **policy only**.
- Rebuild packages/ISO, run `tools/run-tests.sh`, `tools/verify-release.sh`, and
  boot-test the fixed image. — **policy only**.
- Publish an advisory listing affected versions, fixed version, workaround, and
  credit. — **policy only**.
- If a signing key may be compromised: revoke it, publish the new fingerprint,
  rebuild from the tagged revision, and re-sign. — **policy only**.

## Known past incidents (fixed, recorded for learning)

| Date | Issue | Fix | Status |
|---|---|---|---|
| 2026-12-23 | AI daemon ran as root on 127.0.0.1:7701 with no auth and CORS `*`; regex allowlist + `shell=True` allowed shell injection | In-process AI under session token; fixed argv allowlist, `shell=False`; standalone wrapper requires token, refuses root, refuses `Origin` | **enforced** (fixed; `ai_service.py`, `lumina-ai-service`, `test-security.py`) |
| 2026-12-23 | `manage-units` blanket polkit YES allowed `systemd-run` as root | Rule removed; only listed settings actions for active local sessions | **enforced** (fixed; `49-lumina.rules`, `test-security-policy.py`) |
| 2026-12-23 | `/api/auth/token` open to any local process; fixed port 7700; token never rotated | Per-session port + token rotation; same-origin browser gate on the bootstrap (replaced 2026-12-27) | **enforced** (port and rotation fixed; bootstrap replaced by host injection on 2026-12-27) |
| 2026-12-27 | `/api/auth/token` still handed the token to any request with forgeable `Sec-Fetch-Site`/`Referer` headers (including another local user) | Endpoint removed (404); `lumina-shell`/`lumina-app` inject the token into their own WebKit pages at document start; `0600` file for native clients | **enforced** (fixed; `api.py`, `lumina-shell`, `lumina-app`, `lumina.js`, `test-security.py` `TokenBootstrapHttpTests`) |
| 2026-12-23 | Restore accepted any path under `$HOME` (e.g. `.ssh/authorized_keys`) | Restore restricted to whitelisted personal folders; verify-before-write; staging + rollback | **enforced** (fixed; `backup.py`) |
| 2026-12-23 | In-shell HTML lock overlay died with the shell | light-locker / LightDM greeter lock | **enforced** (fixed; source/config tests; runtime crash/VT test pending) |
| 2026-12-23 | AI chat UI inserted raw LLM HTML into `innerHTML` | Output escaped before markdown formatting | **enforced** (fixed; `ai-assistant.html` `esc()` before `fmt()`) |

## Post-incident

- Update this file and the relevant policy document. — **policy only**.
- Add the regression test to the suite that runs in CI. — **policy only**
  (process; CI runs `tools/run-tests.sh` on every push).
