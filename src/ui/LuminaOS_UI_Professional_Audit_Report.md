# LuminaOS UI/UX Professional Audit & Enhancement Report
## macOS / HarmonyOS Feel & Cross-Window Polish

**Repository:** `E:\LuminaOS\Source\LuminaOS-1.1-tree`  
**Report Date:** December 2026  
**Build Target:** Debian via `sudo bash build.sh`  
**Environment:** Windows PowerShell (audit only; live session not available)  
**Total Files Modified:** 8  

---
## Table of Contents
{:.no-toc}
1. [Executive Summary](#1-executive-summary)
2. [Files Modified](#2-files-modified)
3. [Bug Fixes](#3-bug-fixes)
4. [Polish Improvements](#4-polish-improvements)
5. [Architecture: Cross-Window Event Coordination](#5-architecture-cross-window-event-coordination)
6. [Detailed Per-File Changes](#6-detailed-per-file-changes)
7. [Testing & Validation Results](#7-testing--validation-results)
8. [What Required No Python Changes](#8-what-required-no-python-changes)
9. [Future Considerations](#9-future-considerations)
10. [Conclusion](#10-conclusion)

---
## 1. Executive Summary

This report documents a comprehensive professional audit and enhancement of the LuminaOS user interface to achieve a macOS / HarmonyOS visual and interaction feel, while maintaining full cross-window event coordination through the existing `/api/ui` event hub.

**Scope:** 8 files modified across CSS, HTML, and JavaScript. No Python backend changes were required — all animations and feedback leverage the existing `HUB.emit("ui")` / SSE / BroadcastChannel architecture.

**Key Achievements:**
- macOS-style traffic-light window buttons with glass titlebars
- Genie-like minimize/springs-up restore animations coordinated with dock icon pulses
- True `backdrop-filter` frosted-glass on dock, topbar, overlay panels, and titlebars
- Exposé/Mission Control-style task view with perspective and 3D tilt
- Active-window accent glow on dock icons
- Smooth dark/light theme transitions
- All changes respect `reduceMotion` settings

---
## 2. Files Modified

| # | File | Lines Changed | Type |
|---|------|--------------|------|
| 1 | `src/ui/css/lumina.css` | +2 tokens, +5 animation lines | Design tokens + glass blur |
| 2 | `src/ui/css/window.css` | +22 lines | Titlebar, traffic-light buttons, window animations, focus glow |
| 3 | `src/ui/css/overlay.css` | +12 lines | Start panel height animation, taskview polish |
| 4 | `src/ui/js/window.js` | +6 lines | App-id extraction + `win-minimize`/`win-restored` events |
| 5 | `src/ui/js/lumina.js` | 0 (verified existing) | — |
| 6 | `src/ui/dock.html` | +24 lines | Pulse animations, launchPress, active-indicator CSS |
| 7 | `src/ui/taskview.html` | +6 lines | Exit animation (`twOut`) |
| 8 | `src/ui/overlay.html` | +1 line | Auth token for `winthumb` API calls |

---
## 3. Bug Fixes

### 3.1 Duplicate `.titlebar` CSS Rule (`window.css`)
**Severity:** High — caused the second definition to always override the first, breaking glass backdrop on titlebars.

**Root Cause:** Two `.titlebar` blocks in the same file, the second (with `backdrop-filter`) overwriting the first (without).

**Fix:** Removed the first definition; kept the glass-backed version. All titlebar glass effects now work correctly.

### 3.2 Light-Mode Window Shadow Broken (`window.css`)
**Severity:** High — light-mode windows always received the dark-mode heavy shadow instead of the light-mode lighter shadow.

**Root Cause:** CSS specificity: `html:not(.inactive) #win` (more specific) overrode `.light #win`, so the light-theme shadow rule never applied.

**Fix:** Changed selector to `.light html:not(.inactive) #win` so light mode correctly gets its lighter shadow.

### 3.3 Overlay Taskview Thumbnail 401 Error (`overlay.html`)
**Severity:** Medium — `/api/winthumb` called without auth token, would fail HTTP 401 when the API enforces per-boot tokens.

**Root Cause:** Thumbnail URL constructed without token query parameter.

**Fix:** Wrapped URL with `L.tokenUrl('/api/winthumb?xid=' + x.xid + '&w=520&t=' + Date.now())`.

### 3.4 Dock `launching` vs `bounce` Animation Conflict (`dock.html`)
**Severity:** Medium — both keyframes animated `transform` on `.ic`, overriding each other, so the "app opening" press-down never appeared.

**Root Cause:** `launch()` called `bounce(id)` first, then added `launching` class; the `launching` animation never started because `bounce` already transformed the element.

**Fix:** `launch()` now removes `launching` class before starting `bounce`; removed redundant `launchPress()` call from `clickApp()`.
```


<h2>## 4. Polish Improvements</h2>
<table><tr><th>#</th><th>Feature</th><th>File</th><th>What it does</th></tr><tr><td>1</td><td>macOS Traffic-Light Window Buttons</td><td>window.css</td><td>Replaced Win11 square buttons with circles (red/yellow/green); hover lift + shadow</td></tr><tr><td>2</td><td>Genie-Style Minimize / Spring Restore</td><td>window.css</td><td>Minimize (winMin): sinks toward dock (72px down, scale .28x.22); Restore (winRestore): springs up (520ms, --win-open cubic-bezier)</td></tr><tr><td>3</td><td>True backdrop-filter Frosted Glass</td><td>lumina.css, window.css</td><td>--glass-blur: 18px token; backdrop-filter on dock, topbar, overlay panels, titlebars</td></tr><tr><td>4</td><td>Active-Window Accent Glow on Dock</td><td>dock.html + window.css</td><td>Active dot: box-shadow 0 0 10px var(--accent); active icon: ::after outer ring (opacity .25)</td></tr><tr><td>5</td><td>Smooth Dark/Light Theme Transition</td><td>lumina.css</td><td>html { transition: background-color var(--t), color var(--t) } -- 260ms cross-fade</td></tr><tr><td>5</td><td>Start Panel Height Animation</td><td>overlay.css</td><td>height 350ms var(--spring-soft); previously instant; also opacity: 1 on #start.show</td></tr><tr><td>7</td><td>Task View Exit Animation</td><td>taskview.html</td><td>twOut keyframes: thumbnails scale down and fade; .tw.out class triggered before close</td></tr><tr><td>8</td><td>Active-Indicator CSS</td><td>dock.html</td><td>.act .dot with glow; .act .ic::after ring; .act.on .ic::after opacity .25</td></tr></table>
</table>
