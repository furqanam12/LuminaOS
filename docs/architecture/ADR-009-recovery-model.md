# ADR-009-recovery-model — Lumina Rescue and bounded crash recovery

Status: Accepted (2026-12-23)

## Original problem
A desktop component failure previously led to either an endless restart loop or
a full-machine restart, and there was no user-facing recovery path that
distinguished system snapshots from personal backups.

## Options considered
1. Reboot on any shell failure; keep a single "reset" button.
2. Bounded supervisor with diagnostics + safe mode + minimal desktop, plus a
   five-level Lumina Rescue experience and GRUB recovery entries.

## Decision
Option 2. `lumina-session` backs off and falls back to `--safe` then
xfwm4 + terminal Rescue CLI; `lumina-rescue` (GUI app + CLI) implements the
five levels; GRUB emits safe graphics, minimal desktop, terminal Rescue and
previous kernel entries. A system snapshot is never presented as a personal
backup.

## Reasons
Master Plan section 27 / Assessment 18.5: a recovery experience that works when
the desktop does not is a signature trust feature.

## Disadvantages
Recovery paths need runtime validation on real hardware before being called
verified.

## Evidence
`src/bin/lumina-session`, `src/lib/lumina/rescue.py`, `src/ui/apps/rescue.html`,
`src/libexec/lumina-rescue`, `system/etc/grub.d/45_lumina_recovery`,
`tools/test-stage3.py`.

## Reconsider when
Runtime recovery tests (crash injection, interrupted update, backup restore)
pass on a freshly built ISO and real hardware.
