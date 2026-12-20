import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import initialize_database
from app.routers.telegram_auth import router as telegram_auth_router
from app.routers.telegram_gifts import router as telegram_gifts_router
from app.routers.gift_links import router as gift_links_router
from app.routers.telegram_bot import router as telegram_bot_router, register_webhook


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.database_url:
        await asyncio.to_thread(initialize_database)
    if settings.bot_token and settings.bot_webhook_secret and settings.public_base_url:
        try:
            await asyncio.to_thread(register_webhook)
        except Exception:
            import logging
            logging.getLogger(__name__).exception("Telegram webhook registration failed")
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.9.0",
    description=(
        "GiftFlow: Telegram QR authorization, owner gift inventory, "
        "transparent voluntary gift-request links, and Telegram bot registration."
    ),
    lifespan=lifespan,
)

app.include_router(telegram_auth_router)
app.include_router(telegram_gifts_router)
app.include_router(gift_links_router)
app.include_router(telegram_bot_router)

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
async def dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/links", include_in_schema=False)
async def links_dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "links.html")


@app.get("/api/system/status", tags=["system"])
async def system_status() -> dict[str, object]:
    configured = bool(
        settings.telegram_api_id
        and settings.telegram_api_hash
        and settings.database_url
        and settings.session_encryption_key
        and settings.admin_api_token
    )
    return {
        "status": "ok",
        "telegram_api_configured": bool(settings.telegram_api_id and settings.telegram_api_hash),
        "database_configured": bool(settings.database_url),
        "session_encryption_configured": bool(settings.session_encryption_key),
        "admin_token_configured": bool(settings.admin_api_token),
        "features": {
            "telegram_qr_authorization": configured,
            "collectible_gift_inventory": configured,
            "gift_request_links": bool(settings.database_url and settings.admin_api_token),
            "telegram_bot_registration": bool(settings.bot_token and settings.bot_webhook_secret),
        },
    }


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "environment": settings.app_env}
