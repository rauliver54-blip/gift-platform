# Gift Platform

A Telegram gift-management service scaffold.

## Current scope

This repository currently contains the backend foundation only:
- FastAPI application and health endpoint
- Environment-based configuration
- A safe placeholder for future Telegram integration
- No Telegram credentials, user sessions, or transfer automation

## Security model

- Never commit API credentials, bot tokens, login codes, 2FA passwords, or Telegram session files.
- Keep deployment secrets in the hosting provider's secret/environment settings.
- Do not request Telegram login codes or passwords in bot messages.
- A gift transfer must always be tied to a specific gift, a specific recipient, and a fresh explicit confirmation by the account owner.
- Do not implement background or unattended transfers.

## Local development

1. Copy `.env.example` to `.env`.
2. Install dependencies: `pip install -r requirements.txt`.
3. Start the API: `uvicorn app.main:app --reload`.
4. Open `/docs` for the development API documentation and `/health` for the health check.

The Telegram authentication and gift operations are intentionally not implemented in this scaffold. They require a separately reviewed, user-controlled authorization flow before any account access is added.
