"""Application settings loaded from environment variables."""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"), env_file_encoding="utf-8", extra="ignore"
    )

    APP_ENV: Literal["development", "test", "production"] = "development"
    APP_NAME: str = "PickWise"
    # demo = synthetic seed data only, live = configured external providers only,
    # hybrid = seeded data and live data, always labelled separately.
    DATA_MODE: Literal["demo", "live", "hybrid"] = "demo"
    API_PREFIX: str = "/api/v1"

    DATABASE_URL: str = "sqlite:///./pickwise_dev.db"
    REDIS_URL: str | None = None

    SESSION_SECRET: str = "change-me-in-production-please-use-a-long-random-value"
    SESSION_TTL_DAYS: int = 14
    COOKIE_SECURE: bool = False
    FRONTEND_URL: str = "http://localhost:3000"
    BACKEND_URL: str = "http://localhost:8000"
    ALLOWED_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    GOOGLE_CLIENT_ID: str | None = None
    GOOGLE_CLIENT_SECRET: str | None = None

    AI_PROVIDER: str = "none"  # "none" or "openai" (OpenAI-compatible chat completions)
    AI_API_KEY: str | None = None
    AI_BASE_URL: str = "https://api.openai.com/v1"
    AI_MODEL: str = "gpt-4o-mini"
    EMBEDDING_MODEL: str | None = None

    SEARCH_PROVIDER: str = "none"
    SEARCH_API_KEY: str | None = None

    PRODUCT_FEED_URL: str | None = None
    PRODUCT_FEED_API_KEY: str | None = None

    AMAZON_PROVIDER_ENABLED: bool = False
    FLIPKART_PROVIDER_ENABLED: bool = False

    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_USERNAME: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_FROM: str = "no-reply@pickwise.local"

    CACHE_TTL_SECONDS: int = 600
    REQUEST_TIMEOUT_SECONDS: float = 8.0
    MAX_CONCURRENT_REQUESTS: int = 6
    RATE_LIMIT_AUTH_PER_MINUTE: int = 20
    RATE_LIMIT_API_PER_MINUTE: int = 120

    DEMO_SEED_ON_START: bool = True
    WORKER_INTERVAL_SECONDS: int = 1800

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")

    @property
    def ai_enabled(self) -> bool:
        return self.AI_PROVIDER != "none" and bool(self.AI_API_KEY)


@lru_cache
def get_settings() -> Settings:
    return Settings()
