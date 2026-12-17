"""Service-level information about the running API. Reports only public, non-secret values."""

from app.core.config import Settings
from app.schemas.common import HealthResponse, RootResponse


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
    # Liveness only. Database and Firebase checks are added when those integrations exist.
    return HealthResponse(
        name=settings.APP_NAME,
        status="ok",
        version=settings.APP_VERSION,
        environment=settings.ENVIRONMENT,
    )
