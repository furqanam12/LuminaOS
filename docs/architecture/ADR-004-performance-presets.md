# ADR-004-performance-presets — Power presets never overwrite accessibility motion

Status: Accepted (2026-12-23)

## Original problem
The original Low-power preset set `reduceMotion: True` and `motionLevel: subtle`,
so switching to Power Saver overwrote a user's accessibility choice and
returning to Balanced restored full motion — violating Master Plan 39.2 and
Assessment Journey 4.

## Options considered
1. Let Low-power override `reduceMotion` directly.
2. Separate power-driven animation workload (`powerMotionCap`) from the saved
   accessibility `motionLevel`; the effective motion is the more restrictive of
   the two.

## Decision
Option 2. `PERFORMANCE_PRESETS` contain only `transparency`, `dockMagnify`,
`perfShadows` and `powerMotionCap`. `motionLevel` / `reduceMotion` are never
modified by presets; `_effective_motion()` computes the effective level.

## Reasons
Accessibility is part of the architecture, not a power-saving side effect.
Power profiles can only lower workload, never raise the user's saved motion.

## Disadvantages
Two motion values (saved vs effective) must be surfaced clearly in the UI.

## Evidence
`src/lib/lumina/api.py` (`performance_patch`, `_effective_motion`),
`tools/test-performance.py::test_accessibility_motion_survives_power_profiles`,
`tools/test-motion.py`, `tools/test-stage2.py`.

## Reconsider when
A unified OS accessibility daemon provides a stronger, user-visible contract
for combining accessibility and power preferences.
