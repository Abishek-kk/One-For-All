from fastapi import APIRouter

from app.api.deps import SettingsDep
from app.schemas.common import HealthResponse
from app.services import system_service

router = APIRouter(tags=["System"])


@router.get("/health", summary="API health check")
def health(settings: SettingsDep) -> HealthResponse:
    return system_service.get_health(settings)
