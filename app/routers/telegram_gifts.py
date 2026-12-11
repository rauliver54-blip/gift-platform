from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from telethon import TelegramClient, functions, types
from telethon.errors import RPCError
from telethon.sessions import StringSession

from app.config import settings
from app.routers.telegram_auth import auth_manager
from app.security import require_admin

router = APIRouter(
    prefix="/api/telegram",
    tags=["telegram-gifts"],
    dependencies=[Depends(require_admin)],
)


class GiftItem(BaseModel):
    gift_id: str | None
    kind: str
    title: str
    slug: str | None = None
    collectible_number: int | None = None
    received_at: datetime
    message_id: int | None = None
    saved_id: str | None = None
    is_pinned: bool
    transfer_stars: str | None = None
    can_transfer_at: datetime | None = None


class GiftPage(BaseModel):
    account_id: int
    total_count: int
    items: list[GiftItem]
    next_offset: str | None = None


def _as_datetime(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
    return datetime.fromtimestamp(value, tz=timezone.utc)


def _serialize_gift(saved: Any) -> GiftItem:
    gift = saved.gift
    unique = gift.__class__.__name__ == "StarGiftUnique"
    title = getattr(gift, "title", None) or "Telegram Gift"

    return GiftItem(
        gift_id=str(gift.id) if getattr(gift, "id", None) is not None else None,
        kind="collectible" if unique else "standard",
        title=title,
        slug=getattr(gift, "slug", None),
        collectible_number=(
            getattr(gift, "num", None) if unique else getattr(saved, "gift_num", None)
        ),
        received_at=_as_datetime(saved.date),
        message_id=getattr(saved, "msg_id", None),
        saved_id=(
            str(saved.saved_id) if getattr(saved, "saved_id", None) is not None else None
        ),
        is_pinned=not bool(getattr(saved, "unsaved", False)),
        transfer_stars=(
            str(saved.transfer_stars)
            if getattr(saved, "transfer_stars", None) is not None
            else None
        ),
        can_transfer_at=_as_datetime(getattr(saved, "can_transfer_at", None)),
    )


@router.get("/sessions/{session_id}/gifts", response_model=GiftPage)
async def list_account_gifts(
    session_id: str,
    offset: str = Query(default="", max_length=512),
    limit: int = Query(default=50, ge=1, le=100),
) -> GiftPage:
    if not settings.telegram_api_id or not settings.telegram_api_hash:
        raise HTTPException(status_code=503, detail="Telegram API is not configured")
    if not settings.session_encryption_key:
        raise HTTPException(status_code=503, detail="Session encryption is not configured")

    session_string = auth_manager.read_session(session_id)
    client = TelegramClient(
        StringSession(session_string),
        settings.telegram_api_id,
        settings.telegram_api_hash,
        device_model="Gift Platform",
        app_version="0.3.0",
    )

    try:
        await client.connect()
        if not await client.is_user_authorized():
            raise HTTPException(
                status_code=409,
                detail="Telegram session is no longer authorized",
            )

        account = await client.get_me()
        result = await client(
            functions.payments.GetSavedStarGiftsRequest(
                peer=types.InputPeerSelf(),
                offset=offset,
                limit=limit,
                exclude_hosted=True,
            )
        )
        items = [_serialize_gift(item) for item in result.gifts]
        return GiftPage(
            account_id=account.id,
            total_count=result.count,
            items=items,
            next_offset=getattr(result, "next_offset", None),
        )
    except HTTPException:
        raise
    except RPCError:
        raise HTTPException(
            status_code=502,
            detail="Telegram could not return the gift list; retry later",
        ) from None
    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Could not read gifts from the connected Telegram account",
        ) from None
    finally:
        await client.disconnect()
