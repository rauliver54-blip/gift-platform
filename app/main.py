import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import settings
from app.database import initialize_database
from app.routers.telegram_auth import router as telegram_auth_router
from app.routers.telegram_gifts import router as telegram_gifts_router
from app.routers.security_research import router as security_research_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.database_url:
        await asyncio.to_thread(initialize_database)
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.5.0",
    description=(
        "Gift Platform backend. Admin-protected Telegram QR authorization "
        "read-only gift inventory, active-session inspection, and Business Bot permission inspection are available. Gift transfers are not implemented."
    ),
    lifespan=lifespan,
)

app.include_router(telegram_auth_router)
app.include_router(telegram_gifts_router)
app.include_router(security_research_router)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "environment": settings.app_env}
