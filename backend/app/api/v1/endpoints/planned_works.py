"""Planned maintenance and construction work, submitted for review before it starts."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.v1.endpoints.auth import AUTH_RESPONSES
from app.auth.dependencies import CurrentUser, require_permissions
from app.blueprint.service import OptionalBlueprint, gate_point
from app.core.security import AuthenticatedUser, Permission
from app.db.session import DbSession
from app.models.enums import PlannedWorkStatus
from app.schemas.common import ErrorResponse
from app.schemas.reports import Page, PlannedWorkOut, PlannedWorkStatusUpdate, PlannedWorkSubmit
from app.services import planned_work_service

router = APIRouter(
    prefix="/planned-works",
    tags=["Planned work"],
    responses={
        **AUTH_RESPONSES,
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "No such planned work"},
    },
)

Submitter = Annotated[
    AuthenticatedUser, Depends(require_permissions(Permission.PLANNED_WORK_SUBMIT))
]
Reviewer = Annotated[AuthenticatedUser, Depends(require_permissions(Permission.SUBMISSION_REVIEW))]


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Submit planned work (field workers)",
    responses={
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ErrorResponse,
            "description": "Invalid fields, dates, coordinates or department",
        }
    },
)
def submit_planned_work(
    user: Submitter,
    session: DbSession,
    body: PlannedWorkSubmit,
    request: Request,
    city: OptionalBlueprint,
) -> PlannedWorkOut:
    # A planned-work point, when given, must lie inside the City Blueprint like an incident's.
    gate_point(request.app.state.settings, city, body.latitude, body.longitude)
    return PlannedWorkOut.model_validate(planned_work_service.submit(session, user, body))


@router.get("", summary="Planned work visible to the signed-in user, newest first")
def list_planned_works(
    user: CurrentUser,
    session: DbSession,
    status_filter: Annotated[PlannedWorkStatus | None, Query(alias="status")] = None,
    department_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[PlannedWorkOut]:
    items, total = planned_work_service.list_visible(
        session, user, status=status_filter, department_id=department_id, limit=limit, offset=offset
    )
    return Page[PlannedWorkOut](
        items=[PlannedWorkOut.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{work_id}", summary="One planned work")
def get_planned_work(work_id: uuid.UUID, user: CurrentUser, session: DbSession) -> PlannedWorkOut:
    return PlannedWorkOut.model_validate(planned_work_service.get_visible(session, user, work_id))


@router.patch(
    "/{work_id}/status",
    summary="Change a planned work's status (department or central admins)",
    responses={
        status.HTTP_409_CONFLICT: {
            "model": ErrorResponse,
            "description": "That status change is not allowed from the current status",
        }
    },
)
def update_planned_work_status(
    work_id: uuid.UUID, user: Reviewer, session: DbSession, body: PlannedWorkStatusUpdate
) -> PlannedWorkOut:
    work = planned_work_service.change_status(session, user, work_id, body.status, body.note)
    return PlannedWorkOut.model_validate(work)
