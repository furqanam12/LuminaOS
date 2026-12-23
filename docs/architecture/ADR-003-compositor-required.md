# ADR-003-compositor-required — Keep XRender compositing enabled

Status: Accepted (2026-12-23)

## Original problem
Early 1.1 experiments disabling compositing produced black desktop areas,
partially rendered windows and overlay input failures on llvmpipe and virtual
GPUs.

## Options considered
1. Disable compositing globally to save memory.
2. Preserve `xfwm4 --compositor=on` (XRender) and apply WebKit software
   rendering only to app windows that have no frosted wallpaper layer.

## Decision
Option 2. Compositing stays on; `LUMINA_GPU=never` is applied only in
`lumina-app` windows; the shell host never forces software rendering.

## Reasons
Direct evidence of black rendering when the shell compositor was disabled;
`docs/GRAPHICS-COMPATIBILITY.md` records the tested fallback ladder.

## Disadvantages
Keeps XRender compositing overhead on virtual GPUs; fallback levels must be
validated per environment rather than assumed.

## Evidence
`src/bin/lumina-session`, `src/bin/lumina-app` (`_software_gl`),
`src/bin/lumina-shell` (splash/compositing comments), `tools/test-performance.py`
(apply_window_shadows must never disable compositing or change theme).

## Reconsider when
A named hardware/virtual configuration is booted and independently verified
with compositing off, including dock, overlay, notifications and app windows.
