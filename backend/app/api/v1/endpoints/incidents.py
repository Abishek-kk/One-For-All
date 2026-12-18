"""Incident reports from the field.

Field workers submit and see their own; department admins see and review their department's;
central admins see and review all. Reporter, status and number come from the server.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, status

from app.api.deps import INVALID_FILTERS, incident_filters
from app.api.v1.endpoints.auth import AUTH_RESPONSES
from app.api.v1.endpoints.intelligence import schedule_analysis
from app.api.v1.endpoints.urban_state import Dependencies
from app.auth.dependencies import CurrentUser, require_permissions
from app.blueprint.service import OptionalBlueprint, gate_point
from app.core.security import AuthenticatedUser, Permission
from app.db.session import DbSession
from app.models.enums import IncidentLifecycle
from app.schemas.common import ErrorResponse
from app.schemas.reports import IncidentOut, IncidentStatusUpdate, IncidentSubmit, Page
from app.schemas.urban_state import PotentialImpactsResponse
from app.services import impact_service, incident_service
from app.services.incident_service import IncidentFilters

router = APIRouter(
    prefix="/incidents",
    tags=["Incidents"],
    responses={
        **AUTH_RESPONSES,
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "No such incident"},
    },
)

Reporter = Annotated[AuthenticatedUser, Depends(require_permissions(Permission.INCIDENT_SUBMIT))]
Reviewer = Annotated[AuthenticatedUser, Depends(require_permissions(Permission.SUBMISSION_REVIEW))]


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Submit an incident (field workers)",
    description="Saves the incident and answers at once. The location must lie inside the "
    "City Blueprint's city boundary (422 location_outside_city otherwise); the server then "
    "records the district and the associated blueprint feature IDs. Unless "
    "AUTO_ANALYZE_INCIDENTS is false, the incident is then analysed in the background; follow "
    "it with GET /intelligence/incidents/{id}/analysis.",
    responses={
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ErrorResponse,
            "description": "Invalid fields, coordinates, department, or a location outside the "
            "city",
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ErrorResponse,
            "description": "The City Blueprint dataset is not available to check the location",
        },
    },
)
def submit_incident(
    user: Reporter,
    session: DbSession,
    body: IncidentSubmit,
    request: Request,
    background: BackgroundTasks,
    city: OptionalBlueprint,
) -> IncidentOut:
    blueprint = gate_point(
        request.app.state.settings,
        city,
        body.latitude,
        body.longitude,
        selected_feature_id=body.selected_feature_id,
    )
    incident = incident_service.submit(session, user, body, blueprint=blueprint)
    schedule_analysis(request, background, session, incident.id)
    return IncidentOut.model_validate(incident)


@router.get(
    "",
    summary="Incidents visible to the signed-in user, newest first",
    description="Filter by status or lifecycle, department, severity, reported date and "
    "location. Field workers see their own reports, department administrators their "
    "department's, central administrators all. For the list prepared for the central decision "
    "agent (analysis state, duplicates), use GET /decision-agent/incidents.",
    responses=INVALID_FILTERS,
)
def list_incidents(
    user: CurrentUser,
    session: DbSession,
    filters: Annotated[IncidentFilters, Depends(incident_filters(IncidentLifecycle.ALL))],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[IncidentOut]:
    items, total = incident_service.list_visible(
        session, user, filters=filters, limit=limit, offset=offset
    )
    return Page[IncidentOut](
        items=[IncidentOut.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{incident_id}", summary="One incident")
def get_incident(incident_id: uuid.UUID, user: CurrentUser, session: DbSession) -> IncidentOut:
    return IncidentOut.model_validate(incident_service.get_visible(session, user, incident_id))


@router.patch(
    "/{incident_id}/status",
    summary="Change an incident's status (department or central admins)",
    responses={
        status.HTTP_409_CONFLICT: {
            "model": ErrorResponse,
            "description": "That status change is not allowed from the current status",
        }
    },
)
def update_incident_status(
    incident_id: uuid.UUID, user: Reviewer, session: DbSession, body: IncidentStatusUpdate
) -> IncidentOut:
    incident = incident_service.change_status(session, user, incident_id, body.status, body.note)
    return IncidentOut.model_validate(incident)


@router.get(
    "/{incident_id}/potential-impacts",
    summary="Infrastructure and places that may be affected (for assessment)",
    description="Nearby infrastructure (PostGIS), assets inside the incident's drawn area, "
    "nearby important places, and assets with a declared dependency on a nearby asset. These "
    "are candidates for assessment, never confirmed damage. Only records you may see are used.",
)
def potential_impacts(
    incident_id: uuid.UUID,
    user: CurrentUser,
    session: DbSession,
    deps: Dependencies,
    radius_m: Annotated[float, Query(gt=0, le=2000, description="Asset search radius")] = 200,
    place_radius_m: Annotated[
        float, Query(gt=0, le=5000, description="Important place search radius")
    ] = 500,
) -> PotentialImpactsResponse:
    result = impact_service.potential_impacts(
        session,
        user,
        incident_id,
        radius_m=radius_m,
        place_radius_m=place_radius_m,
        dependencies=deps,
    )
    return PotentialImpactsResponse.model_validate(result)
