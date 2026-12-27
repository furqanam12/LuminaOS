# LuminaOS Motion System — Aurora

**Owner:** Design subsystem owner
**Status:** Active (1.1, LUMI-19)
**Related:** [ADR-011-motion-system](architecture/ADR-011-motion-system.md), [PRISM-DESIGN-SYSTEM](PRISM-DESIGN-SYSTEM.md)
**Compliance tests:** `tools/test-motion.py`, `tools/test-performance.js`, `tools/test-stage6.py`, `tools/ui-audit.py`

This document is the complete motion specification for the LuminaOS desktop UI.
It builds on the Phase-0 motion foundation (five duration tiers, four curves,
Full/Subtle/Off motion levels, `theme-shift`) and does not introduce a parallel
vocabulary. Every animated surface in the shell and in the bundled apps is
listed with its exact timing, curve, transform, owner and verification.

---

## 1. Motion personality — Aurora

LuminaOS should feel like **light moving through glass**: quick to respond,
smooth to settle, physical when touched, and calm at rest.

| Principle | What it means in practice |
|---|---|
| **Instant feedback** | Pointer-down feedback arrives within 110 ms (`--m-feedback`). Hover, press, selection and focus never wait for the gesture to finish. |
| **Spatial honesty** | Motion explains where things come from and where they go. A window grows from the icon that launched it and collapses back to its dock icon; menus grow from the click point; panels drop from the corner they belong to. |
| **Physical, not rubbery** | Springs are reserved for small, playful objects (pops, toggles, press release, drag settle). Large surfaces use decelerating curves so they never feel seasick. Overshoot is capped at ~8% and never applied to full-screen layers. |
| **One rhythm** | Five duration tiers and four curves cover the whole system. Anything longer than ~460 ms must justify itself; ambient loops belong to boot/splash only. |
| **Interruptible by construction** | Every JS-driven animation is tracked and cancellable; reversing or retargeting starts from the *current computed state*, never from the start or end pose. CSS state toggles use transitions so a second click simply eases back. |
| **Compositor-first** | Animate `transform` and `opacity` only. No animated `width`/`height`/`top`/`left`/`margin`, no animated `box-shadow`/`filter` on large surfaces, no permanent `will-change`. |
| **Never information-only** | Every state is legible with motion Off: focus ring, selection colour, running dots, labels, ARIA roles and live regions stay. |
| **Calm at rest** | When nothing is happening there are zero running animations, zero rAF loops and zero timers created by motion. |

---

## 2. Tokens

All tokens live in `src/ui/css/lumina.css` under the motion block (`:root`).
Durations are CSS custom properties in milliseconds. Legacy aliases
(`--t-fast`, `--t`, `--t-slow`, `--dur-1…5`, `--ease-std`, `--spring-ui`,
`--spring-control`, `--spring-soft`, `--win-open`, `--win-close`) resolve to the
same tiers so older surfaces inherit without a rewrite. The older `--prism-dur-*`
set (100/140/170/210/250 ms) is retained only for pre-motion rules; new surfaces
must use the `--m-*` tiers below.

### 2.1 Duration tiers

| Token | Value | Use |
|---|---|---|
| `--m-feedback` | 110 ms | Hover, press, toggle thumb, selection, chip, focus ring, ripple start |
| `--m-swift` | 170 ms | Small objects: tooltips, list rows, tabs, search results, menu items |
| `--m-standard` | 240 ms | Menus, popovers, dialogs, cards, page transitions |
| `--m-spatial` | 380 ms | Panels, sheets, windows, task view, start/launchpad panels |
| `--m-screen` | 460 ms | Full-screen layers, wallpaper crossfade, screen-level scrims |
| `--m-stagger` | 24 ms | Default per-item entrance delay (tight 14 ms; capped at 6 steps) |

### 2.2 Curves

| Token | Value | Character | Use |
|---|---|---|---|
| `--ease-standard` | `cubic-bezier(.2,.8,.2,1)` | Fast start, soft landing | Two-way state transitions, colour/size-free moves |
| `--ease-enter` | `cubic-bezier(.16,1,.3,1)` | Decelerating, no overshoot | Entrances, rearrange/FLIP moves, panels rising |
| `--ease-exit` | `cubic-bezier(.4,0,1,1)` | Accelerating | Exits, dismissals, closes |
| `--ease-spring` | `cubic-bezier(.34,1.3,.64,1)` | Playful ~5–8% overshoot | Small pops: badges, dialogs, toggles, icon pops |
| `--spring-ui` (alias) | `cubic-bezier(.28,1.16,.38,1)` | Gentle overshoot | Sheets, panels, cards, windows |
| `--spring-control` (alias) | `cubic-bezier(.34,1.42,.48,1)` | Snappy overshoot | Controls, icons, press release, dots |
| `--win-open` / `--win-close` | `cubic-bezier(.16,1.2,.3,1.08)` / `cubic-bezier(.42,0,.64,1)` | Window-specific | `winOpen` / close |

### 2.3 Distances, scales, stagger

| Token | Value | Use |
|---|---|---|
| `--m-offset-nudge` | 6 px | Small object entrance offset (tabs, ticks) |
| `--m-offset-rise` | 12 px | List/row/panel rise offset |
| `--m-offset-sheet` | 24 px | Sheets, dialogs, start panel |
| `--m-offset-panel` | 36 px | Start panel rise, launchpad zoom outset |
| `--m-lift` | −2 px | Hover lift for icons, tiles, cards |
| `--m-press` | .96 | Active press scale |
| `--m-press-sm` | .93 | Small control press scale |
| `--m-pop-from` | .9 | Pop entrance scale |
| `--m-unfold` | .95 | Menu/popover entrance scale |
| `--m-stagger-tight` | 14 ms | Dense grids and lists (files, store, photos, search) |

Stagger is always capped: `delay = min(index, cap) × step`. Caps: 6 steps for
menus/lists, 10 for grids and launchpad.

### 2.4 Spring model (JS)

CSS curves cover state changes. For **direct manipulation** (toast swipe
settle, desktop icon drag settle, dock pull) and **velocity-aware pops** the
shared JS layer provides a damped-harmonic-oscillator model:

| Preset | Stiffness | Damping | Mass | Feel |
|---|---|---|---|---|
| `pop` | 520 | 30 | 1 | ~7% overshoot, settles ≈ 460 ms — icon pops, badges, launch pulse |
| `soft` | 300 | 28 | 1 | ~2% overshoot, settles ≈ 620 ms — sheets, panels |
| `snap` | 640 | 44 | 1 | Critically damped, settles ≈ 380 ms — drag release, swipe snap-back |
| `gentle` | 220 | 26 | 1 | Soft overshoot, settles ≈ 780 ms — large surfaces |

`L.motion.springEasing(preset, duration)` converts the model into a CSS
`linear()` easing string (verified supported in WebKitGTK 2.54.3 WAAPI), so a
spring pop is still two keyframes and compositor-friendly. An rAF-driven
`L.motion.spring()` handles drag release where velocity must be carried over.

---

## 3. Choreography rules

1. **Enter / exit pairing.** Every entrance has a matching exit on the same
   axis and origin, with a shorter duration and an accelerating curve
   (`--ease-exit`). Panels that rise from the dock close downward; panels that
   drop from the top-right retreat upward-right; toasts enter from above and
   leave in the swipe direction.
2. **Origin-aware transforms.**
   - Window open: `transform-origin` is the launch origin (icon centre in screen
     coordinates, clamped 8–92% inside the window) so the window grows from the
     icon that launched it.
   - Window minimize: vector computed from the dock icon centre (`L.dockIcons` /
     `lumina-dock-icons`); the window flies toward the real icon and scales to
     `.18 × .14` (genie) or `.18` (in-place).
   - Menus: `transform-origin` is the click point corner (top-left/right, or
     bottom-left/right when the menu flips vertically).
   - Start: bottom-centre (the dock), or under the top-bar logo when opened
     from the logo; Launchpad: bottom-centre (the dock).
   - Control Centre / Notification Centre: top-right (the tray / clock).
   - Spotlight: top-centre, or the inline dropdown attached to the taskbar
     search field when opened from it.
3. **Spatial continuity.** Removing or reordering items uses FLIP
   (First-Last-Invert-Play) so neighbours glide into their new positions
   instead of snapping: toast stack, notification list, task-view cards.
4. **Sequencing and stagger.** Children of a container enter together with a
   short stagger (`--m-stagger-tight`/`--m-stagger`), never longer than the
   parent's duration. Exits are faster and mostly un-staggered except bulk
   clear-all actions (`40 ms × index`).
5. **Interruption and reversal.** State toggles are CSS transitions (a second
   toggle reverses from the current value). JS-driven animations are tracked in
   `L.motion`; a new animation on the same element cancels the previous one and
   starts from the current computed `transform`/`opacity`. Motion level changes
   call `L.motion.cancelAll()` so no WAAPI animation keeps running in
   Subtle/Off. No animation leaves stale inline `transform`/`opacity` behind:
   JS helpers clear their inline styles when they finish or are cancelled.
6. **Direction-aware panes.** Start panes, launchpad, calendar months and
   welcome steps slide in the direction of travel (forward = from the right;
   back = from the left) so navigation reads spatially.
7. **No layout animation.** Menus position themselves before animating; FLIP
   uses transforms; bars use `scaleX`; the Start panel resizes without
   animating height (content carries the transition).
8. **No idle motion.** Loading spinners/indeterminate bars animate only while
   the operation is running. Boot and splash motion belong to LUMI-16.

---

## 4. Motion levels and reduced motion

Three levels are exposed in Settings → Accessibility (`acc-motion`) and
Settings → Performance (`perf-motion`), validated server-side
(`motionLevel`: `full | subtle | off`). Power Saver caps the effective level to
`subtle` without overwriting the saved preference (`effectiveMotionLevel`).

| Level | CSS behaviour | JS behaviour (`L.motion.on()`) |
|---|---|---|
| **Full** | All transitions/animations run | Spring pops, FLIP, WAAPI windows, dock magnification, ripple, drag lift enabled |
| **Subtle** (`html.reduce-motion.motion-subtle`) | Spatial animations collapse to 1 ms; transitions limited to opacity/colour 120 ms; smooth scroll disabled | All JS motion passes are no-ops; state changes still produce short fades |
| **Off** (`html.reduce-motion.motion-off`) | Everything 1 ms, no motion, smooth scroll disabled | All JS motion passes are no-ops; active WAAPI animations cancelled |

- The OS preference `prefers-reduced-motion: reduce` is honoured even when the
  in-app setting is Full: the CSS media query mirrors the Subtle/Off collapse
  and `L.motion.on()` returns false, so WAAPI/spring/FLIP/dock magnification
  stop as well. A `matchMedia` change listener cancels running animations.
- Motion is never the only carrier of information: selection is a colour +
  border + focus ring, running apps keep their dot/underline, failed actions
  show text/colour, loading has an accessible label or spinner in a labelled
  control.
- **No layout shift**: animations affect only transform and opacity, so the
  layout computed at rest is the layout at every frame. Text does not reflow
  during transitions.

---

## 5. Performance rules

1. **Transform and opacity only** for animated properties. Exceptions are
   documented and bounded: focus rings (box-shadow on 32 px inputs), the dock's
   macOS-style magnification (layout by design, compensated below), and
   progress bars that update at most once per second (kept transform-based
   where continuous).
2. **No animated box-shadow on large surfaces.** Hover elevation for rows,
   store cards, task-view thumbnails and window-cap buttons uses a
   `::after`/`::before` overlay whose `box-shadow` is static and whose
   `opacity` transitions. Tiny one-off focus rings remain direct.
3. **No animated filter/backdrop-filter.** The glass look is painted by the
   pre-blurred `--wall-blur` image; nothing animates blur.
4. **`will-change` only while animating.** Never permanent. The widget stack
   adds `.sliding` for the duration of its slide and removes it on completion;
   the shared stylesheet contains no `will-change` at all. Elements are not
   permanently promoted.
5. **WebKitGTK / llvmpipe budget (60 fps → 16.6 ms/frame).**
   - Dock magnification: icon centres measured once per hover, scales
     quantised to 1/50, one rAF per frame, all reads before writes, glass and
     hit-testing debounced (`scheduleGlass`, 90 ms).
   - Opaque desktop window; no idle widget repaints; stats/meters write the DOM
     only when the value changed; no width transitions on meters.
   - Overlay window is sized to the open popup (right-hand strip for CC/NC) so
     the compositor does not blend the whole screen while widgets slide.
   - Toast window is mapped only while a toast or OSD is visible.
   - Task-view/desktop/widgets never run rAF loops; all JS animations end and
     release their listeners/timers.
6. **WebKitGTK 2.54.3 capability checks** (verified in the VM with
   `/tmp/probe.py`, `/tmp/probe2.py`, `/tmp/probe3.py`):

   | Feature | Supported | How we use it |
   |---|---|---|
   | CSS custom properties, `@property` | Yes | Tokens; `@property` not required |
   | `@starting-style` | Yes (parses; not relied on) | Fallback: explicit state classes |
   | View Transitions API | Function present | **Not used** — snapshotting full pages is expensive on llvmpipe; fallback is FLIP |
   | Web Animations API, `finished`, `cancel`, `reverse`, `commitStyles` | Yes | Window open/close/min/max, toast reflow, drag settle |
   | `linear()` easing in WAAPI | Yes, including overshoot | Spring presets converted to two-keyframe WAAPI animations |
   | CSS nesting, `@layer` | Yes | Not required; flat CSS keeps compatibility |
   | `transition-behavior: allow-discrete` | Yes | Not required |
   | Individual transforms (`translate`/`scale`/`rotate`) | Yes | Used only where already present; transforms stay `transform` for WAAPI |
   | `:has()`, `:focus-visible`, `color-mix()` | Yes | `:has()` used opportunistically in Store essentials |
   | `ResizeObserver`, `BroadcastChannel`, `structuredClone` | Yes | Dock geometry, cross-window events |
   | `requestIdleCallback` | No | Not used |
   | `backdrop-filter` | Reports supported, **broken on llvmpipe** | Never used; `--wall-blur` instead |
   | `prefers-reduced-motion` media query | Yes | Mirrored in CSS + JS |

   Every effect has a fallback: CSS transitions for state changes, CSS
   keyframes for entrances, WAAPI only where JavaScript owns the geometry, and
   a no-motion path that changes state immediately.

---

## 6. Per-surface specification

Owner legend: `L` = `src/ui/css/lumina.css`, `lm` = `src/ui/js/lumina.js`
(`L.motion`), `W` = `window.css` / `window.js`, `O` = `overlay.css` /
`overlay.html`, `D` = `desktop.html`, `K` = `dock.html`, `T` = `topbar.html`,
`N` = `toasts.html`, `V` = `taskview.html`, `P` = `perf.html`, `A:<name>` = app.

### 6.1 Desktop

| Interaction | Motion | Duration / curve | Owner |
|---|---|---|---|
| Icon entrance (first paint / refresh) | opacity 0→1, scale .9→1, translateY 6px→0; stagger min(i,6)×24 ms; `backwards` fill so hover/press transforms still work | 280 ms `--ease-spring` | D `.di` `popIn` |
| Icon hover | tile bg; lift translateY(−2 px); icon translateY(−2 px) scale(1.03) | 110 ms `--ease-standard`; 160 ms `--spring-control` | D `.di`, `.di img` |
| Icon press | scale .95 | 110 ms `--spring-control` | D `.di:active` |
| Icon click | ripple from pointer (scale 0→2.6, opacity .18→0), clipped by `.rip` host; skipped in Subtle/Off | 520 ms `--ease-enter` | lm `L.ripple` + L `.ripple` |
| Icon focus | 2 px accent outline, offset 2 px; Enter launches | 110 ms | L `:focus-visible` |
| Icon select | accent tinted bg + border; rubber-band selection batched per rAF | 110 ms | D `.di.sel` |
| Double-click launch | icon pulse scale 1→.9→1.06→1 + glow ring `::before` opacity pulse; launch origin recorded; window opens from icon | 320 ms + 420 ms ring | D `.di.launching`, `lumina-launch-origin` |
| Icon drag | after 6 px: `.dragging` lift scale 1.04 + shadow overlay, tile follows pointer; release springs back to grid slot with carried velocity (`snap`) and clears inline styles | rAF spring `snap` ≈ 380 ms | D pointer handlers + lm spring |
| Desktop context menu | shared menu, origin at click point | 170 ms `--spring-ui` | lm `L.menu` |
| Wallpaper change | new `.wall` layer fades in above old; old removed after transition | 400 ms `--ease-enter` | D `.wall` |
| Widgets entrance | translateY 24px scale .98 → none, stagger 40 ms, `backwards` | 360 ms `--ease-enter` | D `.wg` `riseIn` |
| Widgets slide aside | translateX to `--wg-shift`; `will-change` only while `.sliding` (removed after 460 ms) | 420 ms `--ease-enter` | D `#widgets` |
| Calendar month | grid fade + 8 px slide in direction of travel | 180 ms `--ease-enter` | D `renderCal` |
| Theme shift | scoped colour crossfade on surfaces and text | 220 ms `--ease-standard` | L `html.theme-shift` |

### 6.2 Windows

| Interaction | Motion | Duration / curve | Owner |
|---|---|---|---|
| Open | origin from launch icon (clamped 8–92%); opacity 0→1, scale .92→1, translateY 8px→0 | 280 ms `--win-open` | W `#win` `winOpen`, `window.js init` |
| Close | from current computed transform/opacity → opacity 0, scale .985; native destroy on finish, 260 ms fallback; cancels any running min/restore first | 160 ms `--ease-exit` | `window.js W.close` (`winClose` keyframes) |
| Minimize (yellow / dock) | genie: translate toward dock icon vector, scale 1→.18/.14, opacity→0; origin at dock icon side | 340 ms `cubic-bezier(.5,0,.75,0)` | `window.js W.minimize` (`winMinGenie`) |
| Minimize (Ctrl+M / keys) | in-place scale .92→.18, opacity→0 | 300 ms `--ease-exit` | `window.js W.minimize('keys')` (`winMinScale`) |
| Restore | from dock vector + scale .34/.26/opacity 0 → none | 340 ms `--ease-enter` | `window.js L.on('restored')` / `winRestore` |
| Maximize / restore down | native geometry snaps; content settle opacity .9→1 scale .992→1 | 220 ms `--ease-enter` | `window.js L.on('state')` |
| Focus / inactive | accent border + ring; unfocused opacity .96, title dims; caps glyphs reveal on hover | 170–240 ms `--ease-standard` | W `#win`, `.titlebar .tt`, `.caps` |
| Drag | title dims immediately; native move | 110 ms | W `.titlebar.dragging` |
| Snap flyout | scale .94 translateY(−4px) → none, origin top right; layout cells hover accent; 14 ms stagger | 160 ms `--spring-ui` | W `.snapfly` |
| Resize | native; handles highlight | none | W `.rz` |
| Task-view zoom | card clicks close task view then activate; cards hover-scale | 240 ms `--spring-ui` | O/V `.tw` |

### 6.3 Dock

| Interaction | Motion | Duration / curve | Owner |
|---|---|---|---|
| Entrance | translateY(120%)→0 | 320 ms `--spring-soft` | K `dockIn` |
| Bell entrance | translateY(140%)→0, 80 ms delay | 320 ms `--spring-soft` | K `dockIn2` |
| Magnification | cosine falloff over 2.6× icon size, max +45%, quantised 1/50, rAF-coalesced; `.hot` disables transitions; leave springs back | per frame; leave 140–150 ms `--spring-control` | K `magnify`, `resetMagnify` |
| Hover lift (mag off) | icon translateY(−3 px) | 160 ms `--spring-control` | K `.it:hover .ic` |
| Press | icon img scale .86 + brightness | 160 ms `--spring-control` | K `.it:active .ic img` |
| Launch press | scale 1→.72→1 | 260 ms `--ease-enter` | K `.launching .ic` |
| Launch bounce | translateY 0→−20 px→0, 2 iterations; cleared at 1300 ms | 560 ms `cubic-bezier(.3,.8,.4,1)` | K `.bounce .ic` |
| Running indicator | dot scaleX 0→.4→1 + accent colour; active glow ring opacity; no width animation | 240 ms `--spring-control`; 170 ms | K `.dot`, `.act` |
| Minimize pulse | scale 1→1.22→1 | 420 ms `--spring-soft` | K `.pulse .ic` |
| Restore pull | scale 1.12→1 (only pointer away) | 300 ms `--spring-soft` | K `.pull .ic` |
| Tooltip | fade + translateY 4 px→0, 320 ms hover delay; suppressed under overlays/menus | 120 ms / 200 ms `--spring-control` | K `.tip` |
| Badge pop | scale .9→1 spring on count change; bell ring on new notification | 220 ms `--ease-spring`; 600 ms | K `#bell .n`, `.ring` |
| Icon add / remove | popIn 420 ms spring; popOut 260 ms then detach | 420 / 260 ms | K `.new`, `.out` |
| Start logo | rotate 90° when Start open | 500 ms `--spring` | K `.on .ic.logo img` |

### 6.4 Top bar

| Interaction | Motion | Duration / curve | Owner |
|---|---|---|---|
| Entrance | translateY(−100%)→0 | 220 ms `--ease-enter` | T `barIn` |
| Button hover / press | background tint; scale .95 | 110 ms spring | L `.tb` |
| Logo hover | rotate 45° scale 1.08 | 300 ms `--spring-control` | T `#logo img` |
| App name change | fade + translateY 4 px | 200 ms `--ease-enter` | T `nameIn` |
| Clock tick | opacity .55→1 + translateY(−2 px) | 180 ms `--ease-enter` | T `clockTick` |
| Tray icon change | scale 1→1.18→1 | 220 ms `--spring-control` | T `trayPop` |
| Hidden-apps chevron | rotate 180° when open | 160 ms `--ease-standard` | T `#tray-more svg` |
| Quick settings popover | scale .94 translateY(−4px)→none, origin top right | 160 ms `--spring-ui` | L `.qs-panel` |
| Search field | click opens the inline search field + results dropdown over the taskbar field; shortcut opens Spotlight | 240 ms `--ease-enter` | O `#search`, T `#tsearch` |

### 6.5 Start, Launchpad, Spotlight, Command palette

| Surface | Motion | Duration / curve | Owner |
|---|---|---|---|
| Start open | translateY(36px) scale(.97) → none; opacity 0→1; origin 50% 100% | 380 ms `--spring-ui`; 170 ms `--ease-standard` | O `#start` |
| Start close | reverse (fade + slide down) | 200 ms `--ease-exit` | O `#start` base |
| Pinned tiles | slideUp 12→0 + fade, stagger 24 ms cap 10, `backwards`; hover bg + icon lift/scale 1.06; press .94; ripple + launch pulse | 240 ms `--ease-enter`; 110–240 ms | O `.stagger`, `.gi` |
| Start panes | directional slide ±24 px + fade; height changes instantly (no height animation) | 220 ms `--ease-enter`; 160 ms opacity | O `.pane`, `showPane` |
| All apps rows | first 8 fade/slide 14 ms stagger; hover bg; press .98 | 180 ms `--ease-enter` | O `.alist .ai`, `showPane` |
| Search results | fade in; rows stagger 14 ms cap 6; selection tint | 170 ms; 140 ms | O `.sres`, `render` |
| Launchpad | backdrop fade 240 ms; search + icon grid rise 16 px / scale .985→1 240 ms; icons pop 200 ms translateY 8 px / scale .92→1 stagger 8 ms cap 10; hover bg + icon 1.08; press .9; launch scale→.92→2.2 fade 260 ms | as listed | O `#launchpad`, `.lpi` |
| Spotlight / Command | scale .96 translateY(−8px) → none; opacity; rows stagger; close 160 ms | 240 ms `--ease-enter`; 170 ms opacity | O `#search`, `#command` |
| Power menu | layer fade; deck scale .95 translateY(8px)→none; buttons slideUp stagger 30 ms; hover icon accent + scale 1.06; press .94 | 170 ms; 380 ms `--spring-ui`; 260 ms | O `#power` |

### 6.6 Control Centre, Notification Centre, OSD

| Surface | Motion | Duration / curve | Owner |
|---|---|---|---|
| Control Centre open | scale .94 translateY(−8px) → none, origin top right; opacity | 380 ms `--spring-ui`; 170 ms | O `#cc` |
| CC tiles | ccTileIn stagger 20 ms cap 5, `backwards`; hover bg; press .96; on-state icon scale 1.04 + accent | 220 ms `--spring-ui` | O `#cc .tile` |
| CC sliders | fill bar scaleX via `--v`; muted icon pop | 110 ms linear | O `.fat-slider .fill`, `setSlider` |
| Workspace / space chips | hover scale 1.08; active accent | 200 ms `--spring-control` | O `.desks .d i` |
| Notification Centre open | translateX(26px)→0; opacity; close reverse 200 ms | 380 ms `--spring-ui`; 170 ms | O `#nc` |
| Notification items | slideUp stagger 18 ms cap 6, `backwards`; dismiss translateX(110%) + fade; remaining items FLIP to new positions; swipe-to-dismiss with velocity + spring snap-back; clear-all 40 ms stagger | 220 ms; 220 ms `--ease-exit`; 220 ms `--ease-enter` | O `.nitem`, `renderNotifs`, lm FLIP/spring |
| Calendar month | fade + 8 px slide in direction; no reflow | 180 ms `--ease-enter` | O `renderCal` |
| Activity Centre | panel crossfade; ops rows enter; indeterminate bar translateX loop; determinate scaleX | 170 ms; 250 ms | O `#activity-w`, `.op-bar` |
| OSD (volume / brightness) | enters at top of toast stack: fade + translateY(−8px) scale(.98)→none; fill scaleX; auto-dismiss 1600 ms; suppressed while CC open and on initial load | 200 ms `--ease-enter`; 180 ms out | N `#osd`, lm |
| Toasts | see 6.7 | | |

### 6.7 Toasts

| Interaction | Motion | Duration / curve | Owner |
|---|---|---|---|
| Enter | translateY(−12px) scale(.98) + fade, `backwards` | 240 ms `--ease-enter` | N `tIn` |
| Stack insert / leave | existing toasts translate to make room via FLIP (translateY delta→0) | 200 ms `--ease-enter` | N `shiftUp` |
| Life bar | scaleX 1→0, paused on hover | 6000 ms linear | N `.toast .bar` |
| Hover | x button reveals; border brightens; timer pauses | 110 ms | N `.toast .x` |
| Swipe | resistance (0.75× left), opacity floor .45; dismiss at dx>100 px or \|v\|>0.5 px/ms; otherwise spring back carrying release velocity | rAF `snap` spring; dismiss 190 ms `--ease-exit` | N pointer handlers + lm spring |
| Dismiss | translateX(±110%) scale(.98) + opacity 0; remaining stack FLIPs up 180 ms; window unmaps when count = 0 | 190 ms `--ease-exit` | N `close` |

### 6.8 Menus, dialogs, keyboard overlays

| Surface | Motion | Duration / curve | Owner |
|---|---|---|---|
| Context / dropdown menu open | scale .94 translateY(−4px) → none + fade; origin at click point (flipped corner when opened upward/left) | 170 ms `--spring-ui` | L `.menu`, lm `L.menu` |
| Menu items | 12 ms stagger cap 5 on open; hover bg; press scale .97; keyboard focus ring | 110 ms | L `.menu .mi`, lm keyboard nav |
| Menu close | scale .96 translateY(−3px), opacity 0, pointer-events none | 140 ms `--ease-exit` | L `.menu.out` |
| Dialog open | scrim fade; card scale .92 translateY(10px) → none | 200 ms `--ease-standard`; 340 ms `--spring-ui` | L `.modal-bg`, `.modal` |
| Dialog close | scrim fade; card scale .95 translateY(6px) | 160 ms `--ease-exit` | L `.modal-bg.out` |
| Shortcuts overlay | scrim fade; panel translateY(10px)→none + fade | 240 ms `--spring-ui` | L `.shortcuts` |
| Alt+Tab switcher | backdrop fade; panel enters; item on-state lifts 2 px | 170 ms; 110 ms | L `.switcher` |

### 6.9 Task view, spaces, window switching

| Interaction | Motion | Duration / curve | Owner |
|---|---|---|---|
| Open | backdrop fade; cards twIn translateY(14px) scale(.9)→none stagger 40 ms cap 6, `backwards`; desktop tiles slideUp stagger 40 ms | 240 ms; 340 ms `--spring-ui` | O `#taskview`, V `.tw` |
| Card hover | thumbnail scale 1.035 + accent glow overlay opacity; close button reveals | 240 ms `--spring-ui`; 120/160 ms | O/V `.tw .th`, `.tw .h .x` |
| Close window from card | `.out` scale .9 translateY(14px) opacity 0; remaining cards FLIP; standalone re-renders with FLIP | 200 ms `--win-close`; 220 ms | V `.tw.out`, lm FLIP |
| Workspace / spaces switch | chip active state; tiles re-render with short crossfade; desktop widgets and wallpaper unchanged; toast-free | 220 ms `--ease-standard` | O `renderTaskview`, `#spaces-quick` |
| Task-view close | layer fade 200 ms, cards `.out` | 200 ms `--ease-exit` | O/V `close` |

### 6.10 App micro-interactions

Shared primitives in `lumina.css` cover all 19 apps:

| Primitive | Motion | Duration / curve |
|---|---|---|
| `.btn` | bg on hover; scale .96 on press; focus ring | 110 ms `--spring-control` |
| `.icon-btn` | bg/colour hover; scale .9 press | 110 ms |
| `.input`, `.search` | border + focus ring (box-shadow ring on ≤36 px control) | 170 ms `--ease-standard` |
| `.switch` | track colour; thumb translate 20 px + press stretch scaleX(1.33) about left edge (no width animation) | 240 ms `--ease-spring` / 110 ms |
| `.slider` | thumb scale 1.18 while dragging | 110 ms `--spring-control` |
| `.row` / `.row.click` | hover tint; clickable rows lift 4 px shadow via `::after` opacity, chevron nudges 3 px; press scale .995 | 110–170 ms |
| `.chip`, `.pill` | press scale .97; on-state accent | 110 ms |
| `.nav` | hover tint; active indicator `scaleY` 0→1; press .97 | 220 ms `--spring` |
| `.card` | static elevation; clickable cards lift via `::after` opacity | 170 ms |
| `.progress` / `.bar` | determinate updates via `scaleX` where continuous; indeterminate translateX loop (no margin/width animation) | 240 ms `--ease-standard`; 1.2 s loop |
| `.spinner` | rotate loop only while loading | 0.8 s linear |
| `.ripple` | pointer ripple clipped by `.rip` host; skipped in Subtle/Off | 520 ms `--ease-enter` |
| `.msg` / `.banner` / `.pill` states | fade + slide 6 px on appearance; colour crossfade on state change | 200 ms `--ease-enter`; 170 ms |

App-specific:

| App | Additions | Owner |
|---|---|---|
| Settings | `.page-in` 220 ms; nav indicator; swatches/themes/walls hover + stagger; storage bar `scaleX`; save status feedback | A:settings |
| Files | tabIn 180 ms; grid popIn stagger 12 ms; hover lift; details slideIn 200 ms; split pane slide/fade; nav indicator | A:files |
| Store | pageIn; hero slide crossfade 320 ms; cards cardIn 260 ms stagger 14 ms + lift; ring progress; detail popIn; rail indicator | A:store |
| Calculator | key press .94 + ripple; value pop 160 ms; history slides in without width animation | A:calculator |
| Welcome | steps slide ±36 px + fade; dots scaleX; option hover lift | A:welcome |
| About | logo spinIn 500 ms; staggered content rises | A:about |
| Photos | grid popIn stagger 12 ms; hover scale; viewer zoomIn 260 ms; strip | A:photos |
| Notepad | tabIn; findbar slide; dirty dot; markdown fade | A:notepad |
| Task Manager | sidebar collapse without width animation; row/page feedback | A:taskmgr |
| Performance | stat bars `scaleX`; presets hover/on | A:performance |
| Maintenance / Updates | progress + indeterminate bars transform-based; output reveal | A:maintenance, A:updates |
| AI Assistant | messages fade/slide in; typing dots (loading only) | A:ai-assistant |
| Compatibility / Check / Setup / Security / Rescue / Snip | tab/step crossfade; output reveal; shot popIn; segmented control | per app |

---

## 7. Accessibility

- **Focus visible**: `:focus-visible` 2 px accent outline, 3 px under
  `strong-focus`, never removed by animation; programmatic focus for menus,
  dialogs, task view cards and launcher items.
- **Keyboard paths**: Start/Launchpad/Search/Command inputs autofocus;
  menus support ↑/↓/Enter/Esc; Alt+Tab switcher supports arrows/Enter/Esc;
  task view cards are focusable and activate with Enter; desktop icons are
  focusable and launch with Enter.
- **Reduced motion**: see §4. Subtle keeps 120 ms opacity/colour fades; Off is
  immediate. CSS animations fill with `backwards` (not `both`) so final
  transforms never override hover/press/focus states.
- **No motion-only information**: running/active indicators are also colour +
  shape; loading has text or a labelled spinner; errors/success show text.
- **No layout shift**: transform/opacity only; the Start panel's height snaps
  while content animates rather than animating height.
- **RTL / Urdu**: transforms that are directional (pane slides, chevrons,
  toasts) use logical direction where it matters; text and layout mirroring is
  unchanged; motion never changes reading order.
- **High contrast / strong focus**: tinted selections gain explicit borders;
  focus outlines thicken; hover lifts remain subtle.

---

## 8. Traceability and verification

Every surface in §6 is owned by a specific CSS rule or JS function and is
covered by:

- **Source contracts** — `tools/test-motion.py` (tokens, curves, reduced
  motion, no permanent promotion, window state machine, dock bounds, toast
  swipe/FLIP, task-view guards, motion level validation, new checks for
  `L.motion`, layout-property bans and backward-fill hygiene).
- **Performance contracts** — `tools/test-performance.js` (settings rollback,
  reduced-motion CSS rule, dock rAF coalescing and read-before-write ordering,
  topbar timers, taskmgr polling) and `tools/test-performance.py`.
- **Runtime audit** — `tools/ui-audit.py` (headless Chrome: every shell surface
  and app renders without JS errors; Subtle level and OS reduced-motion cases).
- **Live VM** — WebKitGTK 2.54.3 on llvmpipe (VirtualBox): 30 fps screen
  recordings (`ffmpeg x11grab`) and stills for window open/close/minimize/
  restore, dock magnification/launch, Start/CC/NC/launchpad/task view, toast
  swipe, theme/wallpaper switch, Subtle/Off levels, and the Performance overlay
  FPS readout during heavy animations.

Verification results (test output, frame sequences, FPS numbers) are recorded
in the LUMI-19 report under the Captain's artifacts and summarised below.

### 8.1 Results recorded for this implementation

- `python tools/test-motion.py` — 23/23 pass (the 14 original contracts plus
  9 new checks: shared `L.motion` layer and spring presets, OS reduced-motion
  gate, no layout-property animations in shell CSS, backward fill on
  entrances, ephemeral `will-change`, keyboard-navigable menus, OSD and
  swipe-to-dismiss in the notification strip, transform-based switches and
  sliders, and the presence of this document and ADR-011).
- `bash tools/run-tests.sh` — 474 checks passed across 17 suites, including
  `tools/test-performance.js` (25/25), `tools/test-performance.py` (109),
  `tools/test-stage6.py` (16), the security, feature and platform suites.
- `python tools/ui-audit.py` — 38/38 surfaces render in headless Chrome with
  zero uncaught JS errors, settled `opacity: 1` / `visibility: visible` /
  `transform: none`, including the Subtle level and OS reduced-motion cases
  (`buttonTransition: 0.12s`), dock hover magnification, toast swipe/queue,
  and the window minimize/restore state machine.
- Live VM (VirtualBox, WebKitGTK 2.54.3, llvmpipe): the updated UI was
  deployed to `/usr/share/lumina/ui` and the shell restarted; stills were
  taken of the desktop, Start menu, Files window chrome and the Performance
  overlay, and 30 fps `ffmpeg x11grab` captures of Start, Control Center,
  Launchpad, Task View and Notifications. The Performance overlay read
  53/60 FPS at idle (1024x768, software rendering).
- Capture limits observed on llvmpipe: the overlay window is unmapped between
  opens, so WebKitGTK throttles its event stream (~1 s) and the first
  composite lands ~150-250 ms after the window is mapped; the 240-340 ms
  overlay entrance is therefore mostly complete by the first captured frame.
  App windows use an ARGB visual that `x11grab` does not include (VBoxManage
  screenshots do), so window open/minimize/restore motion is covered by the
  computed-style audit and the state-machine contracts rather than by frame
  sequences. Both effects are specific to the software-rendered VM; on
  hardware-accelerated sessions the entrances play in full.

---

## 9. Known limits and follow-ups

- **Dock magnification** still changes layout width/height by design (a pure
  transform would overlap neighbours or detach the pill background). It is
  bounded by rAF coalescing, 1/50 quantisation and read-before-write; a future
  compositor-level dock could be transform-only.
- **Window drag/snap previews** are owned by xfwm4 during a native move; the
  in-web snap flyout is animated, but a live drag-to-edge zone highlight needs
  compositor hooks outside the web UI.
- **Window maximize** geometry is native and snaps; only a 220 ms content
  settle plays. A true spatial morph requires frame-level window geometry from
  the compositor.
- **Desktop icon positions** are grid-owned; drag-lift is a tactile spring-back
  interaction, not free icon placement (no persistence API in 1.1).
- **OSD placement** lives in the notification strip (top-right) because the
  shell has no dedicated centred OSD window yet; a follow-up could add one in
  `lumina-shell`.
- **View Transitions** are available in WebKitGTK 2.54.3 but deliberately
  unused on llvmpipe due to full-page snapshot cost.
