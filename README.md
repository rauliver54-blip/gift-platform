# Gift Platform

A Telegram gift-management service backend.

## Current scope

- FastAPI backend, health endpoint, and responsive Security Research dashboard
- Admin-protected QR authorization flow for a Telegram test account
- Fernet-encrypted Telegram sessions stored in PostgreSQL
- Read-only inventory of gifts owned by the connected account
- Paginated gift listing, including collectible and standard gift types
- Local passive URL analysis and read-only session inventory\n- No gift transfer, sale, conversion, credential collection, or session interception

## Database-backed session storage

Set `DATABASE_URL` to a PostgreSQL connection string. On startup, the API creates the `telegram_sessions` table if it does not exist. Telegram session strings are encrypted with Fernet before being stored as PostgreSQL BYTEA data. The Render filesystem is not used for session persistence.

For Supabase, use the connection string shown in Project Settings → Database. Keep the password private and store the complete connection string only in the hosting provider's secret environment settings.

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

The response distinguishes `collectible` and `standard` gifts and returns a `next_offset` when another page is available. The request always uses Telegram's `payments.getSavedStarGifts` against `InputPeerSelf`; hosted gifts are excluded. The endpoint only reads data and does not change gifts.

These endpoints are still administrator-protected for the development phase. They are not a public multi-user onboarding system. Do not expose them to end users until per-user authorization, rate limiting, audit logging, and account ownership controls are implemented.

## Security model

- Never commit API credentials, database URLs, bot tokens, login codes, 2FA passwords, QR tokens, or Telegram session files.
- Keep deployment secrets in the hosting provider's secret/environment settings.
- Session strings are encrypted using Fernet before being stored in PostgreSQL. Protect the encryption key and database credentials.
- Anyone who obtains an unencrypted Telegram session can access that Telegram account. Protect the encryption key as carefully as the session itself.
- Do not request Telegram login codes or passwords in bot messages.
- Any future transfer must be tied to a specific gift, a specific recipient, and a fresh explicit confirmation by the account owner.
- Do not implement background or unattended transfers.


## Security research (read-only)

The admin-protected security research endpoints inspect the connected account without changing it:

- `GET /api/security/sessions/{session_id}/authorizations` — lists active Telegram sessions with device, platform, app, last-active time, IP-derived country/region, and unconfirmed status. Session hashes and revocation actions are intentionally not exposed.
- `GET /api/security/sessions/{session_id}/business-bots` — lists connected Business Bots and their granted rights, including `view_gifts`, `sell_gifts`, `change_gift_settings`, `transfer_and_upgrade_gifts`, and `transfer_stars`.

Both endpoints require the same admin Bearer token as the other API endpoints. They are read-only: they do not create sessions, connect bots, change permissions, revoke devices, or perform gift operations.

Telegram Login/OIDC is a separate web identity flow and does not return a reusable MTProto session. This project does not implement a phishing page, credential collection, session interception, or deceptive QR flow. Use only a test account you control and approve QR authorization only in the official Telegram app.

Telegram API references:
- https://core.telegram.org/method/account.getAuthorizations
- https://core.telegram.org/method/account.getConnectedBots
- https://core.telegram.org/constructor/authorization
- https://core.telegram.org/constructor/connectedBot
- https://core.telegram.org/constructor/businessBotRights
- https://core.telegram.org/bots/telegram-login

## Local development

1. Copy `.env.example` to `.env`.
2. Set `DATABASE_URL` to a PostgreSQL connection string.
3. Generate `SESSION_ENCRYPTION_KEY` and `ADMIN_API_TOKEN` using the commands in `.env.example`.
4. Set `TELEGRAM_API_ID` and `TELEGRAM_API_HASH` from your Telegram application settings.
5. Install dependencies: `pip install -r requirements.txt`.
6. Start the API: `uvicorn app.main:app --reload`.
7. Open `/docs` for API documentation and `/health` for the health check.

No gift transfer method is included in this version.
