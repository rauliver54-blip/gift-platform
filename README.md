# Gift Platform

A Telegram gift-management research service with a responsive Security Research dashboard.

## Current scope

- FastAPI backend, health endpoint, and web dashboard at `/`
- Admin-protected QR authorization for a Telegram account controlled by the tester
- Fernet-encrypted Telegram sessions stored in PostgreSQL
- Read-only inventory of gifts owned by the connected account
- Read-only inventory of active Telegram authorizations
- Passive browser-local URL structure analysis
- No credential collection, phishing pages, session interception, gift transfer, sale, or conversion

## Dashboard

Open `/` after deployment. The dashboard contains:

- **C — Phishing Analysis:** local URL parsing and heuristic indicators. Submitted URLs are not opened, fetched, or sent to a third party. This is not a verdict that a URL is safe.
- **D — Session Security:** reads active authorizations through Telegram's `account.getAuthorizations` method. It displays device, platform, app, activity dates, IP, country/region, and unconfirmed status. It does not expose session hashes or revoke devices.
- **Gift Monitoring:** reads the connected account's own gift inventory. Basic snapshot comparison is held in the current page session.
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

Never commit API credentials, database URLs, bot tokens, login codes, 2FA passwords, QR tokens, or Telegram session files.

## API endpoints

- `GET /health` — health check.
- `POST /api/telegram/qr` — start an owner-approved QR authorization request.
- `GET /api/telegram/qr/{request_id}` — inspect QR authorization status.
- `DELETE /api/telegram/qr/{request_id}` — cancel a pending QR request.
- `GET /api/telegram/sessions/{session_id}/gifts` — read the connected account's own gifts.
- `GET /api/security/sessions/{session_id}/authorizations` — read active Telegram authorizations.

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

This project is a defensive, read-only research dashboard. It does not create deceptive login pages, collect credentials, intercept QR authorization, extract session files from devices, or transfer gifts. Any future gift-changing feature would require a specific gift, a specific recipient, and a fresh explicit confirmation by the account owner.
