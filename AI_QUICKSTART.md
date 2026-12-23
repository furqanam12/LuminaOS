# AI Assistant — Quick Start

The AI Assistant is optional. You do **not** need an API key or internet access
for any LuminaOS feature, and the built-in **Local diagnostics** buttons in the
app work offline.

## 1. Open the app

Start → **AI Assistant** (or run `lumina-app ai-assistant`).

## 2. Try local diagnostics (no key needed)

Click any button under **Local diagnostics** — System summary, Memory usage,
Disk space, Top processes, Pending updates, Security checks. Each asks for
confirmation and runs a fixed read-only check. Nothing on your system is
changed.

## 3. Optional: enable cloud chat

1. Create an API key at `https://portal.nousresearch.com/api-keys`.
2. In the AI Assistant, click **Set up key** and paste the key.
3. The key is stored in your system keyring when available, otherwise in a
   private `0600` file (`~/.config/lumina/nous.key`) readable only by your
   account. It is never displayed again and never returned by the API.
4. Pick a model from the list loaded from your account.

## 4. Suggested actions

When the model suggests a read-only diagnostic command, the app shows the exact
command and asks you to click **Execute** or **Skip**. Only commands from the
fixed allowlist can run; anything else is rejected.

## 5. Remove the key

Click **Remove key** in the app header at any time. Cloud chat stops working;
local diagnostics continue to work.

## Security notes

- No root daemon: `/api/ai/*` is served in-process by the main LuminaOS API as
  your desktop user, protected by the session token.
- The standalone `lumina-ai-service` wrapper refuses to run as root, requires
  `X-Lumina-Token`, and never sends CORS headers.
- Only the chat messages you send leave your computer, over HTTPS, to the
  provider you configured. Nothing is uploaded automatically.

Plan limits and pricing are set by Nous Research — check the portal for current
terms.
