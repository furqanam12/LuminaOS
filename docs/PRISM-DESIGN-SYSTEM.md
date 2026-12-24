# Lumina Prism Design System

**Owner:** Design subsystem owner
**Review trigger:** shared CSS/JS component changes, new surfaces, accessibility updates.
**Compliance tests:** `tools/test-motion.py`, `tools/test-stage6.py`, `tools/test-performance.js`

## Principles (Master Plan section 28.1)

Clarity · Calmness · Consistency · Accessibility · Efficiency · Continuity · Predictability · User ownership.
Identity comes from restraint and consistency, not from stacking effects.

## Tokens (Master Plan section 28.2)

Spacing, radius, control and icon tokens are defined in `src/ui/css/lumina.css` under
`/* Lumina Prism */`; motion durations use the canonical `--m-*` tiers in the motion
block of the same file:

| Token | Value |
|---|---|
| Base / standard / content / section / major spacing | 4 / 8 / 16 / 24 / 32 px |
| Small / standard / large radius | 6 / 12 / 20 px |
| Typical control height | 38 px (36–44 px range) |
| Standard / desktop icon | 20–24 / 48–64 px |
| Motion tiers (`--m-feedback` / `--m-swift` / `--m-standard` / `--m-spatial` / `--m-screen`) | 110 / 170 / 240 / 380 / 460 ms |

The older `--prism-dur-*` properties (100/140/170/210/250 ms) remain in `lumina.css`
only for pre-motion rules; new surfaces use the `--m-*` tiers documented in
[MOTION-SYSTEM.md](MOTION-SYSTEM.md).

Motion is never a functional requirement: `html.reduce-motion` sets every duration to
0 ms, and `html.motion-subtle` caps long transitions, while all operations remain
available. Accessibility preferences (reduce motion, high contrast, strong focus) are
independent of power profiles.

The full motion vocabulary (Aurora personality, duration/easing/distance/scale
tokens, spring presets, choreography, per-surface specification, performance and
accessibility rules) is specified in [MOTION-SYSTEM.md](MOTION-SYSTEM.md) and
[ADR-011-motion-system](architecture/ADR-011-motion-system.md). The shared JS
layer is `L.motion` in `src/ui/js/lumina.js`; the CSS tokens live under the
motion block in `src/ui/css/lumina.css`.

## Shared components

`L.ui` in `src/ui/js/lumina.js` provides `button`, `pill`, `progress`, `empty`,
`error`, `card` with consistent markup and ARIA roles; all pages also share
`L.dialog`, `L.notify`, `L.icon`, `L.esc`, `L.bytes`, `L.runOp`.

## Navigation responsibilities (Master Plan section 29.3)

| Surface | Job |
|---|---|
| Start Menu | Pinned applications and common actions |
| Lens (Search) | Local deterministic search, calculator, actions |
| Launchpad | Optional full application grid |
| Task View | Windows, workspaces and Spaces |
| Dock | Frequently accessed and running applications |
| Control Centre | Immediate system adjustments and Spaces |
| Notification Centre | Event history, Activity Centre and calendar |

Anti-clutter list: no permanent promotional content, excessive widgets, mandatory
online services, repeated advertisements, duplicate launch mechanisms, unnecessary
notifications or decorative information users cannot act upon.

## RTL and Urdu (Master Plan section 41)

`html[dir="rtl"]` mirrors layout; `html[lang="ur"]` selects Noto Nastaliq Urdu with
appropriate line height; `bdi`, `code`, `.ltr` and `[data-ltr]` isolate technical
paths, numbers and package names in LTR inside RTL text.
