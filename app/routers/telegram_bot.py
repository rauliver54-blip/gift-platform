from __future__ import annotations

import asyncio
import json
import logging
import secrets
import urllib.request
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status

from app.config import settings
from app.database import list_bot_users, register_bot_user
from app.security import require_admin

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/telegram/bot", tags=["telegram-bot"])
WEBHOOK_PATH = "/api/telegram/bot/webhook"


def _telegram_request(method: str, payload: dict[str, Any]) -> dict[str, Any]:
    if not settings.bot_token:
        raise RuntimeError("BOT_TOKEN is not configured")
    url = f"https://api.telegram.org/bot{settings.bot_token}/{method}"
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(request, timeout=15) as response:
        result = json.loads(response.read().decode("utf-8"))
    if not result.get("ok"):
        raise RuntimeError(f"Telegram API rejected {method}")
    return result


def register_webhook() -> None:
    if not (settings.bot_token and settings.bot_webhook_secret and settings.public_base_url):
        return
    _telegram_request("setWebhook", {
        "url": settings.public_base_url.rstrip("/") + WEBHOOK_PATH,
        "secret_token": settings.bot_webhook_secret,
        "allowed_updates": ["message"],
        "drop_pending_updates": False,
    })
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
    sender = message.get("from") or {}
    chat_id = chat.get("id")
    sender_id = sender.get("id")
    chat_type = chat.get("type")
    message_text = message.get("text", "")
    if not isinstance(chat_id, int) or not isinstance(message_text, str):
        return {"ok": True}

    command = message_text.split(maxsplit=1)[0].split("@", 1)[0] if message_text else ""
    if command == "/start":
        reply = (
            "Gift Platform подключён. Бот может зарегистрировать ваш Telegram ID "
            "для отображения в панели. Любые действия с подарками выполняются "
            "только после отдельного подтверждения владельца.\n\n"
            "Не отправляйте сюда коды входа, пароли или QR-коды."
        )
    elif command == "/help":
        reply = (
            "Команды:\n/start — информация о сервисе\n/help — помощь\n/id — "
            "показать и зарегистрировать ваш Telegram ID.\n\n"
            "Бот не запрашивает коды входа, пароли или данные 2FA."
        )
    elif command == "/id":
        if chat_type != "private" or not isinstance(sender_id, int) or chat_id != sender_id:
            reply = "Для регистрации откройте личный чат с ботом и отправьте /id."
        elif not settings.database_url:
            reply = (
                f"Ваш Telegram ID: {sender_id}\n"
                "База данных пока не подключена. ID показан, но запись в панели не создана."
            )
        else:
            try:
                await asyncio.to_thread(
                    register_bot_user,
                    sender_id,
                    chat_id,
                    sender.get("username"),
                    sender.get("first_name"),
                    sender.get("last_name"),
                )
                reply = (
                    f"Ваш Telegram ID: {sender_id}\n"
                    "Регистрация в Gift Platform выполнена. Запись появится в панели."
                )
            except Exception:
                logger.exception("Could not register Telegram bot user")
                reply = (
                    f"Ваш Telegram ID: {sender_id}\n"
                    "Не удалось сохранить регистрацию. Повторите попытку позже."
                )
    else:
        reply = "Используйте /start, /help или /id. Не отправляйте коды входа и пароли."

    try:
        await asyncio.to_thread(_reply, chat_id, reply)
    except Exception:
        logger.exception("Could not send Telegram bot reply")
        raise HTTPException(status_code=502, detail="Telegram reply failed") from None
    return {"ok": True}


@router.get("/users", dependencies=[Depends(require_admin)])
async def get_registered_bot_users() -> dict[str, Any]:
    if not settings.database_url:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database storage is not configured",
        )
    try:
        users = await asyncio.to_thread(list_bot_users)
    except Exception:
        logger.exception("Could not list Telegram bot users")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="User registry is temporarily unavailable",
        ) from None
    return {"total": len(users), "users": users}
