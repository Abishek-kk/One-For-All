"""Incidents: submit, list, read, change status."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.exceptions import NotFoundError
from app.core.security import AuthenticatedUser, Permission, ensure_record_access, scope_filter
from app.models import Evidence, Incident
from app.models.enums import EntityType, IncidentStatus
from app.schemas.reports import IncidentSubmit
from app.services import reports

S = IncidentStatus

# Status changes an admin may make. ANALYZING, PLAN_PENDING and APPROVED belong to the
# coordination workflow of later phases; records in them can still be progressed or closed.
TRANSITIONS: dict[IncidentStatus, frozenset[IncidentStatus]] = {
    S.REPORTED: frozenset({S.UNDER_REVIEW, S.VERIFIED, S.REJECTED}),
    S.UNDER_REVIEW: frozenset({S.VERIFIED, S.REJECTED}),
    S.VERIFIED: frozenset({S.IN_PROGRESS, S.RESOLVED, S.REJECTED}),
    S.ANALYZING: frozenset({S.IN_PROGRESS, S.RESOLVED, S.REJECTED}),
    S.PLAN_PENDING: frozenset({S.IN_PROGRESS, S.RESOLVED, S.REJECTED}),
    S.APPROVED: frozenset({S.IN_PROGRESS, S.RESOLVED}),
    S.IN_PROGRESS: frozenset({S.RESOLVED}),
    S.RESOLVED: frozenset({S.CLOSED, S.IN_PROGRESS}),
    S.REJECTED: frozenset({S.CLOSED, S.UNDER_REVIEW}),
    S.CLOSED: frozenset(),
}


def _query():  # noqa: ANN202
    return select(Incident).options(
        joinedload(Incident.department), selectinload(Incident.evidence)
    )


def _load(session: Session, incident_id: uuid.UUID, *, for_update: bool = False) -> Incident:
    statement = _query().where(Incident.id == incident_id)
    if for_update:
        statement = statement.with_for_update(of=Incident)
    incident = session.scalars(statement).unique().one_or_none()
    if incident is None:
        raise NotFoundError("Incident not found.")
    return incident


def load(session: Session, incident_id: uuid.UUID) -> Incident:
    """One incident with its department and evidence, without an access check. Internal use
    only (automatic analysis); requests go through `get_visible`."""
    return _load(session, incident_id)


def submit(session: Session, user: AuthenticatedUser, data: IncidentSubmit) -> Incident:
    department = reports.resolve_department(session, data.department_id, data.department)
    point = reports.gps_point(data.latitude, data.longitude)
    incident = Incident(
        title=data.title,
        description=data.description,
        incident_type=data.incident_type,
        department_id=department.id,
        reported_by=user.user_id,  # never from the request
        severity=data.severity,
        situation=data.situation,
        location=point,
        location_description=data.location_description,
        status=IncidentStatus.REPORTED,
    )
    session.add(incident)
    session.flush()  # assigns incident_number and reported_at
    for row in reports.evidence_rows(
        data.evidence,
        uploaded_by=user.user_id,
        location=point,
        accuracy=data.location_accuracy_m,
    ):
        session.add(Evidence(incident_id=incident.id, **row))
    reports.audit(
        session,
        user,
        action="INCIDENT_SUBMITTED",
        entity_type=EntityType.INCIDENT,
        entity_id=incident.id,
        old_status=None,
        new_status=IncidentStatus.REPORTED,
        extra={"incident_number": incident.incident_number},
    )
    session.commit()
    return _load(session, incident.id)


def list_visible(
    session: Session,
    user: AuthenticatedUser,
    *,
    status: IncidentStatus | None = None,
    department_id: uuid.UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[Sequence[Incident], int]:
    filters = [
        scope_filter(
            user, department_column=Incident.department_id, owner_columns=[Incident.reported_by]
        )
    ]
    if status is not None:
        filters.append(Incident.status == status)
    if department_id is not None:
        filters.append(Incident.department_id == department_id)
    total = session.scalar(select(func.count()).select_from(Incident).where(*filters)) or 0
    items = (
        session.scalars(
            _query()
            .where(*filters)
            .order_by(Incident.reported_at.desc(), Incident.id)
            .limit(limit)
            .offset(offset)
        )
        .unique()
        .all()
    )
    return items, total


def get_visible(session: Session, user: AuthenticatedUser, incident_id: uuid.UUID) -> Incident:
    incident = _load(session, incident_id)
    reports.ensure_can_view(
        user, department_id=incident.department_id, owner_id=incident.reported_by
    )
    return incident


def change_status(
    session: Session,
    user: AuthenticatedUser,
    incident_id: uuid.UUID,
    new_status: IncidentStatus,
    note: str | None = None,
) -> Incident:
    incident = _load(session, incident_id, for_update=True)
    ensure_record_access(user, Permission.SUBMISSION_REVIEW, department_id=incident.department_id)
    reports.ensure_not_own_submission(user, incident.reported_by)
    old_status = incident.status
    reports.ensure_transition(TRANSITIONS, old_status, new_status)

    incident.status = new_status
    if new_status in (IncidentStatus.RESOLVED, IncidentStatus.CLOSED):
        incident.resolved_at = incident.resolved_at or datetime.now(UTC)
    else:
        incident.resolved_at = None
    reports.audit(
        session,
        user,
        action="INCIDENT_STATUS_CHANGED",
        entity_type=EntityType.INCIDENT,
        entity_id=incident.id,
        old_status=old_status,
        new_status=new_status,
        description=note,
    )
    session.commit()
    return _load(session, incident.id)
