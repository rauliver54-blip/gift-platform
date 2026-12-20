from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from telethon import TelegramClient, functions, types
from telethon.errors import RPCError
from telethon.sessions import StringSession

from app.config import settings
from app.database import list_gift_observations, list_gift_scans, record_gift_observations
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


@router.post("/sessions/{session_id}/gifts/snapshot")
async def snapshot_account_gifts(session_id: str) -> dict[str, Any]:
    """Scan the complete inventory and record gifts observed on the owner's account."""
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
            raise HTTPException(status_code=409, detail="Telegram session is no longer authorized")
        account = await client.get_me()
        all_items: list[GiftItem] = []
        offset = ""
        seen_offsets: set[str] = set()
        for _ in range(100):
            result = await client(
                functions.payments.GetSavedStarGiftsRequest(
                    peer=types.InputPeerSelf(),
                    offset=offset,
                    limit=100,
                    exclude_hosted=True,
                )
            )
            all_items.extend(_serialize_gift(item) for item in result.gifts)
            next_offset = getattr(result, "next_offset", None)
            if not next_offset:
                break
            if next_offset in seen_offsets or next_offset == offset:
                raise HTTPException(status_code=502, detail="Telegram returned a repeated pagination cursor")
            seen_offsets.add(next_offset)
            offset = next_offset
        else:
            raise HTTPException(status_code=502, detail="Gift inventory exceeded the safe scan limit")

        scan = record_gift_observations(
            account.id,
            [item.model_dump(mode="json") for item in all_items],
        )
        return {
            "account_id": account.id,
            "observed_count": len(all_items),
            "scan": scan,
            "message": "Complete inventory scan recorded. Count changes are inventory differences, not proof of a transfer.",
        }
    except HTTPException:
        raise
    except RPCError:
        raise HTTPException(status_code=502, detail="Telegram could not return the gift list; retry later") from None
    except Exception:
        raise HTTPException(status_code=502, detail="Could not record the connected Telegram account inventory") from None
    finally:
        await client.disconnect()


@router.get("/accounts/{account_id}/gift-history")
async def get_gift_history(account_id: int, limit: int = Query(default=200, ge=1, le=500)) -> dict[str, Any]:
    rows = await __import__("asyncio").to_thread(list_gift_observations, account_id, limit)
    return {
        "account_id": account_id,
        "items": [
            {
                "gift_key": row["gift_key"],
                "gift": row["payload"],
                "first_seen_at": row["first_seen_at"],
                "last_seen_at": row["last_seen_at"],
                "present_in_latest_scan": row["present"],
            }
            for row in rows
        ],
        "note": "First seen means first observed by GiftFlow; absence from the latest complete scan does not establish a transfer or its cause.",
    }



@router.get("/accounts/{account_id}/gift-scans")
async def get_gift_scans(account_id: int, limit: int = Query(default=50, ge=1, le=200)) -> dict[str, Any]:
    scans = await __import__("asyncio").to_thread(list_gift_scans, account_id, limit)
    return {
        "account_id": account_id,
        "items": scans,
        "note": "Count deltas compare complete scans only; they do not identify a cause or prove a transfer.",
    }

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
