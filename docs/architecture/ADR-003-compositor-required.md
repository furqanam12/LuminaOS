# ADR-003-compositor-required — Keep XRender compositing enabled

Status: Accepted (2026-12-23)

## Original problem
Early 1.1 experiments disabling compositing produced black desktop areas,
partially rendered windows and overlay input failures on llvmpipe and virtual
GPUs.

## Options considered
1. Disable compositing globally to save memory.
2. Preserve `xfwm4 --compositor=on` (XRender) and keep WebKit hardware
   acceleration at `ALWAYS` by default in both the shell host and app windows,
   with `LUMINA_GPU=never` only as an explicit opt-in.

## Decision
Option 2. Compositing stays on (`xfwm4 --compositor=on`). Both `lumina-shell`
and `lumina-app` default to WebKit `HardwareAccelerationPolicy.ALWAYS` (`auto`
never selects `NEVER`: on llvmpipe `NEVER` made the compositor drop the
wallpaper and frosted layers and render black). `LUMINA_GPU=never` remains an
explicit opt-in honored by both the shell host and app windows; nothing applies
it automatically.

## Reasons
Direct evidence of black rendering when the shell compositor was disabled;
`docs/GRAPHICS-COMPATIBILITY.md` records the tested fallback ladder.

## Disadvantages
Keeps XRender compositing overhead on virtual GPUs; fallback levels must be
validated per environment rather than assumed.

## Evidence
`src/bin/lumina-session`, `src/bin/lumina-app` (`_gpu_policy`),
`src/bin/lumina-shell` (`_gpu_policy`, splash/compositing comments),
`tools/test-performance.py` (apply_window_shadows must never disable compositing
or change theme).

## Reconsider when
A named hardware/virtual configuration is booted and independently verified
with compositing off, including dock, overlay, notifications and app windows.
