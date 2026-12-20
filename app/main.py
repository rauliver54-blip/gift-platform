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
from app.routers.security_research import router as security_research_router
from app.routers.telegram_bot import register_webhook, router as telegram_bot_router
from app.routers.gift_links import router as gift_links_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.database_url:
        await asyncio.to_thread(initialize_database)
    if settings.bot_token and settings.bot_webhook_secret and settings.public_base_url:
        await asyncio.to_thread(register_webhook)
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.7.0",
    description=(
        "Gift Platform backend. Admin-protected Telegram QR authorization, "
        "read-only gift inventory, security inspection, and transparent gift-request links. "
        "It does not transfer gifts or collect credentials."
    ),
    lifespan=lifespan,
)

app.include_router(telegram_auth_router)
app.include_router(telegram_gifts_router)
app.include_router(security_research_router)
app.include_router(telegram_bot_router)
app.include_router(gift_links_router)

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
async def dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/links", include_in_schema=False)
async def gift_links_dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "links.html")


@app.get("/api/system/status", tags=["system"])
async def system_status() -> dict[str, object]:
    """Expose configuration readiness without returning any secret values."""
    return {
        "status": "ok",
        "telegram_api_configured": bool(settings.telegram_api_id and settings.telegram_api_hash),
        "database_configured": bool(settings.database_url),
        "session_encryption_configured": bool(settings.session_encryption_key),
        "admin_token_configured": bool(settings.admin_api_token),
        "telegram_bot_configured": bool(settings.bot_token and settings.bot_webhook_secret and settings.public_base_url),
        "features": {
            "local_url_analysis": True,
            "telegram_qr_authorization": bool(
                settings.telegram_api_id
                and settings.telegram_api_hash
                and settings.database_url
                and settings.session_encryption_key
                and settings.admin_api_token
            ),
            "gift_inventory": bool(
                settings.telegram_api_id
                and settings.telegram_api_hash
                and settings.database_url
                and settings.session_encryption_key
                and settings.admin_api_token
            ),
            "session_inventory": bool(
                settings.telegram_api_id
                and settings.telegram_api_hash
                and settings.database_url
                and settings.session_encryption_key
                and settings.admin_api_token
            ),
            "gift_request_links": bool(settings.database_url and settings.admin_api_token),
        },
    }


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "environment": settings.app_env}
