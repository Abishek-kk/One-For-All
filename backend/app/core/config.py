"""Application settings, loaded from environment variables and an optional `.env` file."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

Environment = Literal["development", "test", "staging", "production"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]

# Only acceptable for local development; rejected when ENVIRONMENT is staging or production.
_DEV_SECRET_KEY = "dev-only-insecure-secret-key-change-me"  # noqa: S105 (dev placeholder)
# The placeholder password from .env.example; rejected when ENVIRONMENT is staging or production.
_EXAMPLE_DB_PASSWORD = "change_this_password"  # noqa: S105 (documented placeholder)
_DB_DRIVER = "postgresql+psycopg"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
        # Never echo submitted values (such as a DATABASE_URL with its password) in errors.
        hide_input_in_errors=True,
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

    # postgresql+psycopg://user:password@host:5432/dbname. When unset, the API still starts and
    # the readiness check reports the database as not configured.
    DATABASE_URL: SecretStr | None = None
    DATABASE_POOL_SIZE: int = Field(default=5, ge=1)
    DATABASE_MAX_OVERFLOW: int = Field(default=10, ge=0)
    DATABASE_POOL_TIMEOUT: int = Field(
        default=30, ge=1, description="Seconds to wait for a pooled connection."
    )
    DATABASE_POOL_RECYCLE: int = Field(
        default=1800, ge=-1, description="Seconds before a connection is replaced."
    )
    DATABASE_CONNECT_TIMEOUT: int = Field(
        default=5, ge=1, description="Seconds to wait when connecting."
    )

    # Firebase Authentication (identity only: roles and departments come from PostgreSQL).
    # Set the project ID, a service account JSON path, or both. With neither, the API still
    # starts and protected endpoints answer 503 "authentication_not_configured".
    FIREBASE_PROJECT_ID: str | None = None
    FIREBASE_CREDENTIALS_PATH: Path | None = None
    # Also reject ID tokens revoked or belonging to disabled Firebase users. Needs the service
    # account and costs one call to Firebase per request.
    FIREBASE_CHECK_REVOKED: bool = False

    # GIS (OpenStreetMap download and demo data). Paths are relative to the backend folder.
    GIS_DATA_DIR: Path = Path("data")
    OSM_AREA_NAME: str = Field(default="chennai-central", pattern=r"^[a-z0-9][a-z0-9-]{0,62}$")
    # min_lon,min_lat,max_lon,max_lat in EPSG:4326. Default: central Chennai (about 7 x 7 km).
    OSM_BBOX: str = "80.22,13.03,80.29,13.09"
    OVERPASS_URL: str = "https://overpass-api.de/api/interpreter"

    # City Blueprint: the simulated city map shared by the mobile app and the admin website.
    # The backend reads the blueprint project's data/ folder in place (one source of truth);
    # unset means ../UrbanATC-CityBlueprint/data next to the backend folder.
    CITY_BLUEPRINT_DATA_DIR: Path | None = None
    # Reject incident and planned-work locations outside the blueprint's city boundary.
    CITY_BLUEPRINT_ENFORCE_BOUNDARY: bool = True

    # Gemini (incident understanding, Phase 09). Without a key, analysis runs rule-based only.
    GEMINI_API_KEY: SecretStr | None = None
    GEMINI_MODEL: str = Field(default="gemini-2.5-flash", pattern=r"^[a-z0-9][a-z0-9.\-]{1,63}$")
    GEMINI_API_URL: str = "https://generativelanguage.googleapis.com/v1beta"
    GEMINI_TIMEOUT_SECONDS: float = Field(default=20.0, gt=0, le=120)
    # Analyse each submitted incident automatically, after the submission has been answered.
    AUTO_ANALYZE_INCIDENTS: bool = True
    # Multi-incident prioritisation: partial JSON overrides of the default weights and level
    # thresholds (app/intelligence/priority_rules.py), e.g. {"human_safety": 30}. Checked at
    # startup; an invalid value stops the app.
    PRIORITY_WEIGHTS: dict[str, float] = Field(default_factory=dict)
    PRIORITY_THRESHOLDS: dict[str, float] = Field(default_factory=dict)

    LOG_LEVEL: LogLevel = "INFO"

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def _check_database_url(cls, value: object) -> object:
        raw = value.get_secret_value() if isinstance(value, SecretStr) else value
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            return None
        if not isinstance(raw, str):
            return value
        # Messages below must never include the URL itself: it carries the password.
        try:
            url = make_url(raw.strip())
        except ArgumentError:
            raise ValueError("DATABASE_URL is not a valid database URL.") from None
        if url.drivername == "postgresql":
            url = url.set(drivername=_DB_DRIVER)
        if url.drivername != _DB_DRIVER:
            raise ValueError(f"DATABASE_URL must start with {_DB_DRIVER}://")
        if not url.host or not url.database:
            raise ValueError("DATABASE_URL must include a host and a database name.")
        return SecretStr(url.render_as_string(hide_password=False))

    @field_validator(
        "FIREBASE_PROJECT_ID", "FIREBASE_CREDENTIALS_PATH", "GEMINI_API_KEY", mode="before"
    )
    @classmethod
    def _blank_is_unset(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value

    @model_validator(mode="after")
    def _check_firebase(self) -> "Settings":
        if self.FIREBASE_CHECK_REVOKED and self.FIREBASE_CREDENTIALS_PATH is None:
            raise ValueError("FIREBASE_CHECK_REVOKED needs FIREBASE_CREDENTIALS_PATH.")
        return self

    @property
    def firebase_configured(self) -> bool:
        return self.FIREBASE_PROJECT_ID is not None or self.FIREBASE_CREDENTIALS_PATH is not None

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
            database_url = self.database_url_parts
            if database_url is not None and database_url.password == _EXAMPLE_DB_PASSWORD:
                raise ValueError("DATABASE_URL still uses the example password.")
        return self

    @property
    def is_deployed(self) -> bool:
        return self.ENVIRONMENT in ("staging", "production")

    @property
    def city_blueprint_dir(self) -> Path:
        """The blueprint's data/ folder (the default is resolved from this file, not the cwd)."""
        if self.CITY_BLUEPRINT_DATA_DIR is not None:
            return self.CITY_BLUEPRINT_DATA_DIR
        return Path(__file__).resolve().parents[3] / "UrbanATC-CityBlueprint" / "data"

    @property
    def database_url_parts(self) -> URL | None:
        """The parsed database URL. Use `render_as_string()` (password hidden) for display."""
        return make_url(self.DATABASE_URL.get_secret_value()) if self.DATABASE_URL else None


@lru_cache
def get_settings() -> Settings:
    """Settings are read once per process; tests clear the cache to override them."""
    return Settings()
