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


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.database_url:
        await asyncio.to_thread(initialize_database)
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.8.0",
    description=(
        "GiftFlow: owner-approved Telegram QR authorization and read-only "
        "inventory of the connected account's collectible gifts."
    ),
    lifespan=lifespan,
)

app.include_router(telegram_auth_router)
app.include_router(telegram_gifts_router)

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
async def dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/system/status", tags=["system"])
async def system_status() -> dict[str, object]:
    """Expose configuration readiness without returning secret values."""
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
        },
    }


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "environment": settings.app_env}
