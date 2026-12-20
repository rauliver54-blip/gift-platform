# GiftFlow

GiftFlow is a focused Telegram Gifts panel for an account controlled by the user.

## Panel scope

The panel contains only:

- Telegram QR authorization initiated by the account owner.
- Encrypted storage of the authorized Telegram session.
- **Мои подарки** — read the connected account's collectible gifts.
- Gift selection and a detail view with the gift title, collectible number, slug, received date, transfer cost (when Telegram provides it), and transfer-availability time (when provided).

The panel does not contain security research, URL analysis, active-session monitoring, bot-user management, request-link management, inventory analytics, scan history, or event journals.

## Run

Configure the environment variables listed in `.env.example`:

- `DATABASE_URL`
- `TELEGRAM_API_ID`
- `TELEGRAM_API_HASH`
- `SESSION_ENCRYPTION_KEY`
- `ADMIN_API_TOKEN`

Install dependencies and run:

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/`.

## Telegram authorization

1. Enter the API base URL and admin token in the panel.
2. Start a QR request.
3. Scan and approve it in the official Telegram app on the account you own.
4. Check the QR status in the panel.
5. Load your collectible gifts.

The admin token is held in page memory only. Telegram session data is encrypted before it is stored. Never share QR codes, login codes, 2FA passwords, API credentials, or session data.

## API

- `POST /api/telegram/qr` — start owner-approved QR authorization.
- `GET /api/telegram/qr/{request_id}` — check QR authorization status.
- `DELETE /api/telegram/qr/{request_id}` — cancel a pending QR request.
- `GET /api/telegram/sessions/{session_id}/gifts` — read a page of gifts from the connected account.
- `GET /health` — health check.

Only the QR authorization and gift-inventory routers are mounted by the application. Legacy modules and database records for removed features are not part of the panel or active API.
