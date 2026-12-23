# ADR-010-display-independence — Capability-based display seam before Wayland

Status: Accepted (2026-12-23)

## Original problem
Direct Wnck/X11/Xfwm4 calls throughout the shell make a future Wayland session
an all-or-nothing rewrite.

## Options considered
1. Rewrite directly to Wayland now.
2. Define a capability-based DisplayBackend interface, implement the X11
   backend over existing Wnck operations, and report a Wayland stub honestly.

## Decision
Option 2. `src/lib/lumina/display_backend.py` declares ten capabilities,
`X11Backend` reports which operations are actually backed by the shell/tools,
`WaylandBackendStub` reports all false, and `/api/display/capabilities` exposes
the result plus the five-level fallback ladder.

## Reasons
Master Plan section 19: ask what the backend can do; disable unsupported
features honestly instead of calling missing operations and failing.

## Disadvantages
Remaining direct Wnck calls in `lumina-shell` still need migration before a
Wayland session can work; Wayland remains optional and unimplemented in 1.1.

## Evidence
`src/lib/lumina/display_backend.py`, `api.py` (`/api/display/capabilities`),
`docs/GRAPHICS-COMPATIBILITY.md`, `tools/test-stage2.py`.

## Reconsider when
A Wayland compositor (e.g. labwc/sway/weston) is booted and passes the graphics
compatibility matrix with equivalent window management and input.
