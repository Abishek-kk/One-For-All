"""Application settings, loaded from environment variables and an optional `.env` file."""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

Environment = Literal["development", "test", "staging", "production"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]

# Only acceptable for local development; rejected when ENVIRONMENT is staging or production.
_DEV_SECRET_KEY = "dev-only-insecure-secret-key-change-me"  # noqa: S105 (dev placeholder)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    APP_NAME: str = "Urban ATC API"
    APP_VERSION: str = "1.0.0"
    APP_DESCRIPTION: str = "Adaptive Urban Coordination Controller Backend"
    ENVIRONMENT: Environment = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"

    SECRET_KEY: SecretStr = SecretStr(_DEV_SECRET_KEY)

    BACKEND_HOST: str = "127.0.0.1"
    BACKEND_PORT: int = Field(default=8000, ge=1, le=65535)

    # Comma-separated in the environment, e.g. "http://localhost:8081,http://127.0.0.1:8081".
    CORS_ORIGINS: Annotated[list[str], NoDecode] = Field(default_factory=list)

    # Not used until the database phase; nothing connects to it yet.
    DATABASE_URL: SecretStr | None = None
    FIREBASE_PROJECT_ID: str | None = None

    LOG_LEVEL: LogLevel = "INFO"

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("LOG_LEVEL", mode="before")
    @classmethod
    def _upper_log_level(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

    @field_validator("API_V1_PREFIX")
    @classmethod
    def _check_prefix(cls, value: str) -> str:
        if not value.startswith("/") or value.endswith("/"):
            raise ValueError("API_V1_PREFIX must start with '/' and not end with '/'.")
        return value

    @model_validator(mode="after")
    def _check_deployed_settings(self) -> "Settings":
        if self.is_deployed:
            if self.SECRET_KEY.get_secret_value() == _DEV_SECRET_KEY:
                raise ValueError(f"SECRET_KEY must be set when ENVIRONMENT is {self.ENVIRONMENT}.")
            if self.DEBUG:
                raise ValueError(f"DEBUG must be false when ENVIRONMENT is {self.ENVIRONMENT}.")
            if "*" in self.CORS_ORIGINS:
                raise ValueError("CORS_ORIGINS must list explicit origins outside development.")
        return self

    @property
    def is_deployed(self) -> bool:
        return self.ENVIRONMENT in ("staging", "production")


@lru_cache
def get_settings() -> Settings:
    """Settings are read once per process; tests clear the cache to override them."""
    return Settings()
