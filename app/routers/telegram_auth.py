import asyncio
import base64
import io
import uuid
from datetime import datetime, timezone
from typing import Any

import qrcode
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError
from telethon.sessions import StringSession

from app.config import settings
from app.database import load_encrypted_session, save_encrypted_session
from app.security import require_admin

router = APIRouter(
    prefix="/api/telegram",
    tags=["telegram-authorization"],
    dependencies=[Depends(require_admin)],
)


class PendingLogin:
    def __init__(self, client: TelegramClient, qr_login: Any) -> None:
        self.client = client
        self.qr_login = qr_login
        self.status = "waiting_for_scan"
        self.created_at = datetime.now(timezone.utc)
        self.expires_at = qr_login.expires
        self.session_id: str | None = None
        self.account: dict[str, Any] | None = None
        self.error: str | None = None
        self.task: asyncio.Task[None] | None = None


class QRStartResponse(BaseModel):
    request_id: str
    qr_image_data_url: str
    expires_at: datetime
    instructions: str


class QRStatusResponse(BaseModel):
    request_id: str
    status: str
    expires_at: datetime
    session_id: str | None = None
    account: dict[str, Any] | None = None
    message: str | None = None


class TelegramAuthManager:
    def __init__(self) -> None:
        self.pending: dict[str, PendingLogin] = {}
        self.lock = asyncio.Lock()

    def _validate_configuration(self) -> None:
        if not settings.telegram_api_id or not settings.telegram_api_hash:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Telegram API credentials are not configured",
            )
        if not settings.database_url:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database storage is not configured",
            )
        if not settings.session_encryption_key:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Session encryption is not configured",
            )
        try:
            Fernet(settings.session_encryption_key.encode("ascii"))
        except (ValueError, UnicodeEncodeError):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Session encryption key is invalid",
            ) from None

    async def start(self) -> tuple[str, str, datetime]:
        self._validate_configuration()
        client = TelegramClient(
            StringSession(),
            settings.telegram_api_id,
            settings.telegram_api_hash,
            device_model="Gift Platform",
            app_version="0.4.0",
        )
        try:
            await client.connect()
            if await client.is_user_authorized():
                await client.disconnect()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Unexpected pre-authorized Telegram session",
                )
            qr_login = await client.qr_login()
        except HTTPException:
            raise
        except Exception:
            await client.disconnect()
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Could not start Telegram QR authorization",
            ) from None

        request_id = uuid.uuid4().hex
        pending = PendingLogin(client, qr_login)
        async with self.lock:
            self.pending[request_id] = pending
        pending.task = asyncio.create_task(self._wait_for_approval(request_id, pending))

        image_buffer = io.BytesIO()
        qrcode.make(qr_login.url).save(image_buffer, format="PNG")
        image_data = base64.b64encode(image_buffer.getvalue()).decode("ascii")
        return request_id, f"data:image/png;base64,{image_data}", qr_login.expires

    async def _wait_for_approval(self, request_id: str, pending: PendingLogin) -> None:
        try:
            await pending.qr_login.wait()
            if not await pending.client.is_user_authorized():
                pending.status = "failed"
                pending.error = "Telegram did not authorize this session"
                return

            me = await pending.client.get_me()
            session_string = pending.client.session.save()
            fernet = Fernet(settings.session_encryption_key.encode("ascii"))
            encrypted = fernet.encrypt(session_string.encode("utf-8"))

            session_id = uuid.uuid4().hex
            await asyncio.to_thread(save_encrypted_session, session_id, encrypted)

            pending.session_id = session_id
            pending.account = {
                "id": me.id,
                "username": me.username,
                "first_name": me.first_name,
            }
            pending.status = "authorized"
        except SessionPasswordNeededError:
            pending.status = "two_factor_required"
            pending.error = (
                "Telegram requires an additional 2FA step. "
                "This service does not collect account passwords."
            )
        except asyncio.CancelledError:
            pending.status = "cancelled"
            raise
        except asyncio.TimeoutError:
            pending.status = "expired"
            pending.error = "QR token expired; start a new request"
        except Exception:
            pending.status = "failed"
            pending.error = "Telegram authorization failed; start a new request"
        finally:
            await pending.client.disconnect()

    async def get_status(self, request_id: str) -> PendingLogin:
        async with self.lock:
            pending = self.pending.get(request_id)
        if pending is None:
            raise HTTPException(status_code=404, detail="QR request not found")
        return pending

    async def cancel(self, request_id: str) -> None:
        async with self.lock:
            pending = self.pending.pop(request_id, None)
        if pending is None:
            raise HTTPException(status_code=404, detail="QR request not found")
        if pending.task and not pending.task.done():
            pending.task.cancel()
            await asyncio.gather(pending.task, return_exceptions=True)
        else:
            await pending.client.disconnect()
        pending.status = "cancelled"

    def read_session(self, session_id: str) -> str:
        if not session_id or any(c not in "0123456789abcdef" for c in session_id):
            raise HTTPException(status_code=404, detail="Session not found")
        try:
            encrypted = load_encrypted_session(session_id)
            if encrypted is None:
                raise HTTPException(status_code=404, detail="Session not found")
            return Fernet(settings.session_encryption_key.encode("ascii")).decrypt(
                encrypted
            ).decode("utf-8")
        except HTTPException:
            raise
        except (InvalidToken, ValueError, UnicodeEncodeError, RuntimeError):
            raise HTTPException(status_code=404, detail="Session not found") from None
        except Exception:
            raise HTTPException(
                status_code=503,
                detail="Session storage is temporarily unavailable",
            ) from None


auth_manager = TelegramAuthManager()


@router.post("/qr", response_model=QRStartResponse)
async def start_qr_login() -> QRStartResponse:
    request_id, image_data, expires_at = await auth_manager.start()
    return QRStartResponse(
        request_id=request_id,
        qr_image_data_url=image_data,
        expires_at=expires_at,
        instructions=(
            "Only the account owner should scan this QR code in the official "
            "Telegram app and approve the new session."
        ),
    )


@router.get("/qr/{request_id}", response_model=QRStatusResponse)
async def get_qr_status(request_id: str) -> QRStatusResponse:
    pending = await auth_manager.get_status(request_id)
    messages = {
        "waiting_for_scan": "Waiting for the account owner to scan and approve the QR code",
        "authorized": "Telegram account connected",
        "two_factor_required": pending.error,
        "expired": pending.error,
        "failed": pending.error,
        "cancelled": "Authorization request cancelled",
    }
    return QRStatusResponse(
        request_id=request_id,
        status=pending.status,
        expires_at=pending.expires_at,
        session_id=pending.session_id,
        account=pending.account,
        message=messages.get(pending.status),
    )


@router.delete("/qr/{request_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_qr_login(request_id: str) -> None:
    await auth_manager.cancel(request_id)
