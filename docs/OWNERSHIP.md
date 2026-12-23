# Engineering Ownership

**Owner:** Project maintainer
**Review trigger:** new subsystem, contributor onboarding, release readiness.
**Compliance tests:** `tools/release-gate.py`, `tools/run-tests.sh`

## Nine subsystems (Master Plan section 46.1)

| Subsystem | Scope of ownership |
|---|---|
| Distribution | Debian 13 base, `packages.list`, `build.sh`, firmware |
| Desktop | `lumina-shell`, `lumina-session`, dock/topbar/overlay, Spaces |
| Applications | Built-in HTML apps, Store, Update Centre, Rescue |
| Platform | `api.py`, `ops.py`, `lifecycle.py`, `display_backend.py`, `i18n.py`, `lens.py` |
| Security | Token/session isolation, polkit, `lumina-pkg`, Privacy/Security Centre, `docs/security/` |
| Release | `build-manifest.py`, `build-repo.sh`, `sign-iso.sh`, `verify-release.sh`, CI |
| QA | `tools/run-tests.sh`, `tools/test-*.py`, `test-journeys.py`, `endurance.py`, `release-gate.py` |
| Design | Lumina Prism tokens, `lumina.css`, `lumina.js` `L.ui`, accessibility, Urdu/RTL |
| Documentation | `README.md`, `docs/`, `docs/architecture/ADR-*`, user guides |

The same developer may own several subsystems initially, but every important
subsystem has a named owner responsible for quality, documentation and release
evidence.

## Twelve-field task record (Master Plan section 46.2)

A changed file is **not** a completed task. Every important task records:

1. **Task ID** — stable reference for commits, tests and release notes.
2. **Problem** — the user or engineering need.
3. **Current behavior** — what happens today, with evidence.
4. **Expected behavior** — the observable result that counts as success.
5. **Affected components** — packages, services, interfaces and documents.
6. **Implementation plan** — intended change and alternatives considered.
7. **Compatibility concerns** — effects on settings, files, hardware, software.
8. **Security considerations** — authority, data access, trust boundaries, failure modes.
9. **Acceptance tests** — checks that must pass before acceptance.
10. **Recovery plan** — how to restore a working state if the change fails.
11. **Documentation changes** — user and developer material updated.
12. **Evidence of completion** — logs, test results, measurements or other proof.

## Status vocabulary (Assessment section 19.1)

`Implemented` · `Functional` · `Integrated` · `Tested` · `Stable` ·
`Experimental` · `UI only` · `Planned`. Always pair with the precise status block
(implementation / automated source tests / Linux runtime verification / VM
validation / physical hardware validation / release approval).
