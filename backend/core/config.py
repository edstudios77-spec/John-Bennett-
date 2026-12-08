"""Application configuration loaded from environment variables and .env."""

import logging
import secrets
from enum import Enum
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
logger = logging.getLogger("backend.config")


class Environment(str, Enum):
    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"


class DataMode(str, Enum):
    """Where market and account data come from."""

    MOCK = "mock"  # generated data, development only; always labelled MOCK
    MT5 = "mt5"  # real MT5 terminal (Phase 5)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AI MT5 Trading Platform"
    app_env: Environment = Environment.DEVELOPMENT
    log_level: str = "INFO"
    log_format: str = "text"  # text | json

    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1, le=65535)
    api_prefix: str = "/api/v1"

    # Stored as a comma-separated string so it reads naturally from .env.
    cors_origins: str = "http://localhost:5500,http://127.0.0.1:5500"

    # --- Security ---
    # Required outside development. In development a random key is generated
    # at startup, which logs everyone out on restart.
    secret_key: SecretStr | None = None
    access_token_minutes: int = Field(default=15, ge=1, le=240)
    refresh_token_days: int = Field(default=7, ge=1, le=90)
    allow_registration: bool = True
    login_rate_limit: int = Field(default=10, ge=1)  # attempts per window per IP+email
    login_rate_window_seconds: int = Field(default=300, ge=1)

    # --- Data ---
    data_mode: DataMode = DataMode.MOCK
    mock_tick_interval_seconds: float = Field(default=1.0, ge=0.05)

    # --- WebSocket ---
    ws_auth_timeout_seconds: float = Field(default=10.0, gt=0)
    ws_max_subscriptions: int = Field(default=50, ge=1)

    # --- Trading safety ---
    # Live trading stays disabled until every safety phase has passed.
    live_trading_enabled: bool = False

    @field_validator("log_level")
    @classmethod
    def _normalise_log_level(cls, value: str) -> str:
        value = value.upper()
        if value not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError(f"Invalid LOG_LEVEL: {value}")
        return value

    @field_validator("log_format")
    @classmethod
    def _check_log_format(cls, value: str) -> str:
        value = value.lower()
        if value not in {"text", "json"}:
            raise ValueError("LOG_FORMAT must be 'text' or 'json'")
        return value

    @field_validator("api_prefix")
    @classmethod
    def _normalise_prefix(cls, value: str) -> str:
        value = "/" + value.strip("/")
        return "" if value == "/" else value

    @model_validator(mode="after")
    def _production_safety(self) -> "Settings":
        if self.app_env == Environment.DEVELOPMENT:
            return self
        problems = []
        key = self.secret_key.get_secret_value() if self.secret_key else ""
        if len(key) < 32:
            problems.append("SECRET_KEY must be set to at least 32 characters")
        if self.data_mode == DataMode.MOCK:
            problems.append("DATA_MODE=mock is only allowed in development (no fabricated data outside dev)")
        if "*" in self.cors_origin_list:
            problems.append("CORS_ORIGINS must not contain '*'")
        if problems:
            raise ValueError(f"Unsafe configuration for {self.app_env.value}: " + "; ".join(problems))
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_development(self) -> bool:
        return self.app_env == Environment.DEVELOPMENT

    def resolved_secret_key(self) -> str:
        """The JWT signing key. Generated once per process in development if unset."""
        if self.secret_key:
            return self.secret_key.get_secret_value()
        if not hasattr(self, "_generated_key"):
            logger.warning("SECRET_KEY not set: using a random development key (sessions reset on restart)")
            object.__setattr__(self, "_generated_key", secrets.token_urlsafe(48))
        return self._generated_key  # type: ignore[attr-defined]


@lru_cache
def get_settings() -> Settings:
    return Settings()
