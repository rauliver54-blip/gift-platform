from __future__ import annotations

import asyncio
import secrets
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from pathlib import Path

from app.config import settings
from app.database import create_gift_link, get_gift_link, record_gift_link_visit, list_gift_links, deactivate_gift_link, update_gift_link
from app.security import require_admin
from app.routers.telegram_bot import send_notification

router = APIRouter(tags=["gift-links"])
STATIC_DIR = Path(__file__).resolve().parent.parent.parent / "static"


class GiftLinkCreate(BaseModel):
    recipient_username: str = Field(min_length=5, max_length=32, pattern=r"^[A-Za-z0-9_]+$")
    title: str = Field(default="Telegram Gift", min_length=1, max_length=80)
    description: str = Field(default="You can send a Telegram Gift to this recipient.", max_length=500)
    theme: Literal["midnight", "light", "violet"] = "midnight"
    page_config: dict[str, str] = Field(default_factory=dict)


class GiftLinkUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    description: str = Field(max_length=500)
    theme: Literal["midnight", "light", "violet"] = "midnight"
    page_config: dict[str, str] = Field(default_factory=dict)


class GiftLinkView(BaseModel):
    token: str
    url: str
    recipient_username: str
    title: str
    description: str
    theme: str
    page_config: dict[str, str] = Field(default_factory=dict)
    active: bool
    visit_count: int
    created_at: datetime


@router.post("/api/gift-links", response_model=GiftLinkView, dependencies=[Depends(require_admin)])
async def create_link(payload: GiftLinkCreate) -> GiftLinkView:
    if not settings.database_url:
        raise HTTPException(status_code=503, detail="Database storage is not configured")
    token = secrets.token_urlsafe(24)
    try:
        row = await asyncio.to_thread(
            create_gift_link, token, payload.recipient_username, payload.title, payload.description, payload.theme, payload.page_config
        )
    except Exception:
        raise HTTPException(status_code=503, detail="Could not save gift link") from None
    await asyncio.to_thread(send_notification, "link_created", "GiftFlow: создана новая ссылка для @" + row["recipient_username"] + " — " + row["title"])
    base = (settings.public_base_url or "").rstrip("/")
    return GiftLinkView(
        token=row["token"],
        url=f"{base}/gift/{row['token']}" if base else f"/gift/{row['token']}",
        recipient_username=row["recipient_username"],
        title=row["title"],
        description=row["description"],
        theme=row["theme"],
        page_config=row.get("page_config") or {},
        active=row["active"],
        visit_count=row["visit_count"],
        created_at=row["created_at"],
    )


@router.get("/api/gift-links", dependencies=[Depends(require_admin)])
async def get_links() -> dict[str, Any]:
    if not settings.database_url:
        raise HTTPException(status_code=503, detail="Database storage is not configured")
    rows = await asyncio.to_thread(list_gift_links)
    base = (settings.public_base_url or "").rstrip("/")
    return {
        "total": len(rows),
        "links": [
            {**row, "url": f"{base}/gift/{row['token']}" if base else f"/gift/{row['token']}"}
            for row in rows
        ],
    }


@router.patch("/api/gift-links/{token}", dependencies=[Depends(require_admin)])
async def edit_link(token: str, payload: GiftLinkUpdate) -> dict[str, bool]:
    if not settings.database_url:
        raise HTTPException(status_code=503, detail="Database storage is not configured")
    row = await asyncio.to_thread(update_gift_link, token, payload.title, payload.description, payload.theme, payload.page_config)
    if not row:
        raise HTTPException(status_code=404, detail="Active gift link not found")
    return {"ok": True}


@router.post("/api/gift-links/{token}/deactivate", dependencies=[Depends(require_admin)])
async def deactivate_link(token: str) -> dict[str, bool]:
    """Disable a request link while retaining its audit record."""
    if not settings.database_url:
        raise HTTPException(status_code=503, detail="Database storage is not configured")
    changed = await asyncio.to_thread(deactivate_gift_link, token)
    if changed:
        await asyncio.to_thread(send_notification, "link_disabled", "GiftFlow: ссылка " + token[:8] + "… отключена.")
    if not changed:
        raise HTTPException(status_code=404, detail="Gift link not found")
    return {"ok": True}


@router.get("/api/public/gift-links/{token}")
async def public_link(token: str) -> dict[str, Any]:
    row = await asyncio.to_thread(get_gift_link, token)
    if not row or not row["active"]:
        raise HTTPException(status_code=404, detail="Gift link not found or disabled")
    return {
        "recipient_username": row["recipient_username"],
        "title": row["title"],
        "description": row["description"],
        "theme": row["theme"],
        "page_config": row.get("page_config") or {},
    }


@router.post("/api/public/gift-links/{token}/visit")
async def visit_link(token: str, request: Request) -> dict[str, bool]:
    row = await asyncio.to_thread(get_gift_link, token)
    if not row or not row["active"]:
        raise HTTPException(status_code=404, detail="Gift link not found or disabled")
    # Count only explicit clicks on the public page action; never count raw page loads.
    total = await asyncio.to_thread(record_gift_link_visit, token)
    await asyncio.to_thread(send_notification, "visit", "GiftFlow: переход по ссылке для @" + row["recipient_username"] + " — " + row["title"] + ". Всего переходов: " + str(total) + ".")
    return {"ok": True}


@router.get("/gift/{token}", include_in_schema=False)
async def gift_landing(token: str) -> FileResponse:
    row = await asyncio.to_thread(get_gift_link, token)
    if not row or not row["active"]:
        raise HTTPException(status_code=404, detail="Gift link not found or disabled")
    return FileResponse(STATIC_DIR / "gift.html")
