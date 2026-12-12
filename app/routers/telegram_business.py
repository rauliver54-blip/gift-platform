from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.config import settings
from app.database import (
    create_gift_transfer_event,
    finish_gift_transfer_event,
    get_business_connection,
    list_business_connections,
    list_gift_transfer_events,
)
from app.routers.telegram_bot import telegram_request
from app.security import require_admin

router = APIRouter(prefix="/api/telegram/business", tags=["telegram-business"],
                   dependencies=[Depends(require_admin)])


class TransferConfirmation(BaseModel):
    confirmed: bool
    confirmed_star_count: int | None = None


class GiftList(BaseModel):
    total_count: int
    gifts: list[dict[str, Any]]
    next_offset: str | None = None


@router.get("/connections")
async def connections() -> dict[str, Any]:
    if not settings.database_url:
        raise HTTPException(status_code=503, detail="Database storage is not configured")
    items = await asyncio.to_thread(list_business_connections)
    return {"total": len(items), "connections": items}


@router.get("/connections/{connection_id}/gifts", response_model=GiftList)
async def gifts(connection_id: str, offset: str = Query(default="", max_length=512), limit: int = Query(default=50, ge=1, le=100)) -> GiftList:
    if not settings.database_url:
        raise HTTPException(status_code=503, detail="Database storage is not configured")
    connection = await asyncio.to_thread(get_business_connection, connection_id)
    if not connection or not connection["is_enabled"]:
        raise HTTPException(status_code=404, detail="Active Business connection not found")
    rights = connection.get("rights") or {}
    if not rights.get("can_view_gifts_and_stars"):
        raise HTTPException(status_code=403, detail="Owner did not grant gift viewing permission")
    try:
        result = await asyncio.to_thread(telegram_request, "getBusinessAccountGifts", {
            "business_connection_id": connection_id,
            "offset": offset,
            "limit": limit,
        })
    except Exception:
        raise HTTPException(status_code=502, detail="Telegram could not return business gifts") from None
    return GiftList(total_count=result.get("total_count", 0),
                    gifts=result.get("gifts", []), next_offset=result.get("next_offset"))


@router.post("/connections/{connection_id}/gifts/{owned_gift_id}/transfer")
async def transfer_selected_gift(
    connection_id: str,
    owned_gift_id: str,
    confirmation: TransferConfirmation,
) -> dict[str, Any]:
    """Transfer one specific unique gift after a deliberate dashboard confirmation."""
    if not confirmation.confirmed:
        raise HTTPException(status_code=400, detail="Owner confirmation is required")
    if not settings.database_url:
        raise HTTPException(status_code=503, detail="Database storage is not configured")

    connection = await asyncio.to_thread(get_business_connection, connection_id)
    if not connection or not connection["is_enabled"]:
        raise HTTPException(status_code=404, detail="Active Business connection not found")
    rights = connection.get("rights") or {}
    if not rights.get("can_transfer_and_upgrade_gifts"):
        raise HTTPException(status_code=403, detail="Owner did not grant gift transfer permission")
    if not rights.get("can_view_gifts_and_stars"):
        raise HTTPException(status_code=403, detail="Gift viewing permission is required")

    try:
        result = await asyncio.to_thread(telegram_request, "getBusinessAccountGifts", {
            "business_connection_id": connection_id,
            "limit": 100,
        })
    except Exception:
        raise HTTPException(status_code=502, detail="Could not verify the current gift inventory") from None

    gift = next((item for item in result.get("gifts", [])
                 if item.get("owned_gift_id") == owned_gift_id), None)
    if not gift or gift.get("type") != "unique":
        raise HTTPException(status_code=404, detail="The selected unique gift was not found")
    if gift.get("can_be_transferred") is not True:
        raise HTTPException(status_code=409, detail="Telegram reports that this gift cannot be transferred")

    star_count = int(gift.get("transfer_star_count") or 0)
    if star_count > 0:
        if not rights.get("can_transfer_stars"):
            raise HTTPException(status_code=403, detail="Paid transfer requires the Stars transfer permission")
        if confirmation.confirmed_star_count != star_count:
            raise HTTPException(status_code=400, detail="The exact Stars cost must be confirmed before transfer")
    elif confirmation.confirmed_star_count not in (None, 0):
        raise HTTPException(status_code=400, detail="Unexpected Stars confirmation")

    recipient_id = settings.gift_recipient_chat_id
    reserved = await asyncio.to_thread(
        create_gift_transfer_event, connection_id, owned_gift_id, recipient_id, star_count
    )
    if not reserved:
        raise HTTPException(status_code=409, detail="A transfer attempt for this gift is already recorded")

    payload: dict[str, Any] = {
        "business_connection_id": connection_id,
        "owned_gift_id": owned_gift_id,
        "new_owner_chat_id": recipient_id,
    }
    if star_count > 0:
        payload["star_count"] = star_count

    try:
        await asyncio.to_thread(telegram_request, "transferGift", payload)
    except Exception as exc:
        await asyncio.to_thread(
            finish_gift_transfer_event, connection_id, owned_gift_id, "failed", str(exc)[:500]
        )
        raise HTTPException(
            status_code=502,
            detail=("Telegram transfer failed. The attempt was recorded; verify the gift in Telegram "
                    "before attempting any manual recovery. The recipient chat must have been active "
                    "within the last 24 hours.")
        ) from None

    await asyncio.to_thread(
        finish_gift_transfer_event, connection_id, owned_gift_id, "succeeded", "Telegram returned ok"
    )
    return {
        "status": "succeeded",
        "owned_gift_id": owned_gift_id,
        "recipient_chat_id": recipient_id,
        "star_count": star_count,
    }


@router.get("/transfers")
async def transfer_history(limit: int = Query(default=100, ge=1, le=500)) -> dict[str, Any]:
    if not settings.database_url:
        raise HTTPException(status_code=503, detail="Database storage is not configured")
    events = await asyncio.to_thread(list_gift_transfer_events, limit)
    return {"total": len(events), "events": events}
