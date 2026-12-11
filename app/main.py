from fastapi import FastAPI

from app.config import settings
from app.routers.telegram_auth import router as telegram_auth_router

app = FastAPI(
    title=settings.app_name,
    version="0.2.0",
    description=(
        "Gift Platform backend. QR-based Telegram authorization is available "
        "to an authenticated administrator; gift transfers are not implemented."
    ),
)

app.include_router(telegram_auth_router)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "environment": settings.app_env}
