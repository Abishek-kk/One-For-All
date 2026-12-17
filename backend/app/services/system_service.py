"""Service-level information about the running API. Reports only public, non-secret values."""

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.core.logging import get_logger
from app.db.session import Database
from app.schemas.common import (
    DatabaseStatus,
    HealthResponse,
    ReadinessChecks,
    ReadinessResponse,
    RootResponse,
)

logger = get_logger(__name__)


def get_root_info(settings: Settings) -> RootResponse:
    return RootResponse(
        name=settings.APP_NAME,
        description=settings.APP_DESCRIPTION,
        version=settings.APP_VERSION,
        status="ok",
        docs_url="/docs",
        health_url=f"{settings.API_V1_PREFIX}/health",
    )


def get_health(settings: Settings) -> HealthResponse:
    # Liveness only: answers even when the database is down. See check_readiness.
    return HealthResponse(
        name=settings.APP_NAME,
        status="ok",
        version=settings.APP_VERSION,
        environment=settings.ENVIRONMENT,
    )


def check_database(database: Database | None) -> DatabaseStatus:
    if database is None:
        return "not_configured"
    try:
        database.ping()
    except SQLAlchemyError as exc:
        # The error type only: driver messages can include host and connection details.
        logger.warning("Database readiness check failed", extra={"error": type(exc).__name__})
        return "unavailable"
    return "ok"


def check_readiness(database: Database | None) -> ReadinessResponse:
    database_status = check_database(database)
    return ReadinessResponse(
        status="ready" if database_status == "ok" else "not_ready",
        checks=ReadinessChecks(database=database_status),
    )
