# ADR-005-application-lifecycle — One effective activity policy

Status: Accepted (2026-12-23)

## Original problem
Every app implemented its own visibility/polling rules; native window state,
WebKit document visibility, session lock and power state were treated as the
same thing, causing wasted work and inconsistent behaviour.

## Options considered
1. Per-app visibility patches.
2. A shared lifecycle service that combines application state, native window
   state, session state, power state and app-declared requirements into one
   effective activity policy.

## Decision
Option 2, implemented in `src/lib/lumina/lifecycle.py` (`compute_policy`,
`effective_activity`) plus `GET /api/policy` and the nine operating states
from Master Plan section 16.1.

## Reasons
Framework responsibility avoids repeating visibility mistakes in every new
app; essential work (document saves, package transactions, security updates,
backup finalisation) is never suspended.

## Disadvantages
Apps must be adapted to consume the shared policy; full adoption is gradual.

## Evidence
`src/lib/lumina/lifecycle.py`, `api.py` (`/api/policy`), `tools/test-stage2.py`.

## Reconsider when
A native Wayland/portal lifecycle standard replaces X11 hinting with a stronger
cross-application signal.
