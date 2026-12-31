"""Application configuration loaded securely from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from backend.version import APP_NAME, APP_VERSION

# Project root directory (NexusMind/)
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"


class Settings(BaseSettings):
    """Central configuration for development, testing, and production."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = APP_NAME
    app_version: str = APP_VERSION
    environment: Literal["development", "testing", "production"] = "development"
    debug: bool = False
    log_level: str = "INFO"

    # Server
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: str = "http://127.0.0.1:8000,http://localhost:8000"

    # Database (SQLite default; set postgresql+psycopg://... in production)
    database_url: str = Field(
        default=f"sqlite:///{(DATA_DIR / 'nexusmind.db').as_posix()}"
    )

    # AI Provider configuration (kept separate from route handlers)
    ai_provider: Literal["gemini", "openai", "openai_compatible"] = "gemini"
    ai_api_key: SecretStr = Field(default=SecretStr(""))
    ai_model: str = "gemini-3.5-flash-lite"
    ai_base_url: str = ""
    ai_timeout_seconds: float = Field(default=45.0, gt=1.0, le=180.0)
    ai_max_tokens: int = Field(default=2048, ge=64, le=8192)
    ai_temperature: float = Field(default=0.7, ge=0.0, le=2.0)

    # Conversation context & limits
    max_history_messages: int = Field(default=20, ge=2, le=100)
    max_message_length: int = Field(default=8000, ge=100, le=32000)

    # Multimodal upload limits (MB)
    max_image_size_mb: int = Field(default=10, ge=1, le=20)
    max_video_size_mb: int = Field(default=25, ge=1, le=100)

    # Rate limiting (per client IP / user, sliding window)
    rate_limit_enabled: bool = True
    rate_limit_requests: int = Field(default=30, ge=1, le=1000)
    rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)

    # Authentication & session settings
    session_cookie_name: str = "nexusmind_session"
    session_expire_days: int = Field(default=7, ge=1, le=90)

    @field_validator("ai_provider", mode="before")
    @classmethod
    def normalize_provider(cls, value: str) -> str:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("log_level", mode="before")
    @classmethod
    def normalize_log_level(cls, value: str) -> str:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [item.strip() for item in self.cors_origins.split(",") if item.strip()]
        return origins or ["http://127.0.0.1:8000"]

    @property
    def is_ai_configured(self) -> bool:
        raw_key = self.ai_api_key.get_secret_value().strip()
        return bool(raw_key) and not raw_key.lower().startswith("your_")

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.lower().startswith("sqlite")

    def get_api_key(self) -> str:
        """Return the raw API key string only for outbound provider requests."""
        return self.ai_api_key.get_secret_value().strip()


ENV_FILE = BASE_DIR / ".env"


@lru_cache(maxsize=2)
def _load_settings_cached(_env_mtime_ns: int) -> Settings:
    """Cache Settings keyed by .env modification timestamp."""
    return Settings()


def get_settings() -> Settings:
    """Return cached settings, automatically reloading if .env changes on disk."""
    try:
        env_mtime_ns = ENV_FILE.stat().st_mtime_ns
    except OSError:
        env_mtime_ns = 0
    return _load_settings_cached(env_mtime_ns)
