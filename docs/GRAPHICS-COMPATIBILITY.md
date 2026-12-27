# LuminaOS Graphics Compatibility Matrix and Fallback Ladder

**Owner:** Desktop session / graphics subsystem owner
**Review trigger:** any change to compositing, WebKit rendering policy, Xfwm4 settings or fallback levels.
**Compliance tests:** `tools/test-stage2.py` (DisplayBackendTests), `tools/test-motion.py`, `tools/test-performance.js`

## Why compositing stays enabled

The early 1.1 tree discovered that disabling compositing produced black desktop
areas and partially rendered windows. Master Plan section 17 explicitly warns
against abandoning the proven X11 + XRender compositing architecture
prematurely. Both the shell host and app windows default to WebKit hardware
acceleration `ALWAYS` (`auto` never selects `NEVER`: on llvmpipe `NEVER` made
the compositor drop the wallpaper and frosted layers and render black).
`LUMINA_GPU=never` remains an explicit opt-in honored by both `lumina-shell`
and `lumina-app`; nothing applies it automatically.

## Compatibility matrix (Master Plan section 17.1)

Record the following for every environment tested: renderer, window manager,
compositor state, resolution, scaling, acceleration status, known visual
defects, frame behaviour, memory consumption and recovery configuration.

| Configuration | Required validation | Status |
|---|---|---|
| VirtualBox without 3D | Software rendering stability | Pending independent 1.1 runtime test |
| VirtualBox with 3D | Accelerated behaviour | Pending independent 1.1 runtime test |
| QEMU standard display | Baseline boot | Pending |
| QEMU virtio graphics | Supported virtual environment | Pending |
| Intel integrated graphics | Native graphics | Pending |
| AMD integrated graphics | Native graphics | Pending |
| AMD discrete graphics | External displays | Pending |
| NVIDIA graphics | Driver-specific behaviour | Pending |
| Hybrid graphics | Switching and power behaviour | Pending |

> "Pending" is deliberate: this matrix must be filled from real boots, not
> assumed. Do not expose experimental graphics switches without a tested way
> back to a working desktop.

## Five fallback levels (Master Plan section 18.1)

Each level is a tested combination of renderer, compositor state and visual
effects, not an untested switch. Implemented in
`src/lib/lumina/display_backend.py` and reported at `/api/display/capabilities`.

| Level | Name | Visual effects | Compositor / renderer | Trigger |
|---|---|---|---|---|
| 1 | Full experience | Transparency, shadows, animations, dock magnification | `xfwm4 --compositor=on` (XRender) | Default |
| 2 | Balanced fallback | Reduced visual complexity, limited animation workload | `xfwm4 --compositor=on`, subtle motion | Transparency off or subtle/off motion |
| 3 | Low-power | Solid panels, minimal motion, reduced background activity | `xfwm4 --compositor=on`, low-power preset | `VM / low-power` preset |
| 4 | Safe graphics | Tested fallback rendering, minimal optional effects | `nomodeset`, WebKit software rendering for apps | GRUB "safe graphics" / `nomodeset` |
| 5 | Recovery desktop | Essential tools only (window manager, terminal, Lumina Rescue) | Minimal recovery session, no shell effects | `LUMINA_SAFE_MODE=1` / repeated shell crash |

## Display-independent seam (Master Plan section 19)

`src/lib/lumina/display_backend.py` defines ten capabilities:
`enumerate_windows`, `activate_window`, `minimize_window`, `maximize_window`,
`move_between_workspaces`, `capture_screen`, `register_global_shortcuts`,
`position_panels`, `control_focus`, `manage_display_scaling`.

- The **X11 backend** reports which capabilities are actually backed by the
  shell's Wnck operations and installed tools, and raises `NotSupportedError`
  for missing operations.
- The **Wayland stub** reports all capabilities as `False` with an honest
  explanation; upper layers disable unsupported features instead of failing.
- Migration path: move remaining direct Wnck calls in `lumina-shell` behind
  this interface before attempting an optional Wayland session.

## Accessibility independence

Reduced motion is an accessibility choice, not a power-saving side effect.
Power profiles can only lower the *effective* animation workload; the saved
accessibility preference survives Balanced ↔ Low-power ↔ Balanced switches
(Master Plan section 39.2, Assessment Journey 4).
