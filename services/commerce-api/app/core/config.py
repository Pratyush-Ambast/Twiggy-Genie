"""Application configuration loaded from environment variables."""
from __future__ import annotations

import os
import secrets
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_SQLITE_PATH = REPO_ROOT / "data" / "processed" / "twiggy_local.db"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Twiggy + Genie Commerce API"
    APP_ENV: str = "development"
    APP_DEBUG: bool = False
    APP_SECRET_KEY: str = ""
    TOKEN_EXPIRE_MINUTES: int = 1440
    CONFIRMATION_TTL_SECONDS: int = 600
    HIGH_VALUE_ORDER_THRESHOLD_INR: float = 2000.0

    BACKEND_URL: str = "http://localhost:8000"
    FRONTEND_URL: str = "http://localhost:3000"
    MCP_SERVER_URL: str = "http://localhost:8000/mcp"
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    SUPABASE_URL: str = ""
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    DATABASE_URL: str = ""

    AI_PROVIDER: str = "auto"  # auto | gemini | mock
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"

    WEATHER_API_KEY: str = ""
    WEATHER_API_BASE_URL: str = "https://api.openweathermap.org/data/2.5/weather"

    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 120

    @property
    def effective_secret_key(self) -> str:
        if self.APP_SECRET_KEY and len(self.APP_SECRET_KEY) >= 16:
            return self.APP_SECRET_KEY
        # Deterministic dev secret ONLY in development/test; require explicit key in production
        if self.APP_ENV.lower() == "production":
            raise RuntimeError("APP_SECRET_KEY must be set (>= 16 chars) in production")
        env_fallback = os.environ.get("_TWIGGY_DEV_SECRET")
        if not env_fallback:
            env_fallback = secrets.token_hex(32)
            os.environ["_TWIGGY_DEV_SECRET"] = env_fallback
        return env_fallback

    @property
    def effective_database_url(self) -> str:
        if self.DATABASE_URL and self.DATABASE_URL.strip():
            url = self.DATABASE_URL.strip()
            if url.startswith("postgres://"):
                url = "postgresql://" + url[len("postgres://") :]
            return url
        DEFAULT_SQLITE_PATH.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{DEFAULT_SQLITE_PATH.as_posix()}"

    @property
    def is_postgres(self) -> bool:
        return self.effective_database_url.startswith("postgresql")

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]
        if self.FRONTEND_URL and self.FRONTEND_URL not in origins:
            origins.append(self.FRONTEND_URL)
        return origins

    @property
    def effective_ai_provider(self) -> str:
        pref = self.AI_PROVIDER.strip().lower()
        if pref == "gemini":
            return "gemini" if self.GEMINI_API_KEY.strip() else "mock"
        if pref == "mock":
            return "mock"
        return "gemini" if self.GEMINI_API_KEY.strip() else "mock"


@lru_cache
def get_settings() -> Settings:
    return Settings()
