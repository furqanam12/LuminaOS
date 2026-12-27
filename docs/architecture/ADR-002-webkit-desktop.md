# ADR-002-webkit-desktop — HTML/CSS/JS interfaces in WebKitGTK

Status: Accepted (2026-12-23)

## Original problem
The desktop shell and built-in applications needed a rich, consistent UI that a
small team could iterate quickly without maintaining a native C++/GTK widget
toolkit for every panel.

## Options considered
1. Native GTK4/C++ widgets throughout.
2. WebKitGTK 4.1 (WebKit2 API on GTK3) minibrowsers served by an in-process
   local API.
3. Electron (bundled Chromium per app).

## Decision
Option 2: WebKitGTK 4.1 minibrowsers served from the local API on loopback, with
a shared `lumina.css` / `lumina.js` component library (Lumina Prism).

## Reasons
Fast iteration, strong layout/typography tooling, one shared design system,
modest footprint compared with bundling Chromium per app.

## Disadvantages
Higher per-surface memory than raw GTK; requires careful WebKit hardening,
CSP and escaping; desktop integration is mediated through the local API.

## Evidence
`src/bin/lumina-shell`, `src/bin/lumina-app` (WebKit settings: file access from
file URLs, universal access from file URLs and WebGL disabled),
`src/ui/js/lumina.js`, `src/ui/css/lumina.css`, `tools/test-security.py` (CSP,
nosniff, token gate, origin policy).

## Reconsider when
Profiling in `LuminaBench` demonstrates WebKit's memory cost materially exceeds
a native rewrite for the same functionality on the reference hardware.
