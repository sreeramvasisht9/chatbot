from functools import lru_cache
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Chatbot API"
    debug: bool = False

    database_url: str = "sqlite+aiosqlite:///./dev.db"

    redis_url: str = ""

    openai_api_key: Optional[str] = None
    openai_model: str = "gpt-4o-mini"

    idempotency_ttl_seconds: int = 86400

    session_lock_ttl_seconds: int = 30

    max_retries: int = 3
    retry_base_delay_seconds: float = 0.1


@lru_cache
def get_settings() -> Settings:
    return Settings()
