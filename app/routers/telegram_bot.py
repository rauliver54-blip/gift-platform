from __future__ import annotations

import json
import logging
import secrets
import urllib.error
import urllib.request
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Request, status

from app.config import settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/telegram/bot", tags=["telegram-bot"])
WEBHOOK_PATH = "/api/telegram/bot/webhook"


def _telegram_request(method: str, payload: dict[str, Any]) -> dict[str, Any]:
    if not settings.bot_token:
        raise RuntimeError("BOT_TOKEN is not configured")
    url = f"https://api.telegram.org/bot{settings.bot_token}/{method}"
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        result = json.loads(response.read().decode("utf-8"))
    if not result.get("ok"):
        raise RuntimeError(f"Telegram API rejected {method}")
    return result


def register_webhook() -> None:
    if not (settings.bot_token and settings.bot_webhook_secret and settings.public_base_url):
        return
    _telegram_request(
        "setWebhook",
        {
            "url": settings.public_base_url.rstrip("/") + WEBHOOK_PATH,
            "secret_token": settings.bot_webhook_secret,
            "allowed_updates": ["message"],
            "drop_pending_updates": False,
        },
    )
    logger.info("Telegram bot webhook registered")


def _reply(chat_id: int, text: str) -> None:
    _telegram_request("sendMessage", {"chat_id": chat_id, "text": text})


@router.post("/webhook", status_code=status.HTTP_200_OK)
async def telegram_webhook(
    request: Request,
    secret_header: str | None = Header(default=None, alias="X-Telegram-Bot-Api-Secret-Token"),
) -> dict[str, bool]:
    expected = settings.bot_webhook_secret
    if not expected or not secret_header or not secrets.compare_digest(secret_header, expected):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")

    update = await request.json()
    message = update.get("message") if isinstance(update, dict) else None
    if not isinstance(message, dict):
        return {"ok": True}

    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    text = message.get("text", "")
    if not isinstance(chat_id, int) or not isinstance(text, str):
        return {"ok": True}

    if text.split(maxsplit=1)[0].split("@", 1)[0] == "/start":
        reply = (
            "Gift Platform подключён. Здесь будут отображаться запросы на "
            "конкретные действия с подарками. Каждая операция потребует "
            "отдельного подтверждения владельца аккаунта.\n\n"
            "Никогда не отправляйте сюда коды входа, пароли или QR-коды."
        )
    elif text.split(maxsplit=1)[0].split("@", 1)[0] == "/help":
        reply = (
            "Бот используется для подтверждения отдельных операций Gift Platform. "
            "Он не запрашивает коды входа, пароль или данные 2FA."
        )
    else:
        reply = "Используйте /start. Не отправляйте коды входа и пароли."

    try:
        import asyncio
        await asyncio.to_thread(_reply, chat_id, reply)
    except Exception:
        logger.exception("Could not send Telegram bot reply")
        raise HTTPException(status_code=502, detail="Telegram reply failed") from None
    return {"ok": True}
