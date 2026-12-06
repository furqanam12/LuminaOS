# Changelog

## 1.1-hardening (this tree, unreleased)

Everything below was verified against the shipped 1.0.1 tarball
(FIXES-1.0.1.md) and the 1.1 feature tree, and is covered by
`tools/test-security.py`.

### Ported 1.0.1 fixes (were missing from the 1.1 tree)

| Fix | What it restores |
|---|---|
| autologin service | installed systems always reach the desktop |
| vboxadd handling + guest userspace | shared clipboard, drag & drop, auto-resize |
| polkit rules (etc + vendor) | timezone / hostname / service settings work |
| `priv_prefix()` | Store installs and System Update work (broken `sudo -n true` probe) |
| GPU renderer detection (120 s cache) | About panel shows llvmpipe/hardware; `/api/sys` 168 ms → 22 ms |
| WebKit tuning | WebGL off + DOCUMENT_VIEWER cache model (idle RAM −~440 MB) |
| network IP fallback | `nmcli` → `ip` → `hostname -I`; iproute2/iputils-ping in the image |
| display primary fallback | first connected output is primary when xrandr flags none |
| **GPU policy correction** | `NEVER` is never auto-selected in VMs (llvmpipe black-desktop bug) — the 1.1 tree had re-introduced it |

### Security rebuild

- `Access-Control-Allow-Origin: *` removed from all response paths; the
  origin is echoed only for the real UI (`_origin_allowed()`: loopback Host,
  same Origin, no cross-site Sec-Fetch, JSON-only POST bodies)
- POST auth inverted to **default-deny**; data GETs now require the
  per-boot token as well (headers, or `?token=` for SSE / `<img>` URLs)
- CSP hardened (`object-src 'none'`, `frame-ancestors 'none'`,
  `base-uri`/`form-action 'self'`); `X-Content-Type-Options: nosniff`
  everywhere
- request logging no longer writes query strings (SSE token hygiene)
- `/ui/` static serving confined with realpath + separator-safe prefix
- new `/api/app/open` launches built-in apps through execve with a
  validated id instead of `sh -c` via `/api/run`
- all remaining `shell=True` string commands in api.py converted to
  argument lists
- `lumina-pkg`: archive members checked before extraction
  (absolute/`..` refused, `--no-same-owner`), AppImages install to
  `~/.local/bin` under `sudo`, `mktemp -d` for macOS archive inspection
- `lumina-ctl` sends the per-boot token

### Client

- `lumina.js`: `get()` attaches the token and bootstraps it on first 401;
  SSE connects with `?token=`; new `tokenUrl()` for `<img>` endpoints;
  `L.app()` uses `/api/app/open`
- `lumina-app`: same WebKit hardening as the shell

### Engineering

- git is the single source of truth; releases are tags, not patch zips
- `tools/test-security.py` (41 tests) + `tools/test-import-smoke.py`
- CI: full test matrix on every push; reproducible ISO on every tag

### Dead/broken features found and fixed (second sweep)

- **Clipboard history was 100% non-functional**: nothing ever called
  `clipboard_add()`; the bash `lumina-clipboard-daemon` meant to record
  was never installed by build.sh — and it wiped the whole history file
  whenever the clipboard was empty, and used the opposite ordering of the
  API code.  The daemon is deleted; a Python `_clipboard_watcher()` now
  runs inside the shell process (opt-out via `LUMINA_CLIPBOARD=0`)
- clipboard storage hardened: 0600 file / 0700 dir (history can hold
  passwords), 8 KB per-entry cap, atomic writes, consecutive dedupe
- **the Settings "Delete" button crashed**: the UI sent the item index as
  a string (from a DOM id) and `clipboard_clear` compared `0 <= "0"` →
  TypeError → 500.  Indexes are now coerced with `int()`
- **"Copy top item" copied the oldest entry**: history/copy/clear are now
  consistent — index 0 is always the newest entry
- **`lumina-auto-updates.service` was doubly broken**: `ExecStart` used
  `&&`/`|` which systemd (not a shell!) passes to apt-get as literal
  arguments *and* build.sh never installed the units.  ExecStart now
  wraps in `/bin/sh -c` (and actually updates instead of `--dry-run`,
  with safe conffile handling), units are installed and the timer
  enabled
- `lumina-session` crash-supervisor backoff; audit log size-capped;
  guest validation + benchmark tools send the per-boot token

### UI repair sweep (third pass — "nothing happens" bugs)

Every fix below was a control that rendered correctly but did nothing when
used.  Verified statically: all inline scripts parse (`node:vm`), every
`/api/*` the UI calls exists (47 GET / 59 POST routes), and no lookup
targets an element id that the page never creates.

**Whole surfaces that were dead**

- **Task View was completely non-functional.**  `taskview.html` shadowed
  `window.Lumina` with `{}`, never loaded `js/lumina.js`, and called
  `window.parent.L`.  The shell also pushed raw `{cmd:"windows"}` JSON and
  waited for a `ready` message that has no handler.  Page rewritten to use
  the shared library, render token'd `/api/winthumb` previews, and
  activate / close / dismiss on Esc and click-outside; the shell now
  creates the window once, reuses it, guards its timer and pushes
  `send("windows", …)` events.
- **The performance overlay never updated.**  Same shadowing bug, and
  `_perf_tick` fed `{"cmd":"perf-tick",…}` straight into
  `evaluate_javascript` — which is not an expression — while sending
  absolute byte counters.  Page rewritten around `L.on('perf')`; the shell
  now emits `cpu/mem/disk/rx/tx/uptime` with per-interval network deltas.
- **File Explorer's right-click menu never opened.**  `itemMenu()` tested
  an undeclared `n`, so every contextmenu threw before building the menu.
  Replaced with `!multi`.

**Settings**

- the `display` page was defined **twice** in the `PAGES` object; the
  second definition won, so brightness, night light, theme, animation
  effects and the resolution auto-revert prompt were unreachable.  Merged
  into a single page: brightness, night light, theme, per-output
  resolution with a 12-second keep/revert prompt, animation effects.
- **Power page: five dead controls.**  Lock, Sleep, Restart, Shut down and
  "Turn off screen after" rendered with no handlers at all.  Wired to
  `/api/power` (with confirm dialogs for restart/shutdown) and to a new
  `blank` setting.
- **Bluetooth switch was fake** — hardcoded `true`, unwired, and
  `bt_get()` returned only `available`.  It now reports the real radio
  state, `POST /api/bt` toggles it through `rfkill`, and the switch reverts
  if the call fails.

**Window chrome and launcher**

- double-clicking a titlebar did nothing: `mousedown` *and* `dblclick`
  each sent a `maximize`, so the two toggles cancelled.  The `dblclick`
  handler is gone.
- titlebars rendered `<img src="">` (broken-image glyph) whenever an app
  passed no icon.
- Start / Launchpad launched unpinned apps **twice**: `overlay.launch()`
  calls `L.ui('dock-launch')` *and* `L.launch()`, and the dock's handler
  launched again.  `bounce()` is now separate from `launch()` and
  `dock-launch` only bounces.
- the dock's item click handler ran a bare `L.ripple;` property read where
  a ripple call was intended.
- the Control Centre's "Task view" tile had no click handler while every
  sibling tile did.
- `Super`+`L` / `Super`+`D` sent native `lock` / `desktop` messages the
  shell has no branch for; they now go through `/api/ui` like
  `lumina-ctl` does.

**Dialogs and editors**

- `L.dialog()` only honoured Enter/Escape when it had a text field, and the
  global Escape handler returns early — so modal confirmations could not be
  dismissed from the keyboard at all.  Every dialog now gets a
  capture-phase key handler, resolves exactly once, can be dismissed by a
  timer via `bg.close()`, and focuses its primary button.
- Notepad's `closeDoc()` treated **Cancel as "don't save"** and closed the
  tab (the cancel branch was an empty `if` stub).  Cancel and Escape now
  keep the tab open.
- toast banners could run their close animation twice (auto-timer plus a
  click), producing a negative margin and a stray hit-region update.

**Backend glue added for the above**

- `apply_blank()` (xset screensaver/DPMS) + `blank` setting default,
  applied at login and on change
- `bt_set()` and `POST /api/bt` (rfkill block/unblock), `bt_get()` now
  reports `enabled`

### Live boot + render sweep (fourth pass)

Booted the installed VM and rendered every shell/app surface again at 1920x1080
with a local API mock (`tools/ui-harness.py`, `tools/ui-shot.py`), then fixed:

- **Start / Search panels had a fixed 660 px height** — a short Pinned grid and
  two search results left hundreds of pixels of dead space.  The panel now fits
  the visible pane; only the scrolling All-apps list keeps the full height.
- **Control Centre's five quick tiles overflowed a four-column grid**, leaving
  "Power" alone on a second row.  All five now share one uniform row, and
  "Task view" uses the same icon-and-label markup as its neighbours.
- **The notification calendar always drew 42 cells**, so months that need only
  five weeks had a sixth row clipped by the panel.  It now draws whole weeks
  only.
- **Dock tooltips were painted over the open Start menu / Launchpad** (the dock
  is a separate always-on-top window).  Tooltips are suppressed while an
  overlay owns the screen.
- **The Performance overlay was unreachable** — no keybinding, desktop entry or
  `lumina-ctl` verb existed.  `Super+P` now toggles it.
- **Alt+Tab's switcher sent an unimplemented `window_action("present")`**, so
  Enter did nothing.  `present` now restores and activates the window, and
  `activate` also unminimises it.
- **Opening Launchpad before `/api/apps` resolved left a permanently empty
  grid**; the open surface now re-renders when the list arrives.
- **Four apps had no icon in the UI icon set** (Compatibility Wizard, Install,
  Kali Terminal, First-run setup) and fell back to a generic white document.
  Original SVGs were added to `tools/gen-icons.py`; Kali Terminal now has its
  own `.desktop` icon so it is no longer identical to Terminal.
- removed a duplicated `reduce-motion` class toggle in `applySettings()`.

## 1.1 (as shipped, before this tree)

- lumina-terminal, Kali terminal integration, waydroid/compat tooling
- GRUB safe-graphics recovery entry, installer desktop entry
- clipboard history, auto-updates timer, notification rules
- ⚠ missing all 1.0.1 fixes listed above; wildcard CORS on the API
