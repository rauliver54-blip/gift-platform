from __future__ import annotations

import asyncio
import json
import logging
import secrets
import urllib.request
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status

from app.config import settings
from app.database import list_bot_users, register_bot_user, save_business_connection
from app.security import require_admin

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/telegram/bot", tags=["telegram-bot"])
WEBHOOK_PATH = "/api/telegram/bot/webhook"
MAX_WEBHOOK_BODY_BYTES = 1_048_576


def telegram_request(method: str, payload: dict[str, Any]) -> dict[str, Any]:
    if not settings.bot_token:
        raise RuntimeError("BOT_TOKEN is not configured")
    url = f"https://api.telegram.org/bot{settings.bot_token}/{method}"
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=body,
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(request, timeout=20) as response:
        result = json.loads(response.read().decode("utf-8"))
    if not result.get("ok"):
        raise RuntimeError(f"Telegram API rejected {method}")
    return result["result"]


def register_webhook() -> None:
    if not (settings.bot_token and settings.bot_webhook_secret and settings.public_base_url):
        return
    telegram_request("setWebhook", {
        "url": settings.public_base_url.rstrip("/") + WEBHOOK_PATH,
        "secret_token": settings.bot_webhook_secret,
        "allowed_updates": ["message", "business_connection"],
        "drop_pending_updates": False,
    })
    logger.info("Telegram webhook registered for messages and business connections")


def _reply(chat_id: int, text: str) -> None:
    telegram_request("sendMessage", {"chat_id": chat_id, "text": text})


@router.post("/webhook", status_code=status.HTTP_200_OK)
async def telegram_webhook(
    request: Request,
    secret_header: str | None = Header(default=None, alias="X-Telegram-Bot-Api-Secret-Token"),
) -> dict[str, bool]:
    expected = settings.bot_webhook_secret
    if not expected or not secret_header or not secrets.compare_digest(secret_header, expected):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > MAX_WEBHOOK_BODY_BYTES:
                raise HTTPException(status_code=413, detail="Webhook payload too large")
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid Content-Length") from None

    body_buffer = bytearray()
    async for chunk in request.stream():
        body_buffer.extend(chunk)
        if len(body_buffer) > MAX_WEBHOOK_BODY_BYTES:
            raise HTTPException(status_code=413, detail="Webhook payload too large")
    try:
        update = json.loads(bytes(body_buffer))
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(status_code=400, detail="Invalid webhook JSON") from None
    if not isinstance(update, dict):
        raise HTTPException(status_code=400, detail="Webhook payload must be a JSON object")

    business = update.get("business_connection")
    if isinstance(business, dict):
        if not settings.database_url:
            logger.error("Cannot persist Telegram Business connection: database is not configured")
            raise HTTPException(status_code=503, detail="Business connection storage is not configured")
        try:
            await asyncio.to_thread(save_business_connection, business)
        except Exception:
            logger.exception("Could not save Telegram Business connection")
            raise HTTPException(status_code=503, detail="Could not save business connection") from None
        return {"ok": True}

    message = update.get("message")
    if not isinstance(message, dict):
        return {"ok": True}
    chat, sender = message.get("chat") or {}, message.get("from") or {}
    chat_id, sender_id = chat.get("id"), sender.get("id")
    if not isinstance(chat_id, int):
        return {"ok": True}
    message_text = message.get("text", "")
    command = message_text.split(maxsplit=1)[0].split("@", 1)[0] if isinstance(message_text, str) and message_text else ""
    if command == "/start":
        reply = ("Gift Platform. Для подключения откройте настройки Telegram Business → Чат-боты "
                 "и подключите этого бота. Выдавайте только необходимые права. "
                 "Не отправляйте боту коды входа, пароли или QR-коды.")
    elif command == "/help":
        reply = "Команды:\n/start — инструкция\n/id — ваш Telegram ID. Подключение Business выполняется в настройках Telegram."
    elif command == "/id":
        if chat.get("type") != "private" or not isinstance(sender_id, int) or chat_id != sender_id:
            reply = "Откройте личный чат с ботом и отправьте /id."
        elif not settings.database_url:
            reply = f"Ваш Telegram ID: {sender_id}. База данных не настроена."
        else:
            try:
                await asyncio.to_thread(register_bot_user, sender_id, chat_id,
                    sender.get("username"), sender.get("first_name"), sender.get("last_name"))
                reply = f"Ваш Telegram ID: {sender_id}. Регистрация выполнена."
            except Exception:
                logger.exception("Could not register Telegram user")
                reply = "Не удалось сохранить регистрацию. Повторите позже."
    else:
        reply = "Используйте /start, /help или /id."
    try:
        await asyncio.to_thread(_reply, chat_id, reply)
    except Exception:
        logger.exception("Could not send Telegram reply")
        raise HTTPException(status_code=502, detail="Telegram reply failed") from None
    return {"ok": True}


@router.get("/users", dependencies=[Depends(require_admin)])
async def get_registered_bot_users() -> dict[str, Any]:
    if not settings.database_url:
        raise HTTPException(status_code=503, detail="Database storage is not configured")
    users = await asyncio.to_thread(list_bot_users)
    return {"total": len(users), "users": users}
