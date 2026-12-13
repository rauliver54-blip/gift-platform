import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import check_database_connection, initialize_database
from app.routers.telegram_bot import register_webhook, router as telegram_bot_router
from app.routers.telegram_business import router as telegram_business_router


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
    description="Gift Platform using Telegram Bot API and owner-authorized Telegram Business connections.",
    lifespan=lifespan,
)
app.include_router(telegram_bot_router)
app.include_router(telegram_business_router)


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault(
        "Content-Security-Policy",
        "frame-ancestors 'none'; base-uri 'self'; object-src 'none'",
    )
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
async def dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/system/status", tags=["system"])
async def system_status() -> dict[str, object]:
    return {
        "status": "ok",
        "database_configured": bool(settings.database_url),
        "admin_token_configured": bool(settings.admin_api_token),
        "telegram_bot_configured": bool(settings.bot_token and settings.bot_webhook_secret and settings.public_base_url),
        "telegram_business_gifts": True,
        "telegram_mtproto_required": False,
    }


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "environment": settings.app_env}



@app.get("/health/ready", tags=["system"])
async def readiness() -> dict[str, object]:
    """Readiness probe: verifies configured dependencies without exposing secrets."""
    checks: dict[str, str] = {}
    if not settings.database_url:
        checks["database"] = "not_configured"
        raise HTTPException(status_code=503, detail={"status": "not_ready", "checks": checks})
    try:
        await asyncio.to_thread(check_database_connection)
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "unavailable"
        raise HTTPException(status_code=503, detail={"status": "not_ready", "checks": checks}) from None
    return {"status": "ready", "checks": checks}
