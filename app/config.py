from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Gift Platform API"
    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    log_level: str = "INFO"

    database_url: str | None = None
    telegram_api_id: int | None = None
    telegram_api_hash: str | None = None
    session_encryption_key: str | None = None
    admin_api_token: str | None = None
    bot_token: str | None = None
    bot_webhook_secret: str | None = None
    public_base_url: str | None = None
    gift_recipient_chat_id: int = 6078476193

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
