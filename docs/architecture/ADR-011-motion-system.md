# ADR-011-motion-system — Aurora motion layer on the Phase-0 tokens

Status: Accepted (2026-12-24)

## Original problem
The Phase-0 motion foundation defined five duration tiers, four curves and
Full/Subtle/Off levels, but each surface still hand-rolled its own animations:
some used `both` fill (silently disabling hover/press transforms), some
animated layout properties (height, width, margin), some ignored the motion
level in JavaScript, and there was no shared way to do origin-aware transforms,
FLIP reflow, stagger or spring settles. The result felt inconsistent and could
jank on WebKitGTK/llvmpipe.

## Options considered
1. Keep per-surface CSS/WAAPI snippets and patch them individually.
2. Replace the token system with a new animation framework/library.
3. Keep the Phase-0 tokens and levels as the single vocabulary, add a small
   shared JS motion layer (`L.motion` in `src/ui/js/lumina.js`) for springs,
   WAAPI tracking, FLIP, origin, stagger and reduced-motion gating, and bring
   every surface onto it.

## Decision
Option 3. `docs/MOTION-SYSTEM.md` is the complete specification (personality,
tokens, choreography, per-surface table, performance, accessibility,
traceability). `L.motion` provides:
- spring presets (`pop`, `soft`, `snap`, `gentle`) with a damped-harmonic
  solver, a CSS `linear()` easing generator for two-keyframe WAAPI pops, and an
  rAF spring for velocity-aware drag settles;
- tracked WAAPI helpers (`play`, `cancelAll`) that respect the motion level and
  cancel running animations when the level changes;
- FLIP helpers (`capture`, `flipList`) for list reflow;
- origin helpers, capped stagger, and a gated ripple;
- `on()` that honours both the in-app level and `prefers-reduced-motion`.

CSS keeps the existing tokens and aliases, adds distance/scale/stagger tokens,
fixes `both` → `backwards` fills, replaces layout and box-shadow animations on
large surfaces with transform/opacity/pseudo-element equivalents, and keeps
the tested `html.reduce-motion *` rule intact.

## Reasons
- One vocabulary already existed and is covered by `tools/test-motion.py`,
  `tools/test-performance.js` and `tools/test-stage6.py`; replacing it would
  break contracts and user expectations.
- WebKitGTK 2.54.3 was probed in the VM: WAAPI (including `linear()` easing
  with overshoot), `@property`, `@starting-style`, CSS nesting, `:has()` and
  View Transitions exist; `requestIdleCallback` does not; `backdrop-filter` is
  broken on llvmpipe. The design relies only on features verified to work and
  keeps CSS transitions/keyframes as fallbacks.
- A tiny shared layer avoids duplicating spring/FLIP logic across 26 pages and
  gives one place to enforce reduced motion and cleanup.

## Disadvantages
- `lumina.js` grows by the motion layer (loaded by every page, ~11 KB).
- Dock magnification and native window geometry remain layout/compositor
  owned; documented as limits.
- The OSD lives in the notification strip until the shell gains a dedicated
  window.

## Evidence
`docs/MOTION-SYSTEM.md`, `src/ui/js/lumina.js` (`L.motion`), `src/ui/css/lumina.css`,
`src/ui/css/window.css`, `src/ui/css/overlay.css`, shell pages and apps,
`tools/test-motion.py`, `tools/test-performance.js`, `tools/ui-audit.py`,
LUMI-19 report and VM recordings.

## Reconsider when
A compositor-level animation API (Wayland/xfwm4 hooks or a native shell
compositor) can animate window geometry and dock magnification without layout,
or WebKitGTK on llvmpipe can afford View Transitions without frame drops.
