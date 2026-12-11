# Gift Platform

A Telegram gift-management service backend.

## Current scope

- FastAPI backend and health endpoint
- Admin-protected QR authorization flow for a Telegram user account
- Encrypted-at-rest Telethon session storage
- Read-only inventory of gifts owned by the connected account
- Paginated gift listing, including collectible and standard gift types
- No gift transfer, sale, conversion, or other gift-changing operation

## Telegram QR authorization

The initial QR endpoints are intended for controlled development/admin use and require an `Authorization: Bearer <ADMIN_API_TOKEN>` header.

1. Configure the environment variables listed in `.env.example`.
2. Start the API: `uvicorn app.main:app --reload`.
3. Create a QR login: `POST /api/telegram/qr`.
4. Display the returned QR image only to the account owner.
5. The account owner scans and approves it using their already logged-in official Telegram app.
6. Poll `GET /api/telegram/qr/{request_id}` for the result.

The QR token expires quickly. If Telegram requires a 2FA password to complete this QR login, this implementation stops the flow; it does not collect or store that password.

**Authorization is a sensitive action.** The QR scan adds a new Telegram session to the account. The owner must verify the login prompt and the resulting session in Telegram Settings → Devices. Never scan a QR code supplied by an untrusted party.

## Read-only gift inventory

After successful authorization, the status response contains a `session_id`. Use it to request the account's own gifts:

- `GET /api/telegram/sessions/{session_id}/gifts`
- Optional pagination: `?limit=50&offset=<next_offset>`
- The response distinguishes `collectible` and `standard` gifts and returns a `next_offset` when another page is available.

The request always uses Telegram's `payments.getSavedStarGifts` against `InputPeerSelf`; it cannot select another peer. Hosted gifts are excluded so the list represents gifts owned/received by the connected account. The endpoint only reads data and does not change gifts.

These endpoints are still administrator-protected for the development phase. They are not a public multi-user onboarding system. Do not expose them to end users until per-user authorization, rate limiting, audit logging, and account ownership controls are implemented.

## Security model

- Never commit API credentials, bot tokens, login codes, 2FA passwords, QR tokens, or Telegram session files.
- Keep deployment secrets in the hosting provider's secret/environment settings.
- Session strings are encrypted using Fernet before being written to `data/sessions/`.
- Anyone who obtains an unencrypted Telegram session can access that Telegram account. Protect the encryption key as carefully as the session itself.
- Do not request Telegram login codes or passwords in bot messages.
- Any future transfer must be tied to a specific gift, a specific recipient, and a fresh explicit confirmation by the account owner.
- Do not implement background or unattended transfers.

## Local development

1. Copy `.env.example` to `.env`.
2. Generate `SESSION_ENCRYPTION_KEY` and `ADMIN_API_TOKEN` using the commands in `.env.example`.
3. Set `TELEGRAM_API_ID` and `TELEGRAM_API_HASH` from your Telegram application settings.
4. Install dependencies: `pip install -r requirements.txt`.
5. Start the API: `uvicorn app.main:app --reload`.
6. Open `/docs` for API documentation and `/health` for the health check.

No gift transfer method is included in this version.
