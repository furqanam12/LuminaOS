# Privacy Policy (Technical)

**Owner:** Security / privacy subsystem owner
**Review trigger:** any new feature that stores history, uploads data, or adds telemetry.
**Compliance tests:** `tools/test-security-policy.py` (PrivacyCentreTests), `tools/test-security.py` (backup scope)
**Status labels:** see `SECURITY.md` (enforced / partially enforced / policy only).

## Principles

1. **No mandatory cloud account.** Core OS features work offline with no
   account. — **enforced** (no account/sign-in code; AI is optional).
2. **No telemetry, no analytics, no background uploads.** LuminaOS does not
   send usage data. The only outbound HTTPS calls in `src/` are the optional,
   user-initiated AI Assistant calls (key check, model list, chat) to the
   configured provider; updates use APT.
   — **partially enforced** (true in the current code; no automated check
   prevents a future telemetry call).
3. **Local-first.** History and caches stay on the device and are listed in the
   Privacy Centre. — **enforced**.
4. **Only enforceable controls are shown as switches.** What cannot be enforced
   (for example per-app camera/mic permission for native X11 apps) is stated in
   one short sentence, never faked. — **enforced** (`privacy.py`
   `NOT_AVAILABLE`; PrivacyCentreTests).
5. **Private information excluded from routine diagnostics by default.**
   Diagnostics exports omit audit and shell logs unless the user enables
   "Include logs in diagnostics exports" (`privacyDiagnostics`, default false).
   — **enforced** (test-security-policy).

## What is stored and how to clear it

The Privacy Centre (`Settings → Privacy` or `GET /api/privacy/report`) lists
every trace. Report and clear behaviour is covered by PrivacyCentreTests.
— **enforced**.

| Trace | Location | Clearable |
|---|---|---|
| Recent documents | `~/.local/share/recently-used.xbel` | Yes |
| Clipboard history | `~/.cache/lumina/clipboard/history` (0600) | Yes; recording can be disabled |
| Notification history | `~/.config/lumina/notifications.json` | Yes |
| Recovery drafts | `~/.config/lumina/drafts.json` | Yes (save documents first) |
| Thumbnail/preview cache | `~/.cache/lumina/thumbs`, `wallpreviews` | Yes; generation can be disabled (both caches) |
| Store history | `~/.cache/lumina/store-history.json` | Yes |
| Update history | `~/.cache/lumina/update-history.json` | Yes (recovery journal kept) |
| Diagnostics exports | `~/lumina-diagnostics-*.json` | Yes |
| Audit log | `~/.cache/lumina/audit.log` (0600) | Yes |
| Shell logs / crash reports | `~/.cache/lumina-shell*.log` | Yes |
| Screenshots | `~/Pictures/Screenshots` | No — personal files; delete in Files/Photos |
| Search history | not stored | — |
| Wallpaper history | not stored | — |
| App usage history | not stored | — |

## AI Assistant privacy

- Completely optional; no background microphone, screen recording or file
  upload. — **enforced** (no such code in `ai_service.py`).
- Cloud chat sends only the messages the user submits over HTTPS to the
  configured provider (`https://inference-api.nousresearch.com/v1`).
  — **enforced**.
- API keys are stored in the system keyring (Secret Service via `secret-tool`)
  when available, otherwise in a `0600` file readable only by the user. The
  full key is never returned by the API (only a `…last4` hint and the storage
  type) and keys are excluded from backups. — **enforced**.
- Remove the key at any time in the app. — **enforced**.

## Backups

- Personal backups include only the folders the user selects (`settings`,
  `documents`, `pictures`, `desktop`; default `settings`). — **enforced**.
- API keys, session tokens, caches, Trash and browser profiles are excluded
  from backups. — **enforced** (`backup.py`; `test_backup_private_and_narrow_scope`).
- Backups are private `0600` files owned by the user. — **enforced**.
