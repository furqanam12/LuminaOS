# LuminaOS API Reference

LuminaOS exposes a local HTTP + Server-Sent-Events API on `127.0.0.1:7700` (port configurable via `LUMINA_PORT`; the shell falls back to the next free port and publishes the active port in `~/.cache/lumina/api-port`). The shell UI and all built-in apps communicate through it.

## Base URL

```
http://127.0.0.1:7700
```

All JSON endpoints return `application/json`. HTML UI pages are served under `/ui/` (and `/` serves `/ui/desktop.html`). This document mirrors the routes in `src/lib/lumina/api.py` (`route_get` / `route_post`).

## Authentication and request policy

- **Per-session token.** Each `lumina-shell` rotates a random 256-bit token at session start (`ensure_token(rotate=True)`) and stores it in `~/.cache/lumina/api-token` (mode `0600`). Stale tokens from previous sessions are invalid.
- **POST is default-deny.** Every `POST` route requires `X-Lumina-Token` (constant-time compare); unknown endpoints return `404` once authenticated.
- **Data GETs require the token** via `X-Lumina-Token` or `?token=` (the query form exists for `EventSource` and `<img>` consumers).
- **Tokenless GETs** are limited to:
  - `/api/health` — always open.
  - The pixel/asset routes (`/api/icon`, `/api/fs/thumb`, `/api/winicon`, `/api/wallpaper/blur`, `/api/wallpaper/file`, `/api/wallpaper/preview`, `/api/wallpaper/sized`) — allowed without a token only when the request carries browser same-origin headers (`Sec-Fetch-Site: same-origin` or a `Referer` from an allowed origin). `/api/winthumb` requires the token.
- **No token bootstrap endpoint.** `GET /api/auth/token` was removed and returns `404`. `lumina-shell` and `lumina-app` inject the per-session token into their own WebKit pages at document start as `window.__LUMINA_TOKEN__` (restricted to the loopback origin); native clients read the `0600` token file.
- **Honest boundary.** This protects against other local users, cross-site pages and DNS rebinding. The token file is `0600`, so other OS users cannot read it from disk, and no HTTP request can obtain the token without already holding it. It is **not** a boundary against processes of the same user that can read the `0600` token file (or inspect the shell's WebKit processes). The tokenless pixel routes accept forgeable same-origin headers from local processes, but are confined to pixel data and never expose the token. See `KNOWN-ISSUES.md`.
- **Origin/Host gate** (before routing): `Host` must be a loopback name with the session port; a present `Origin` must be an allowed loopback origin; `Sec-Fetch-Site: cross-site` is refused; `POST` requests that send a `Content-Type` must use `application/json`.
- **Rate limits** (sliding window; keyed by a digest of the session token when authenticated, otherwise by client IP): 60/10 s for data GETs, 1200/10 s for asset GETs and `/api/events`, 30/10 s for mutating POSTs, 10/60 s for the auth bucket (`/api/password`, `/api/users/password`, `/api/users/add`, `/api/users/remove`).
- **Audit log:** every `/api/` request is logged (path only, never query strings) to `~/.cache/lumina/audit.log` (rotated to `audit.log.1` past 512 KB); `/ui/` static files and `OPTIONS` are not logged.
- **Client helper:** `lumina.js` `L.get()` and `L.post()` send `X-Lumina-Token` from the host-injected `window.__LUMINA_TOKEN__` (never fetched over HTTP or persisted in `localStorage`); `L.tokenUrl()` appends `?token=` for `<img>`/binary consumers.

## Events (SSE)

- `GET /api/events` — `text/event-stream` (token via header or `?token=`; counted in the asset rate-limit bucket). Sends `: hello\n\n` on connect, then `data: {"event":"<name>","data":{...}}\n\n` messages and a `: ping\n\n` keep-alive every 15 seconds. Event names: `settings`, `ui`, `job`, `notification`, `notification-action`, `notifications-changed`, `net`, `audio`, `brightness`, `power-profile`, `apps-changed`, `backup-done`, `ops`, `launching`, `windows` and `snip`.

## Errors

All endpoints return JSON. Standard status codes:

- `400` — bad request / validation error (also a request body over 4 MB)
- `401` — authentication required (missing or invalid token)
- `403` — forbidden origin (Host/Origin/Sec-Fetch-Site/JSON gate) or path traversal on `/ui/`
- `404` — unknown endpoint or resource not found
- `413` — file too large (`/api/fs/read` > 8 MB)
- `429` — rate limited
- `500` — internal server error (traceback printed to the shell log)
- `503` — trusted session locker unavailable (`POST /api/power` `lock`/`suspend`/`hibernate`), hibernate unsupported, `POST /api/snip` when the shell is not running, `POST /api/app/open` when the app cannot start, or `POST /api/power` `shutdown`/`reboot` when the command cannot start

## CORS and headers

There is **no wildcard CORS**. `Access-Control-Allow-Origin` is echoed only when the request `Origin` is one of the allowed loopback origins (`http://127.0.0.1:<port>`, `http://localhost:<port>`, `http://[::1]:<port>`); `OPTIONS` preflight is answered for those origins. JSON and file responses carry `X-Content-Type-Options: nosniff` and `Referrer-Policy: same-origin`; HTML responses also carry a hardened `Content-Security-Policy` (`frame-ancestors 'none'`).

## Health and auth

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/health` | GET | Liveness check: `{"ok":true,"service":"lumina-api","version":"1.0"}`. Always open. |
| `/api/auth/token` | GET | Removed in 1.1.1; always returns `404` (`{"error":"not found"}`). The token is injected into the shell's own WebKit pages by `lumina-shell`/`lumina-app`. |

## System and session

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/sys` | GET | System info: user, fullname, hostname, os, version, codename, kernel, cpu, cores, mem, disk, diskFree, vendor, product, gpu, gpuRenderer, softwareGL, uptime, live, arch, safeMode |
| `/api/stats` | GET | Live stats (1 s cache): cpu, percpu, cpuReady, cpuAvailable, ioReady, mem, swap, diskRead, diskWrite, netRecv, netSent, disk, procs (process count), uptime, freq, plus optional battery and temp |
| `/api/apps` | GET | List installed applications |
| `/api/first-run/status` | GET | First-run setup status |
| `/api/first-run/complete` | POST | Complete first-run setup (refused in the live session) |
| `/api/system/check` | GET | Installed-boot checks used by first-run setup |
| `/api/readiness` | GET | Grouped daily-driver readiness (`ok`, `checks`, `categories`); powers System Check |
| `/api/help/guide` | GET | Locate installed user guides and pick the default for the UI language (`ok`, `path`, `language`, `guides`) |
| `/api/policy` | GET | Lifecycle policy computed from settings and live stats |
| `/api/live-policy` | GET | Live-session policy description (`live` plus policy fields) |
| `/api/services` | GET | Service list |
| `/api/startup` | GET | Autostart app list |
| `/api/startup` | POST | Enable/disable an autostart app (body: `{id, enabled}`) |
| `/api/service` | POST | `systemctl` action (body: `{action, name}`; action is start/stop/restart/reload/enable/disable/status) |
| `/api/timezones` | GET | Time zones and current zone (`zones`, `current`) |
| `/api/timezone` | POST | Set time zone (body: `{zone}`) |
| `/api/hostname` | POST | Set hostname (body: `{name}`) |
| `/api/terminal/status` | GET | Installed terminal emulators and Kali profile/repo state |
| `/api/terminal` | POST | Launch a terminal (body: `{mode: "standard\|kali", cwd?}`; `path` is accepted as an alias for `cwd`) |
| `/api/terminal/kali` | POST | Launch the Kali terminal profile |
| `/api/input/accel` | POST | Set pointer speed (body: `{value}` from -10 to 10) |
| `/api/input/touchpad` | GET | Pointer/touchpad capabilities and effective libinput values |
| `/api/input/touchpad` | POST | Set touchpad/pointer options (body: `{tapToClick?, naturalScroll?, disableWhileTyping?, scrollMethod?: "twofinger\|edge\|both", pointer?: -10..10}`) |
| `/api/network/editor` | POST | Launch `nm-connection-editor` |
| `/api/diagnostics/export` | POST | Export diagnostics (logs omitted unless privacy setting allows) |
| `/api/install/launch` | POST | Launch the installer (`lumina-install`) |

## Settings and drafts

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/settings` | GET | Get all user settings |
| `/api/settings` | POST | Update settings (body: JSON object). Performance/motion keys are validated via `performance_patch()`; `language`, `toastPosition` and `wallpaper` are validated in `set_settings()`. |
| `/api/settings/export` | GET | Settings export envelope (`format: "lumina-settings"`, `version`, `exported`, `settings`) |
| `/api/settings/import` | POST | Import settings (body: `{format: "lumina-settings", settings: {...}}`; keys validated against defaults) |
| `/api/settings/reset` | POST | Reset settings to defaults (saves the previous configuration as a revision and reapplies the native theme) |
| `/api/settings/revisions` | GET | Settings revision list (`ok`, `current`, `items`: `{rev, time, changed}`) |
| `/api/settings/restore` | POST | Restore a settings revision (body: `{rev}`) |
| `/api/settings/state` | GET | Requested, saved and effective settings (`requested`, `saved`, `effective`: `{policy, brightness}`, `revision`) |
| `/api/drafts` | GET | Notepad drafts (`items`) |
| `/api/drafts` | POST | Save/delete/clear a draft (body: `{action: "save\|delete\|clear", id?, path?, text?}`) |

Known settings keys: `theme`, `accent`, `wallpaper`, `reduceMotion`, `motionLevel`, `transparency`, `lockOnStartup`, `dockSize`, `dockMagnify`, `clock24`, `focus`, `focusUntil`, `quietStart`, `quietEnd`, `notificationRules`, `widgets`, `pinned`, `startPinned`, `brightness`, `displayOutput`, `displayMode`, `keyboardLayout`, `pointer`, `touchpadTap`, `touchpadNaturalScroll`, `touchpadDwt`, `touchpadScrollMethod`, `nightLight`, `blank`, `uiScale`, `highContrast`, `strongFocus`, `screenReader`, `performancePreset`, `powerMotionCap`, `perfShadows`, `language`, `toastPosition`, `privacyClipboard`, `privacyThumbnails`, `privacyDiagnostics`, `backupDir`, `lensHistory`, `lensContentIndexing`, `lensFileSearch`, `lensExcludedDirs`, `dataSaver`, `dsAutoWallpapers`, `dsCatalogueRefresh`, `dsShowUpdateSizes`, `dsResumableDownloads`, `dsPreferLocalSearch`.

## Windows, workspaces, processes

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/windows` | GET | List open windows (`xid`, `title`, `appId`, `geom`, `app`, `icon`, `active`, `minimized`, `maximized`, `workspace`, `pid`, `class`) |
| `/api/winicon` | GET | Window icon PNG (`?xid=...`; open with same-origin gate) |
| `/api/winthumb` | GET | Window thumbnail JPEG (`?xid=...&w=480&g=...`; requires the token; `w` clamped 32–1024) |
| `/api/workspaces` | GET | Workspace list (`{count, active}`) |
| `/api/window` | POST | Window action (body: `{xid, action}`; action is `activate`, `present`, `minimize`, `maximize`, `close`, `toggle`, or `ws:<n>` to move to workspace `n`) |
| `/api/workspace` | POST | Switch workspace (body: `{n}`) |
| `/api/procs` | GET | List processes (`pid`, `name`, `user`, `mem`, `cpu`, `status`, `cmd`, `nice`, `ppid`, `io`, `app`) |
| `/api/proc/kill` | POST | Terminate/kill a process (body: `{pid, force?}`) |
| `/api/proc/efficiency` | POST | Set process nice level (body: `{pid, on?}`) |
| `/api/icon` | GET | App icon (`?name=...&size=64`; open with same-origin gate) |

## File system

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/fs/list` | GET | Directory listing (`?path=...&hidden=1`) |
| `/api/fs/places` | GET | Bookmarks, drives and home path |
| `/api/fs/recent` | GET | Recent files (`?limit=12`) |
| `/api/fs/search` | GET | File search (`?q=...`) |
| `/api/fs/raw` | GET | Download a file (`?path=...`) |
| `/api/fs/thumb` | GET | Thumbnail JPEG (`?path=...`; open with same-origin gate; 404 when `privacyThumbnails` is off) |
| `/api/fs/read` | GET | Read a text file (`?path=...`; 413 above 8 MB) |
| `/api/fs/open` | POST | Open a path with the default app (body: `{path}`) |
| `/api/fs/write` | POST | Write text to a file (body: `{path, text}`) |
| `/api/fs/mkdir` | POST | Create a directory (body: `{path, name?}`) |
| `/api/fs/newfile` | POST | Create a new file (body: `{path, name?}`) |
| `/api/fs/rename` | POST | Rename (body: `{path, name}`) |
| `/api/fs/trash` | POST | Move to trash (body: `{paths: [...]}`) |
| `/api/fs/delete` | POST | Permanently delete (body: `{paths: [...]}`) |
| `/api/fs/emptytrash` | POST | Empty trash |
| `/api/fs/restore` | POST | Restore from trash (body: `{path}`) |
| `/api/fs/copy` | POST | Copy/move (body: `{paths, dest, move?, conflict?: "rename\|skip\|replace"}`) |
| `/api/fs/archive/extract` | POST | Extract archive (body: `{path, dest?}`) |
| `/api/fs/archive/create` | POST | Create zip (body: `{paths, dest?, name?}`) |
| `/api/fs/permissions` | POST | Get/set file permissions (body: `{path, mode?}`; returns `info`) |
| `/api/fs/mount` | POST | Mount a device (body: `{dev}`) |

## Wallpapers

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/wallpapers` | GET | List available wallpapers with credits |
| `/api/wallpaper/file` | GET | Serve wallpaper image (`?name=...`; defaults to current; open with same-origin gate) |
| `/api/wallpaper/blur` | GET | Blurred wallpaper variant (`?name=...&w=640&h=360`; open with same-origin gate) |
| `/api/wallpaper/preview` | GET | Cached 520x360 preview (`?name=...`; open with same-origin gate; serves the original without caching when `privacyThumbnails` is off) |
| `/api/wallpaper/sized` | GET | Screen-sized cached wallpaper copy (`?name=...&w=1920&h=1080`; open with same-origin gate) |
| `/api/wallpaper/upload` | POST | Copy a user image into wallpapers and set it (body: `{path}`) |

## Audio, network, Bluetooth, display, power

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/audio` | GET | Get volume/muted state |
| `/api/audio` | POST | Set volume/muted (body: `{volume?, muted?}`) |
| `/api/audio/input` | GET | List input devices |
| `/api/audio/input/set` | POST | Set default input source (body: `{device}`) |
| `/api/audio/outputs` | GET | List output sinks with descriptions and the default sink |
| `/api/audio/output/set` | POST | Switch default output sink (body: `{device}`; runs `lumina-pkg audio-sink`, falls back to `pactl`) |
| `/api/net` | GET | Network devices, Wi-Fi scan, connectivity |
| `/api/net` | POST | Toggle networking (`{enabled}`) or connect to Wi-Fi (`{connect: SSID, password?}`) |
| `/api/bt` | GET | Bluetooth availability, radio state and paired devices (`devices`: `{address, name, connected}`) |
| `/api/bt` | POST | Enable/disable radio (`{enabled}`) or device action (`{action: "pair\|connect\|disconnect\|remove\|scan", address?}`) |
| `/api/display` | GET | Connected outputs, current mode, available modes |
| `/api/display` | POST | Set output mode (body: `{output, mode}`) |
| `/api/display/capabilities` | GET | Display capability description (10 capabilities, fallback levels) |
| `/api/display/brightness/get` | GET | Brightness level, saved value, support and mechanism |
| `/api/display/brightness` | POST | Set brightness (body: `{level}` from 0 to 100) |
| `/api/power` | POST | Power action (body: `{action}`: `lock`, `shutdown`, `reboot`, `suspend`, `hibernate`, `logout`). Lock/suspend/hibernate use the trusted session locker and return `503` if none is available; hibernate also returns `503` when unsupported (see `/api/power/capabilities`). |
| `/api/power/profile/get` | GET | Current performance profile |
| `/api/power/capabilities` | GET | Hibernate capability (`{hibernate, reason}`) |
| `/api/power/profile` | POST | Set performance profile (body: `{profile}`: `balanced`, `low-power`, `custom`, `powersaver`, `performance`) |
| `/api/firewall/status` | GET | UFW status |
| `/api/firewall/toggle` | POST | Enable/disable firewall (body: `{on}`; runs `lumina-pkg firewall-enable\|disable`) |

## Printers

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/printers/list` | GET | CUPS printers (`printers`: `{name, default, status}`), `available`, `default` |
| `/api/printers/add` | POST | Add a printer and make it default (body: `{name, uri}`; `lumina-pkg printer-add`) |
| `/api/printers/default` | POST | Set the default printer (body: `{name}`; `lumina-pkg printer-default`) |
| `/api/printers/remove` | POST | Remove a printer (body: `{name}`; `lumina-pkg printer-remove`) |
| `/api/printers/discover` | POST | Discover network printers (body `{uri?}`; returns `found`: `{uri, kind}[]`) |

## Users and password

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/users` | GET | List logged-in users with memory/process counts |
| `/api/users/list` | GET | Local accounts (UID ≥ 1000) with `name`, `uid`, `home`, `shell`, `fullname` |
| `/api/users/add` | POST | Create an account (body: `{name, fullname?, password}`; `lumina-pkg user-add`, sudo group) |
| `/api/users/remove` | POST | Delete an account and its home (body: `{name}`; refuses the signed-in account and `lumina`) |
| `/api/users/password` | POST | Set another user's password (body: `{name, password}`; `lumina-pkg user-passwd`; refuses `root` and system accounts with UID < 1000) |
| `/api/password` | POST | Change the signed-in user's password (body: `{old, new}`; verifies `old` via PAM, then `lumina-pkg user-passwd`) |

## Store and updates

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/store` | GET | Store catalog (apps, categories, install status) |
| `/api/store/owner` | GET | Package/desktop-file ownership info (`?desktop=...`) |
| `/api/store/jobs` | GET | Store/update jobs (without log lines) |
| `/api/store/history` | GET | Store history (last 50 items) |
| `/api/store/install` | POST | Install/remove packages or flatpaks (body: `{ids, remove?, file?, pkgs?}`) |
| `/api/update/history` | GET | Update history (last 30), journal and `recoveryNeeded` |
| `/api/updates/check` | GET | Check for updates (`?refresh=1` forces refresh) |
| `/api/updates/info` | GET | Update channel information |
| `/api/update/check` | POST | Start an update check job (returns a job dict; progress via SSE `job`) |
| `/api/update/install` | POST | Start an update install job (returns a job dict; progress via SSE `job`) |
| `/api/update/recover` | POST | Repair an interrupted update (`lumina-pkg recover`) |
| `/api/update/auto/get` | GET | Automatic-update timer state |
| `/api/update/auto` | POST | Enable/disable the automatic-update timer (body: `{enable}`) |

Jobs are tracked under `STORE_JOBS` and announced via the SSE hub as `job` events. Progress is emitted as percentages.

## Backup and snapshots

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/backup/list` | GET | List personal backups |
| `/api/backup/create` | POST | Start a backup operation (body: `{scopes?, dest?}`; returns `202` with `opId`) |
| `/api/backup/restore` | POST | Start a restore operation (body: `{src}`; returns `202` with `opId`) |
| `/api/backup/verify` | POST | Verify a backup file (body: `{src}`) |
| `/api/snapshots` | GET | Snapshot readiness (`supported`, `filesystem`, `rootSubvolume`) and read-only snapshots in `/.snapshots` |
| `/api/snapshots` | POST | Body `{action: "create", name?}` or `{action: "delete", name}`; runs through `lumina-pkg` and returns `{ok, msg, snapshots}` |

Snapshot names must match `[A-Za-z0-9._-]{1,64}` and cannot start with a dot. `supported` is true only when `/` is a btrfs subvolume and `btrfs-progs` is installed.

## Compatibility and hardware

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/compat` | GET | Wine/Waydroid/flatpak/snap/AppImage availability, session type and Wayland state |
| `/api/compat/centre` | GET | Compatibility Centre overview |
| `/api/compat/report` | GET | Compatibility report |
| `/api/compat/setup` | POST | Setup Wine / Android / printers / Bluetooth / Flatpak / AppImage / Snap / Kali (body: `{what: "wine\|winecfg\|winetricks\|wine-install\|android\|printer-setup\|bt-setup\|flatpak-setup\|appimage-setup\|snap-setup\|kali-setup\|kali-top10\|terminal-fix\|darling"}`; `darling` reports not bundled) |
| `/api/compat/profiles` | POST | Add a compatibility profile |
| `/api/hardware/certification` | GET | Hardware certification database |
| `/api/hardware/certification` | POST | Add a hardware certification record |

## Privacy, security, accessibility, i18n, Spaces, Lens, Data Saver

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/privacy/report` | GET | Privacy Centre report (stored traces and enforceable controls) |
| `/api/privacy/clear` | POST | Clear one privacy trace (body: `{key}`; whitelisted keys only) |
| `/api/security/status` | GET | Security Centre checks with status, meaning, why, how, action and admin fields |
| `/api/accessibility/status` | GET | Accessibility backends and current state |
| `/api/accessibility/keyboard` | POST | Set keyboard layout (body: `{layout: "us\|us,pk\|pk\|us,ur\|ur"}`; Alt+Shift toggle; `ur`/`us,ur` fall back to `pk`/`us,pk` when the `ur` xkb symbols wrapper is not installed) |
| `/api/accessibility/onboard` | POST | Start/stop the on-screen keyboard (body: `{enable}`) |
| `/api/accessibility/sticky` | POST | Enable/disable sticky keys (body: `{enable}`; `xkbset`) |
| `/api/accessibility/keys` | POST | Enable/disable an AccessX feature via `xkbset` (body: `{feature: "sticky\|slow\|mouse\|bounce", enable?, delay?}`; `delay` 50–2000 ms for slow/bounce, default 300) |
| `/api/accessibility/magnifier` | POST | Start/stop the `xmag` magnifier window (body: `{enable}`) |
| `/api/accessibility/cursor-size` | POST | Set cursor size (body: `{size}` from 16 to 96; `gsettings`) |
| `/api/i18n` | GET | All translation bundles (`ok`, `rtl: ["ur"]`, `languages`) |
| `/api/i18n/<lang>` | GET | One language bundle (`ok`, `language`, `rtl`, `translations`; unsupported languages return the English catalogue) |
| `/api/spaces` | GET | Spaces state |
| `/api/spaces/activate` | POST | Activate a space (body: `{id}`) |
| `/api/spaces/save` | POST | Save a space profile (body: `{id, profile}`) |
| `/api/spaces/create` | POST | Create a space (body: `{name}`) |
| `/api/spaces/delete` | POST | Delete a space (body: `{id}`) |
| `/api/lens/status` | GET | Lens status (`searchHistory`, `contentIndexing`, `excludedDirs`, `historyCount`) |
| `/api/lens/search` | GET | Lens search (`?q=...`; saves the query when `lensHistory` is on, searches file contents when `lensContentIndexing` is on) |
| `/api/lens/clear-history` | POST | Clear Lens search history (`removed` reports whether a history file existed) |
| `/api/data-saver` | GET | Data Saver report |
| `/api/data-saver` | POST | Update Data Saver controls (boolean keys from the control list plus `dataSaver`) |
| `/api/data-saver/traffic` | GET | Traffic counters |

## AI Assistant

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/ai/status` | GET | Key configured, connectivity state, storage type (`?probe=1` probes the provider) |
| `/api/ai/models` | GET | Provider model list (`?refresh=1`; without a key returns unverified candidate models with `requires_api_key: true` and setup guidance; provider HTTP errors return `502` with `ok: false`) |
| `/api/ai/config` | GET | Has key, hint, storage label, privacy notice |
| `/api/ai/config` | POST | Save/verify the API key (`{api_key}`) or remove it (`{clear: true}`) |
| `/api/ai/chat` | POST | Chat completion (returns `ok: false` with a plain error on failure) |
| `/api/ai/execute` | POST | Run one allowlisted local diagnostic action |

AI runs in-process under the session token; the key is stored in the keyring or a `0600` file and is never returned by the API.

## Operations (Activity Centre)

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/ops` | GET | List operations (`?limit=100&all=1`; `all=0` returns only active operations) or read one (`?id=...`) |
| `/api/ops/summary` | GET | Operation summary |
| `/api/ops/cancel` | POST | Cancel an operation (body: `{id}`) |
| `/api/ops/retry` | POST | Retry an operation (body: `{id, params?}`) |

## Rescue

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/rescue/overview` | GET | Rescue overview (backups, drafts, privacy, snapshots, recovery state) |
| `/api/rescue/interface` | POST | Reset interface settings to safe defaults |
| `/api/rescue/session` | POST | Session recovery (moves autostart entries, repairs settings); body `{action: "clear"}` leaves the minimal session instead (restores autostart and compositing) |
| `/api/rescue/os` | POST | OS recovery action (body: `{action: "repair-packages\|kernels\|snapshot-info"}`) |
| `/api/rescue/reinstall` | POST | Launch the installer after an exact confirmation phrase (body: `{confirm}`) |

## Notifications, clipboard, misc

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/notifications` | GET | List current notifications |
| `/api/notify` | POST | Show a notification (body: `{title, body, icon, app}`) |
| `/api/notifications/action` | POST | Handle a notification action (body: `{cmd, ...}`) |
| `/api/notifications/snooze` | POST | Snooze notifications (body: `{minutes}`) |
| `/api/notifications/clear` | POST | Clear notifications (body: `{id?}`) |
| `/api/clipboard/history` | GET | Clipboard history (`items`) |
| `/api/clipboard/image` | POST | Copy an image file to the clipboard (body: `{path}`) |
| `/api/clipboard/copy` | POST | Copy a history item to the clipboard (body: `{index}`) |
| `/api/clipboard/clear` | POST | Clear clipboard history (body: `{index?, all?}`) |
| `/api/launch` | POST | Launch a Lumina app (body: `{id, args?}`) |
| `/api/app/open` | POST | Open a built-in app (body: `{id, args?}`; id validated, launched as `lumina-app <id> [args...]` with an argv list, no shell) |
| `/api/open-url` | POST | Open an `http`/`https` URL (body: `{url}`) |
| `/api/ui` | POST | Send a UI command to the shell (body: `{cmd, arg?}`) |
| `/api/snip` | POST | Start a screenshot (body: `{mode: "full\|region\|window", delay?}`; returns `{ok, path}` immediately and emits the result as an SSE `snip` event; `503` when the shell is not running) |

## Removed endpoints

`/api/auth` and `/api/run` are no longer routed and return `404 unknown endpoint`. Password changes use `POST /api/password`; app launching uses `POST /api/app/open` or `POST /api/launch`.
