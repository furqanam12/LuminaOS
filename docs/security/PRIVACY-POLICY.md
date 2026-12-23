# Privacy Policy (Technical)

**Owner:** Security / privacy subsystem owner
**Review trigger:** any new feature that stores history, uploads data, or adds telemetry.
**Compliance tests:** `tools/test-security-policy.py` (PrivacyCentreTests)

## Principles

1. **No mandatory cloud account.** Core OS features work offline with no account.
2. **No telemetry, no analytics, no background uploads.** LuminaOS does not send usage data.
3. **Local-first.** History and caches stay on the device and are listed in the Privacy Centre.
4. **Only enforceable controls are shown as switches.** Unenforceable controls (for example
   per-app camera/mic permission for native X11 apps) are listed with an explanation, never
   faked.
5. **Private information excluded from routine diagnostics by default.** Diagnostics exports
   omit audit and shell logs unless the user enables "Include logs in diagnostics exports".

## What is stored and how to clear it

The Privacy Centre (`Settings → Privacy` or `GET /api/privacy/report`) lists every trace:

| Trace | Location | Clearable |
|---|---|---|
| Recent documents | `~/.local/share/recently-used.xbel` | Yes |
| Clipboard history | `~/.cache/lumina/clipboard/history` (0600) | Yes; recording can be disabled |
| Notification history | `~/.config/lumina/notifications.json` | Yes |
| Recovery drafts | `~/.config/lumina/drafts.json` | Yes (save documents first) |
| Thumbnail/preview cache | `~/.cache/lumina/thumbs`, `wallpreviews` | Yes; generation can be disabled |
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

- Completely optional; no background microphone, screen recording or file upload.
- Cloud chat sends only messages the user submits over HTTPS to the configured provider.
- API keys are stored in the system keyring (Secret Service) when available, otherwise in a
  `0600` file readable only by the user. Keys are never returned by the API and are excluded
  from backups.
- Remove the key at any time in the app.

## Backups

- Personal backups include only the folders the user selects.
- API keys, session tokens, caches and Trash are excluded from backups.
- Backups are private `0600` files owned by the user.
