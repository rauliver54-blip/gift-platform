from fastapi import FastAPI

from app.config import settings
from app.routers.telegram_auth import router as telegram_auth_router
from app.routers.telegram_gifts import router as telegram_gifts_router

app = FastAPI(
    title=settings.app_name,
    version="0.3.0",
    description=(
        "Gift Platform backend. Admin-protected Telegram QR authorization "
        "and read-only gift inventory are available. Gift transfers are not implemented."
    ),
)

app.include_router(telegram_auth_router)
app.include_router(telegram_gifts_router)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "environment": settings.app_env}
