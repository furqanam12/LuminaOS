# Security Incident Response Process

**Owner:** Project maintainer / security owner
**Review trigger:** after any security report or release incident; reviewed annually.
**Compliance tests:** process review; audit log and diagnostics tooling tested by `tools/test-security.py`.

## Reporting

- Report vulnerabilities privately to the project maintainer (do not open a public issue
  with exploit details before a fix is available).
- Include: affected version/commit, steps to reproduce, impact, and any suggested fix.

## Triage

1. **Confirm** the report against the current `master` and the latest release.
2. **Classify** severity:
   - **Critical:** local privilege escalation, remote code execution, authentication bypass,
     session takeover across users, data loss without confirmation.
   - **High:** XSS with API access, path traversal outside the user's home, secret leakage.
   - **Medium:** information disclosure to the same user's other apps, denial of service.
   - **Low:** hardening gaps with limited impact.
3. **Contain** — for critical issues, prepare a patched source commit and advisory; do not
   publish details until a fixed build is available.

## Response steps

- Fix on a private branch, add a regression test that fails before and passes after.
- Rebuild packages/ISO, run `tools/run-tests.sh`, `tools/verify-release.sh`, and boot-test
  the fixed image.
- Publish an advisory listing affected versions, fixed version, workaround, and credit.
- If a signing key may be compromised: revoke it, publish the new fingerprint, rebuild from
  the tagged revision, and re-sign.

## Known past incidents (fixed, recorded for learning)

| Date | Issue | Fix |
|---|---|---|
| 2026-12-23 | AI daemon ran as root on 127.0.0.1:7701 with no auth and CORS `*`; regex allowlist + `shell=True` allowed shell injection | In-process AI under session token; fixed argv allowlist, `shell=False`; standalone wrapper requires token and refuses root |
| 2026-12-23 | `manage-units` blanket polkit YES allowed `systemd-run` as root | Rule removed; only listed settings actions for active local sessions |
| 2026-12-23 | `/api/auth/token` open to any local process; fixed port 7700; token never rotated | Same-origin browser bootstrap gate; per-session port + token rotation |
| 2026-12-23 | Restore accepted any path under `$HOME` (e.g. `.ssh/authorized_keys`) | Restore restricted to whitelisted personal folders; verify-before-write; staging + rollback |
| 2026-12-23 | In-shell HTML lock overlay died with the shell | light-locker / LightDM greeter lock |
| 2026-12-23 | AI chat UI inserted raw LLM HTML into `innerHTML` | Output escaped before markdown formatting |

## Post-incident

- Update this file and the relevant policy document.
- Add the regression test to the suite that runs in CI.
