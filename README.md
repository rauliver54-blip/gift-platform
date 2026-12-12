# Gift Platform

A Telegram Business gift-management service with a responsive dashboard.

## Current scope

- FastAPI backend, health endpoint, and web dashboard at `/`
- Admin-protected QR authorization for a Telegram account controlled by the tester
- Fernet-encrypted Telegram sessions stored in PostgreSQL
- Telegram Business connection lifecycle and granted-rights tracking
- Business-account gift inventory through Bot API
- Selected unique-gift transfers after explicit confirmation, with idempotency and an audit log
- Read-only inventory of active Telegram authorizations
- Passive browser-local URL structure analysis
- No credential collection, phishing pages, or session interception

## Telegram Business gifts

Connect `@GiftVerlflcationBot` in Telegram Settings → Telegram Business → Chatbots. Telegram sends `business_connection` updates to the webhook; the service stores the connection ID, user ID, enabled state, and granted rights. The webhook subscribes to both `message` and `business_connection` updates.

The dashboard reads the connected account's gifts with `getBusinessAccountGifts`. Only a specific unique gift reported by Telegram as transferable can be transferred. The dashboard requires a deliberate confirmation for that selected gift. Paid transfers additionally require confirmation of the exact Stars cost and the `can_transfer_stars` right. Each transfer attempt is recorded with a unique `(connection_id, owned_gift_id)` key to prevent duplicate submissions.

The configured recipient defaults to Telegram chat ID `6078476193`; override it with `GIFT_RECIPIENT_CHAT_ID` in the hosting environment if needed. Telegram requires the recipient chat to have been active within the last 24 hours. The recipient must have opened/started a chat with the bot recently; Telegram remains the final authority and may reject the transfer.

## Dashboard

Open `/` after deployment. The dashboard contains:

- **C — Phishing Analysis:** local URL parsing and heuristic indicators. Submitted URLs are not opened, fetched, or sent to a third party. This is not a verdict that a URL is safe.
- **D — Session Security:** reads active authorizations through Telegram's `account.getAuthorizations` method. It displays device, platform, app, activity dates, IP, country/region, and unconfirmed status. It does not expose session hashes or revoke devices.
- **Business Gifts:** lists gifts from connected Business accounts and offers a confirmation step for a selected transferable unique gift.
- **Transfer history:** the API stores transfer attempts and their final status.
- **Security Journal:** records checks and detected snapshot differences in the current browser session.
- **Connection:** accepts the API base URL and admin token, then starts an owner-approved QR login.

The admin token is held in page memory only and is not written to browser localStorage. Use only an account you control. Scan and approve a QR code only in the official Telegram app when you initiated the request. To review or terminate an unfamiliar session, use Telegram Settings → Devices.

## Database-backed session storage

Set `DATABASE_URL` to a PostgreSQL connection string. On startup, the API creates the `telegram_sessions` table if it does not exist. Telegram session strings are encrypted with Fernet before being stored as PostgreSQL BYTEA data. Keep the database URL and encryption key private.

## Environment variables

Configure the variables listed in `.env.example`:

- `DATABASE_URL`
- `TELEGRAM_API_ID`
- `TELEGRAM_API_HASH`
- `SESSION_ENCRYPTION_KEY`
- `ADMIN_API_TOKEN`
- `GIFT_RECIPIENT_CHAT_ID` (optional; defaults to `6078476193`)

Never commit API credentials, database URLs, bot tokens, login codes, 2FA passwords, QR tokens, or Telegram session files.

## API endpoints

- `GET /health` — health check.
- `POST /api/telegram/qr` — start an owner-approved QR authorization request.
- `GET /api/telegram/qr/{request_id}` — inspect QR authorization status.
- `DELETE /api/telegram/qr/{request_id}` — cancel a pending QR request.
- `GET /api/telegram/business/connections` — list Business connections and granted rights.
- `GET /api/telegram/business/connections/{connection_id}/gifts` — list gifts.
- `POST /api/telegram/business/connections/{connection_id}/gifts/{owned_gift_id}/transfer` — transfer one unique gift after explicit confirmation.
- `GET /api/telegram/business/transfers` — audit history.

All Telegram API endpoints require the admin Bearer token. The QR flow does not collect 2FA passwords or login codes. If Telegram requires an additional 2FA step, the flow stops.

## Local development

1. Copy `.env.example` to `.env`.
2. Set `DATABASE_URL` to a PostgreSQL connection string.
3. Generate `SESSION_ENCRYPTION_KEY` and `ADMIN_API_TOKEN` using the commands in `.env.example`.
4. Set `TELEGRAM_API_ID` and `TELEGRAM_API_HASH` from Telegram application settings.
5. Install dependencies: `pip install -r requirements.txt`.
6. Start the API: `uvicorn app.main:app --reload`.
7. Open `http://127.0.0.1:8000/` for the dashboard, `/docs` for API documentation, and `/health` for the health check.

## Security boundaries

The service never asks for Telegram login codes, passwords, QR scans, or session strings. Gift transfers are restricted to a selected unique gift, the configured recipient, the rights Telegram actually granted, and a direct confirmation in the dashboard. Failed/ambiguous transfer attempts are logged and are not automatically retried.
