# LuminaOS AI Assistant (optional)

The AI Assistant is an **optional** feature of LuminaOS. Every core feature —
settings, search, files, installation, recovery and security — works without it,
with no account and no internet connection (Master Plan Principle 07,
Assessment §17).

## How it works

- The main LuminaOS API (`src/lib/lumina/api.py`, running as your desktop user
  inside `lumina-shell`) serves `/api/ai/*` **in-process**. There is no separate
  daemon, no root service and no extra port.
- Requests go through the same session token (`X-Lumina-Token`), Host/Origin
  checks, rate limits and audit log as the rest of the desktop API.
- Cloud chat sends only the messages you submit to the Nous Portal
  OpenAI-compatible API (`https://inference-api.nousresearch.com/v1`) over HTTPS.
  Nothing is uploaded automatically, there is no background microphone or screen
  access, and no cloud account is required to use LuminaOS.
- `src/libexec/lumina-ai-service` is an optional standalone debug wrapper. It
  refuses to run as root, requires `X-Lumina-Token` on every request, sends **no**
  CORS headers, and is installed as a **user** unit that is never enabled.

## API key storage

Keys are stored in your system keyring (Secret Service via `secret-tool`) when
available. If no keyring is available they are stored in
`~/.config/lumina/nous.key` with mode `0600` (readable only by your account).
The key is never returned by any API endpoint; `/api/ai/config` reports only
whether a key exists, its storage type and the last four characters.

Remove the key at any time with **Remove key** in the app or:

```sh
curl -X POST -H "Content-Type: application/json" \
  -H "X-Lumina-Token: $(cat ~/.cache/lumina/api-token)" \
  -d '{"clear": true}' http://127.0.0.1:${LUMINA_PORT:-7700}/api/ai/config
```

## Local diagnostics (work offline, no API key)

These actions are a closed allowlist of fixed, read-only commands executed with
`shell=False` and a sanitized environment. They never run as root and never
modify the system. Each requires explicit confirmation in the UI.

| Action | What it runs |
|--------|--------------|
| `system_info` | Built-in LuminaOS summary (no subprocess) |
| `memory_info` | `free -m` |
| `disk_usage` | `df -h /` |
| `uptime` | `uptime` |
| `os_info` | `hostnamectl` (fallback: `/etc/os-release`) |
| `top_processes` | `ps -eo pid,comm,%cpu,%mem --sort=-%cpu` (first 20 lines) |
| `update_check` | `apt list --upgradable` (read-only listing) |
| `security_scan` | Built-in verified security checks (no subprocess) |

Strings such as `apt update; rm -rf /`, `free; id` or shell chaining are
rejected with HTTP 403. There is no destructive "cleanup" action.

## Cloud chat actions

The model may **suggest** commands inside fenced code blocks. Only lines that
exactly match an allowlisted command are surfaced, and the user must click
**Execute** for each one. The assistant never executes anything by itself.

## Endpoints

| Method | Path | Auth | Purpose |
|--------|------|------|---------|
| GET | `/api/ai/status` | token | Key configured, connectivity state, storage type |
| GET | `/api/ai/models` | token | Live provider model list (empty + guidance without a key) |
| GET | `/api/ai/config` | token | Has key, hint, storage label, privacy notice |
| POST | `/api/ai/config` | token | Save/verify key (`{"api_key": "..."}`) or remove (`{"clear": true}`) |
| POST | `/api/ai/chat` | token | Chat completion; returns `ok: false` with a plain error on failure |
| POST | `/api/ai/execute` | token | Run one allowlisted local diagnostic action |

## Provider limits

Plan limits and pricing are set by Nous Research and can change. Check
`https://portal.nousresearch.com` for current terms; this project does not
hard-code or promise free-tier numbers.

## Privacy checklist

- Completely optional; no mandatory cloud account.
- No automatic upload of personal files.
- No continuous microphone access, no background screen recording.
- Confirmation before any local diagnostic action.
- Key removable at any time; environment-variable keys are read-only and reported.
- Clear separation: local diagnostics (offline, in-process) vs cloud chat (explicit).
