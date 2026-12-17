"""Shared urban state and infrastructure dependency graph (read-only).

Every signed-in user may call these; what they return is limited to the records the user may
see anyway (assets: public map data + own department; incidents and planned works: own
submissions / department / city, by role).
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import SettingsDep
from app.api.v1.endpoints.auth import AUTH_RESPONSES
from app.auth.dependencies import CurrentUser
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.db.session import DbSession
from app.gis import dependencies
from app.models.enums import DepartmentCode, EntityType, ReliabilityStatus
from app.schemas.common import ErrorResponse
from app.schemas.urban_state import DependencyGraphResponse, UrbanEntityPage, UrbanStateOverview
from app.services import dependency_graph, urban_state

logger = get_logger(__name__)

router = APIRouter(prefix="/urban-state", tags=["Shared urban state"], responses=AUTH_RESPONSES)
graph_router = APIRouter(
    prefix="/dependency-graph",
    tags=["Dependency graph"],
    responses={
        **AUTH_RESPONSES,
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "No such entity"},
    },
)


class DependencyConfigInvalidError(AppError):
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    code = "dependency_config_invalid"


def get_dependencies(settings: SettingsDep) -> list[dependencies.Dependency]:
    """The configured explicit dependencies (overridable in tests)."""
    try:
        return dependencies.load(settings.GIS_DATA_DIR)
    except (dependencies.DependencyConfigError, ValueError) as exc:
        logger.error("Invalid dependency configuration", extra={"error": str(exc)})
        raise DependencyConfigInvalidError(
            "The infrastructure dependency configuration is invalid."
        ) from None


Dependencies = Annotated[list[dependencies.Dependency], Depends(get_dependencies)]
RadiusM = Annotated[float, Query(gt=0, le=2000, description="Spatial search radius in metres")]


@router.get("/overview", summary="Counts, department summaries and data reliability")
def overview(user: CurrentUser, session: DbSession) -> UrbanStateOverview:
    return UrbanStateOverview.model_validate(urban_state.overview(session, user))


@router.get(
    "/entities",
    summary="Assets, incidents and planned works in one list, most recently updated first",
)
def entities(
    user: CurrentUser,
    session: DbSession,
    entity_type: Annotated[list[EntityType] | None, Query()] = None,
    department: DepartmentCode | None = None,
    reliability: ReliabilityStatus | None = None,
    active_only: bool = False,
    include_simulated: Annotated[
        bool, Query(description="False hides SIMULATED sample assets")
    ] = True,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> UrbanEntityPage:
    allowed = [
        t for t in (entity_type or urban_state.ENTITY_TYPES) if t in urban_state.ENTITY_TYPES
    ]
    filters = urban_state.EntityFilters(
        entity_types=tuple(dict.fromkeys(allowed)),
        department=department,
        reliability=reliability,
        active_only=active_only,
        include_simulated=include_simulated,
    )
    items, total = urban_state.entity_page(session, user, filters, limit=limit, offset=offset)
    return UrbanEntityPage.model_validate(
        {"items": items, "total": total, "limit": limit, "offset": offset}
    )


@graph_router.get(
    "/{entity_id}",
    summary="Relationships of an infrastructure asset, incident or planned work",
    description="Spatial proximity (nearby, not connected), assets inside an incident's area, "
    "and explicitly configured dependencies, each with its basis and data reliability.",
)
def entity_graph(
    entity_id: uuid.UUID,
    user: CurrentUser,
    session: DbSession,
    deps: Dependencies,
    radius_m: RadiusM = 100,
) -> DependencyGraphResponse:
    result = dependency_graph.entity_graph(
        session, user, entity_id, radius_m=radius_m, dependencies=deps
    )
    return DependencyGraphResponse.model_validate(dependency_graph.graph_response(result))
