from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from telethon import TelegramClient, functions
from telethon.errors import RPCError
from telethon.sessions import StringSession

from app.config import settings
from app.routers.telegram_auth import auth_manager
from app.security import require_admin

router = APIRouter(
    prefix="/api/security",
    tags=["security-research"],
    dependencies=[Depends(require_admin)],
)


class AuthorizationItem(BaseModel):
    current: bool
    official_app: bool
    unconfirmed: bool
    password_pending: bool
    device_model: str
    platform: str
    system_version: str
    app_name: str
    app_version: str
    date_created: datetime
    date_active: datetime
    ip: str
    country: str
    region: str


class AuthorizationReport(BaseModel):
    account_id: int
    authorization_ttl_days: int
    sessions: list[AuthorizationItem]


def _date(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
    return datetime.fromtimestamp(value, tz=timezone.utc)


def _make_client(session_id: str) -> TelegramClient:
    if not settings.telegram_api_id or not settings.telegram_api_hash:
        raise HTTPException(status_code=503, detail="Telegram API is not configured")
    if not settings.session_encryption_key:
        raise HTTPException(status_code=503, detail="Session encryption is not configured")
    session_string = auth_manager.read_session(session_id)
    return TelegramClient(
        StringSession(session_string),
        settings.telegram_api_id,
        settings.telegram_api_hash,
        device_model="Gift Platform Security Research",
        app_version="0.6.0",
    )


@router.get("/sessions/{session_id}/authorizations", response_model=AuthorizationReport)
async def list_authorizations(session_id: str) -> AuthorizationReport:
    """Read-only inventory of active Telegram sessions for the connected account."""
    client = _make_client(session_id)
    try:
        await client.connect()
        if not await client.is_user_authorized():
            raise HTTPException(status_code=409, detail="Telegram session is no longer authorized")
        account = await client.get_me()
        result = await client(functions.account.GetAuthorizationsRequest())
        items = [
            AuthorizationItem(
                current=bool(getattr(item, "current", False)),
                official_app=bool(getattr(item, "official_app", False)),
                unconfirmed=bool(getattr(item, "unconfirmed", False)),
                password_pending=bool(getattr(item, "password_pending", False)),
                device_model=item.device_model,
                platform=item.platform,
                system_version=item.system_version,
                app_name=item.app_name,
                app_version=item.app_version,
                date_created=_date(item.date_created),
                date_active=_date(item.date_active),
                ip=item.ip,
                country=item.country,
                region=item.region,
            )
            for item in result.authorizations
        ]
        return AuthorizationReport(
            account_id=account.id,
            authorization_ttl_days=result.authorization_ttl_days,
            sessions=items,
        )
    except HTTPException:
        raise
    except RPCError:
        raise HTTPException(status_code=502, detail="Telegram could not return active sessions") from None
    except Exception:
        raise HTTPException(status_code=502, detail="Could not inspect Telegram sessions") from None
    finally:
        await client.disconnect()
