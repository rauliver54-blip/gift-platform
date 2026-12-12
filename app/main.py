import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI\nfrom fastapi.responses import FileResponse\nfrom fastapi.staticfiles import StaticFiles\nfrom pathlib import Path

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
    version="0.6.0",
    description=(
        "Gift Platform backend. Admin-protected Telegram QR authorization "
        "Read-only gift inventory, phishing-URL heuristics, and active-session security inspection are available. Gift transfers are not implemented."
    ),
    lifespan=lifespan,
)

app.include_router(telegram_auth_router)
app.include_router(telegram_gifts_router)
app.include_router(security_research_router)\n\nSTATIC_DIR = Path(__file__).resolve().parent.parent / "static"\napp.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")\n\n\n@app.get("/", include_in_schema=False)\nasync def dashboard() -> FileResponse:\n    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "environment": settings.app_env}
