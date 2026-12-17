from fastapi import APIRouter, Response, status

from app.api.deps import SettingsDep
from app.db.session import DatabaseDep
from app.schemas.common import HealthResponse, ReadinessResponse
from app.services import system_service

router = APIRouter(tags=["System"])


@router.get("/health", summary="API health check (liveness)")
def health(settings: SettingsDep) -> HealthResponse:
    return system_service.get_health(settings)


@router.get(
    "/health/ready",
    summary="Readiness check: the API can reach its database",
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ReadinessResponse,
            "description": "A dependency is unavailable or not configured",
        }
    },
)
def readiness(response: Response, database: DatabaseDep) -> ReadinessResponse:
    result = system_service.check_readiness(database)
    if result.status != "ready":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return result
