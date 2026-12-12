from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.config import settings
from app.database import get_business_connection, list_business_connections
from app.routers.telegram_bot import telegram_request
from app.security import require_admin

router = APIRouter(prefix="/api/telegram/business", tags=["telegram-business"],
                   dependencies=[Depends(require_admin)])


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
