# Gift Platform

Gift Platform is a Telegram Gifts monitoring and voluntary gift-request service. It combines a responsive security dashboard, owner-approved Telegram account connection, read-only gift inventory, and transparent shareable request links.

## Current features

- FastAPI backend and responsive web dashboard at `/`
- Gift request-link dashboard at `/links`
- Admin-protected Telegram QR authorization for an account controlled by the tester
- Fernet-encrypted Telegram sessions stored in PostgreSQL
- Read-only inventory of gifts owned by the connected account, with search, type filters, and pagination
- Owner-triggered complete inventory scans with persistent first-observed / last-observed history
- Read-only inventory of active Telegram authorizations
- Passive browser-local URL structure analysis
- Public gift-request pages that identify the recipient and open their Telegram profile
- Persistent request-link records and aggregate visit counts

## Gift request links

Open `/links` after deployment. Enter the admin API token, the intended recipient's Telegram username, a title, and a short description. The service creates an unguessable URL and stores it in PostgreSQL.

The public page at `/gift/{token}` clearly identifies the recipient and explains that the visitor must complete any gift transfer themselves in the official Telegram app. The page does not connect to the visitor's Telegram account, request authorization, collect credentials, or transfer a gift. Visit analytics store only an aggregate counter; IP addresses and device fingerprints are not persisted.

Admin API:
- `POST /api/gift-links` — create a request link.
- `GET /api/gift-links` — list links and visit counts.
- `POST /api/gift-links/{token}/deactivate` — disable a link while retaining its audit record.

Public API:
- `GET /api/public/gift-links/{token}` — read public link details.
- `POST /api/public/gift-links/{token}/visit` — increment the aggregate visit counter.

## Security dashboard

Open `/` after deployment. The dashboard contains:

- **C — Phishing Analysis:** local URL parsing and heuristic indicators. Submitted URLs are not opened, fetched, or sent to a third party. This is not a verdict that a URL is safe.
- **D — Session Security:** reads active authorizations through Telegram's `account.getAuthorizations` method. It displays device, platform, app, activity dates, IP, country/region, and unconfirmed status. It does not expose session hashes or revoke devices.
- **Gift Monitoring:** reads the connected account's own gift inventory with search, type filters, and pagination. The owner can explicitly run a full scan to save first-observed / last-observed history. These timestamps describe when GiftFlow saw a gift, not when it was received or transferred; the service does not infer removals or claim transfer events.
- **Security Journal:** records checks and detected snapshot differences in the current browser session.
- **Connection:** accepts the API base URL and admin token, then starts an owner-approved QR login.

The admin token is held in page memory only and is not written to browser localStorage. Use only an account you control. Scan and approve a QR code only in the official Telegram app when you initiated the request. To review or terminate an unfamiliar session, use Telegram Settings → Devices.

## Environment variables

Configure the variables listed in `.env.example`:

- `DATABASE_URL`
- `TELEGRAM_API_ID`
- `TELEGRAM_API_HASH`
- `SESSION_ENCRYPTION_KEY`
- `ADMIN_API_TOKEN`
- `BOT_TOKEN`
- `BOT_WEBHOOK_SECRET`
- `PUBLIC_BASE_URL`

Never commit API credentials, database URLs, bot tokens, login codes, 2FA passwords, QR tokens, or Telegram session files.

## API endpoints

- `GET /health` — health check.
- `POST /api/telegram/qr` — start an owner-approved QR authorization request.
- `GET /api/telegram/qr/{request_id}` — inspect QR authorization status.
- `DELETE /api/telegram/qr/{request_id}` — cancel a pending QR request.
- `GET /api/telegram/sessions/{session_id}/gifts` — read a page of the connected account's own gifts.
- `POST /api/telegram/sessions/{session_id}/gifts/snapshot` — scan the complete inventory and record gifts observed on the connected account.
- `GET /api/telegram/accounts/{account_id}/gift-history` — list stored first-observed and last-observed dates.
- `GET /api/security/sessions/{session_id}/authorizations` — read active Telegram authorizations.
- `POST /api/gift-links` — create a transparent gift request link (admin).
- `GET /api/gift-links` — list gift request links (admin).
- `POST /api/gift-links/{token}/deactivate` — disable a gift request link (admin).
- `GET /api/public/gift-links/{token}` — public link details.
- `POST /api/public/gift-links/{token}/visit` — aggregate visit count.

Admin endpoints require the admin Bearer token. The QR flow does not collect 2FA passwords or login codes. If Telegram requires an additional 2FA step, the flow stops.

## Local development

1. Copy `.env.example` to `.env`.
2. Set `DATABASE_URL` to a PostgreSQL connection string.
3. Generate `SESSION_ENCRYPTION_KEY` and `ADMIN_API_TOKEN` using the commands in `.env.example`.
4. Set `TELEGRAM_API_ID` and `TELEGRAM_API_HASH` from Telegram application settings.
5. Install dependencies: `pip install -r requirements.txt`.
6. Start the API: `uvicorn app.main:app --reload`.
7. Open `http://127.0.0.1:8000/`, `/links`, `/docs`, or `/health`.

## Security boundaries

The service supports transparent gift requests and read-only monitoring. It does not create deceptive Telegram pages, collect credentials, intercept QR authorization, extract session files from devices, or move gifts from another person's account. The recipient is shown before the visitor leaves the page; any gift transfer is performed voluntarily by the account owner in Telegram.
