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

## 1.1 (as shipped, before this tree)

- lumina-terminal, Kali terminal integration, waydroid/compat tooling
- GRUB safe-graphics recovery entry, installer desktop entry
- clipboard history, auto-updates timer, notification rules
- ⚠ missing all 1.0.1 fixes listed above; wildcard CORS on the API
