"""Planned work: submit, list, read, change status."""

import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.exceptions import NotFoundError
from app.core.security import AuthenticatedUser, Permission, ensure_record_access, scope_filter
from app.models import Evidence, PlannedWork
from app.models.enums import EntityType, PlannedWorkStatus
from app.schemas.reports import PlannedWorkSubmit
from app.services import reports

S = PlannedWorkStatus

TRANSITIONS: dict[PlannedWorkStatus, frozenset[PlannedWorkStatus]] = {
    S.PENDING: frozenset({S.UNDER_REVIEW, S.APPROVED, S.REJECTED}),
    S.UNDER_REVIEW: frozenset({S.APPROVED, S.REJECTED}),
    S.MODIFICATION_REQUESTED: frozenset({S.UNDER_REVIEW, S.REJECTED}),
    S.APPROVED: frozenset({S.IN_PROGRESS}),
    S.IN_PROGRESS: frozenset({S.COMPLETED}),
    S.REJECTED: frozenset(),
    S.COMPLETED: frozenset(),
    S.CANCELLED: frozenset(),
}


def _query():  # noqa: ANN202
    return select(PlannedWork).options(
        joinedload(PlannedWork.department), selectinload(PlannedWork.evidence)
    )


def _load(session: Session, work_id: uuid.UUID, *, for_update: bool = False) -> PlannedWork:
    statement = _query().where(PlannedWork.id == work_id)
    if for_update:
        statement = statement.with_for_update(of=PlannedWork)
    work = session.scalars(statement).unique().one_or_none()
    if work is None:
        raise NotFoundError("Planned work not found.")
    return work


def submit(session: Session, user: AuthenticatedUser, data: PlannedWorkSubmit) -> PlannedWork:
    department = reports.resolve_department(session, data.department_id, data.department)
    point = reports.gps_point(data.latitude, data.longitude)
    work = PlannedWork(
        title=data.title,
        description=data.description,
        department_id=department.id,
        submitted_by=user.user_id,  # never from the request
        work_type=data.work_type,
        location=point,
        location_description=data.location_description,
        planned_start=data.planned_start,
        planned_end=data.planned_end,
        coordination_requirements=list(data.coordination_requirements),
        notes=data.notes,
        status=PlannedWorkStatus.PENDING,
    )
    session.add(work)
    session.flush()  # assigns work_number and timestamps
    for row in reports.evidence_rows(
        data.evidence,
        uploaded_by=user.user_id,
        location=point,
        accuracy=data.location_accuracy_m,
    ):
        session.add(Evidence(planned_work_id=work.id, **row))
    reports.audit(
        session,
        user,
        action="PLANNED_WORK_SUBMITTED",
        entity_type=EntityType.PLANNED_WORK,
        entity_id=work.id,
        old_status=None,
        new_status=PlannedWorkStatus.PENDING,
        extra={"work_number": work.work_number},
    )
    session.commit()
    return _load(session, work.id)


def list_visible(
    session: Session,
    user: AuthenticatedUser,
    *,
    status: PlannedWorkStatus | None = None,
    department_id: uuid.UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[Sequence[PlannedWork], int]:
    filters = [
        scope_filter(
            user,
            department_column=PlannedWork.department_id,
            owner_columns=[PlannedWork.submitted_by],
        )
    ]
    if status is not None:
        filters.append(PlannedWork.status == status)
    if department_id is not None:
        filters.append(PlannedWork.department_id == department_id)
    total = session.scalar(select(func.count()).select_from(PlannedWork).where(*filters)) or 0
    items = (
        session.scalars(
            _query()
            .where(*filters)
            .order_by(PlannedWork.created_at.desc(), PlannedWork.id)
            .limit(limit)
            .offset(offset)
        )
        .unique()
        .all()
    )
    return items, total


def get_visible(session: Session, user: AuthenticatedUser, work_id: uuid.UUID) -> PlannedWork:
    work = _load(session, work_id)
    reports.ensure_can_view(user, department_id=work.department_id, owner_id=work.submitted_by)
    return work


def change_status(
    session: Session,
    user: AuthenticatedUser,
    work_id: uuid.UUID,
    new_status: PlannedWorkStatus,
    note: str | None = None,
) -> PlannedWork:
    work = _load(session, work_id, for_update=True)
    ensure_record_access(user, Permission.SUBMISSION_REVIEW, department_id=work.department_id)
    reports.ensure_not_own_submission(user, work.submitted_by)
    old_status = work.status
    reports.ensure_transition(TRANSITIONS, old_status, new_status)

    work.status = new_status
    reports.audit(
        session,
        user,
        action="PLANNED_WORK_STATUS_CHANGED",
        entity_type=EntityType.PLANNED_WORK,
        entity_id=work.id,
        old_status=old_status,
        new_status=new_status,
        description=note,
    )
    session.commit()
    return _load(session, work.id)
