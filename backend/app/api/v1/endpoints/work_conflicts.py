"""Planned-work conflicts: detect, list, read and manage conflicts between planned works.

Department and central administrators (SUBMISSION_REVIEW). City-wide detection is for central
administrators; department administrators run it for one of their works and see conflicts
between their own department's works. Managing a conflict records a decision only: no planned
work is changed and no scheduling alternative is applied.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query, status

from app.api.v1.endpoints.auth import AUTH_RESPONSES
from app.api.v1.endpoints.urban_state import Dependencies
from app.auth.dependencies import require_permissions
from app.core.security import AuthenticatedUser, Permission
from app.db.session import DbSession
from app.models.enums import (
    ConflictCertainty,
    ConflictStatus,
    ConflictType,
    DepartmentCode,
    Severity,
)
from app.schemas.common import ErrorResponse
from app.schemas.work_conflict import (
    AcknowledgeRequest,
    ConflictList,
    ConflictOut,
    DecisionRequest,
    DetectionOut,
    DetectRequest,
    ResolveRequest,
)
from app.services import work_conflict_service as service

router = APIRouter(
    prefix="/planned-work-conflicts",
    tags=["Planned work conflicts"],
    responses={
        **AUTH_RESPONSES,
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Not found"},
    },
)

Reviewer = Annotated[AuthenticatedUser, Depends(require_permissions(Permission.SUBMISSION_REVIEW))]
MANAGE = {
    status.HTTP_403_FORBIDDEN: {
        "model": ErrorResponse,
        "description": "Not an administrator of both works' departments, or a conflict "
        "involving your own submission (`own_submission`)",
    },
    status.HTTP_409_CONFLICT: {
        "model": ErrorResponse,
        "description": "Not allowed from the current status (`invalid_status_transition`)",
    },
}


def _out(row: service.PlannedWorkConflict, user: AuthenticatedUser) -> ConflictOut:
    return ConflictOut.model_validate(service.response(row, user))


@router.post(
    "/detect",
    summary="Detect conflicts between scheduled and ongoing planned works",
    description="Compares every scheduled or ongoing planned work (or those involving "
    "`work_id`) by schedule, location (PostGIS), roads, declared service interruptions and "
    "infrastructure (dependency graph). Each conflict is CONFIRMED or POTENTIAL with the "
    "grounds it rests on, an explanation and scheduling alternatives when the data allows. "
    "Stored one per pair of works: new ones are OPEN, ones no longer found are CLEARED. "
    "Proximity alone never confirms an infrastructure conflict. Nothing is executed.",
    responses={
        status.HTTP_403_FORBIDDEN: {
            "model": ErrorResponse,
            "description": "City-wide runs are for central administrators",
        }
    },
)
def detect_conflicts(
    user: Reviewer,
    session: DbSession,
    deps: Dependencies,
    body: Annotated[DetectRequest | None, Body()] = None,
) -> DetectionOut:
    work_id = body.work_id if body else None
    result = service.detect(session, user, dependencies=deps, work_id=work_id)
    return DetectionOut.model_validate(service.detection_response(result, user))


@router.get("", summary="Stored planned-work conflicts within your scope")
def list_conflicts(
    user: Reviewer,
    session: DbSession,
    status_filter: Annotated[
        list[ConflictStatus] | None,
        Query(alias="status", description="Only these statuses (repeatable)"),
    ] = None,
    certainty: ConflictCertainty | None = None,
    conflict_type: Annotated[
        ConflictType | None, Query(description="Only conflicts with this ground")
    ] = None,
    severity: Severity | None = None,
    department: Annotated[
        DepartmentCode | None, Query(description="Either work belongs to this department")
    ] = None,
    work_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ConflictList:
    filters = service.ConflictFilters(
        statuses=tuple(status_filter or ()),
        certainty=certainty,
        conflict_type=conflict_type,
        severity=severity,
        department=department,
        work_id=work_id,
    )
    rows, total = service.listing(session, user, filters, limit=limit, offset=offset)
    return ConflictList(
        items=[_out(row, user) for row in rows], total=total, limit=limit, offset=offset
    )


@router.get("/{conflict_id}", summary="One conflict with its grounds, alternatives and history")
def get_conflict(conflict_id: uuid.UUID, user: Reviewer, session: DbSession) -> ConflictOut:
    row = service.get(session, user, conflict_id)
    history = service.events(session, row.id)
    return ConflictOut.model_validate(service.response(row, user, history=history))


@router.post(
    "/{conflict_id}/acknowledge",
    summary="Acknowledge a conflict (an administrator has looked at it)",
    responses=MANAGE,
)
def acknowledge_conflict(
    conflict_id: uuid.UUID,
    user: Reviewer,
    session: DbSession,
    body: Annotated[AcknowledgeRequest | None, Body()] = None,
) -> ConflictOut:
    note = body.note if body else None
    row = service.change_status(session, user, conflict_id, ConflictStatus.ACKNOWLEDGED, note)
    return _out(row, user)


@router.post(
    "/{conflict_id}/resolve",
    summary="Record how the departments resolved a conflict",
    description="`resolution` RESCHEDULED, COMBINED, COORDINATED or ACCEPTED, a reason of at "
    "least 10 characters and optionally the recommended alternative chosen. Recorded only: "
    "the planned works are not changed.",
    responses=MANAGE,
)
def resolve_conflict(
    conflict_id: uuid.UUID, body: ResolveRequest, user: Reviewer, session: DbSession
) -> ConflictOut:
    row = service.change_status(
        session,
        user,
        conflict_id,
        ConflictStatus.RESOLVED,
        body.note,
        resolution=body.resolution,
        alternative_id=body.alternative_id,
    )
    return _out(row, user)


@router.post(
    "/{conflict_id}/dismiss",
    summary="Dismiss a conflict as not real, with the reason",
    responses=MANAGE,
)
def dismiss_conflict(
    conflict_id: uuid.UUID, body: DecisionRequest, user: Reviewer, session: DbSession
) -> ConflictOut:
    row = service.change_status(session, user, conflict_id, ConflictStatus.DISMISSED, body.note)
    return _out(row, user)


@router.post(
    "/{conflict_id}/reopen",
    summary="Reopen a resolved or dismissed conflict, with the reason",
    responses=MANAGE,
)
def reopen_conflict(
    conflict_id: uuid.UUID, body: DecisionRequest, user: Reviewer, session: DbSession
) -> ConflictOut:
    row = service.change_status(session, user, conflict_id, ConflictStatus.OPEN, body.note)
    return _out(row, user)
