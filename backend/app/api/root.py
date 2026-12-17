from fastapi import APIRouter

from app.api.deps import SettingsDep
from app.schemas.common import RootResponse
from app.services import system_service

router = APIRouter(tags=["System"])


@router.get("/", summary="API information")
def root(settings: SettingsDep) -> RootResponse:
    return system_service.get_root_info(settings)
