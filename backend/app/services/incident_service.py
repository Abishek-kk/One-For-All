"""Incidents: submit, list (with filters), read, change status."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import TYPE_CHECKING, Any

from geoalchemy2 import Geography
from sqlalchemy import ColumnElement, cast, func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.exceptions import NotFoundError, UnprocessableError
from app.core.security import AuthenticatedUser, Permission, ensure_record_access, scope_filter
from app.gis import queries
from app.gis.overpass import BBox
from app.models import Department, Evidence, Incident
from app.models.enums import (
    DepartmentCode,
    EntityType,
    IncidentLifecycle,
    IncidentStatus,
    Severity,
)
from app.models.types import SRID
from app.schemas.reports import IncidentSubmit
from app.services import reports

if TYPE_CHECKING:
    from app.blueprint.dataset import CityBlueprint

S = IncidentStatus
L = IncidentLifecycle

LIFECYCLE_STATUSES: dict[IncidentLifecycle, frozenset[IncidentStatus]] = {
    L.PENDING: frozenset({S.REPORTED, S.UNDER_REVIEW}),
    L.ACTIVE: frozenset({S.VERIFIED, S.ANALYZING, S.PLAN_PENDING, S.APPROVED, S.IN_PROGRESS}),
    L.CLOSED: frozenset({S.RESOLVED, S.REJECTED, S.CLOSED}),
}
LIFECYCLE_STATUSES[L.UNRESOLVED] = LIFECYCLE_STATUSES[L.PENDING] | LIFECYCLE_STATUSES[L.ACTIVE]
LIFECYCLE_STATUSES[L.ALL] = frozenset(IncidentStatus)
_GEOGRAPHY = Geography(srid=SRID)
MAX_RADIUS_M = 20_000


def lifecycle_of(status: IncidentStatus) -> IncidentLifecycle:
    for lifecycle in (L.PENDING, L.ACTIVE, L.CLOSED):
        if status in LIFECYCLE_STATUSES[lifecycle]:
            return lifecycle
    raise ValueError(status)  # pragma: no cover (every status is in one group)


def area_or_point() -> ColumnElement[object]:
    """The incident's drawn area when it has one, else its GPS point."""
    return func.coalesce(Incident.geometry, Incident.location)


@dataclass(frozen=True, slots=True)
class Near:
    latitude: float
    longitude: float
    radius_m: float


@dataclass(frozen=True, slots=True)
class IncidentFilters:
    """Filters shared by GET /incidents and the multi-incident list. Build with `build` so the
    combination is validated; every list is also limited to the caller's scope."""

    lifecycle: IncidentLifecycle = L.ALL
    statuses: tuple[IncidentStatus, ...] = ()
    department_ids: tuple[uuid.UUID, ...] = ()
    departments: tuple[DepartmentCode, ...] = ()
    severities: tuple[Severity, ...] = ()
    reported_from: datetime | None = None
    reported_to: datetime | None = None
    bbox: BBox | None = None
    near: Near | None = None

    @classmethod
    def build(
        cls,
        *,
        lifecycle: IncidentLifecycle = L.ALL,
        statuses: Sequence[IncidentStatus] = (),
        department_ids: Sequence[uuid.UUID] = (),
        departments: Sequence[DepartmentCode] = (),
        severities: Sequence[Severity] = (),
        reported_from: datetime | None = None,
        reported_to: datetime | None = None,
        bbox: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
        radius_m: float | None = None,
    ) -> "IncidentFilters":
        """Validated filters, or UnprocessableError (422) naming the problem."""
        reported_from, reported_to = _utc(reported_from), _utc(reported_to)
        if reported_from and reported_to and reported_from > reported_to:
            raise UnprocessableError(
                "reported_from must not be after reported_to.", code="invalid_date_range"
            )
        outside = sorted(set(statuses) - LIFECYCLE_STATUSES[lifecycle])
        if outside:
            raise UnprocessableError(
                f"Status {', '.join(outside)} is not in lifecycle {lifecycle}. Use lifecycle=ALL "
                "to filter by any status.",
                code="status_outside_lifecycle",
            )
        given = [v is not None for v in (latitude, longitude, radius_m)]
        if any(given) and not all(given):
            raise UnprocessableError(
                "A location filter needs latitude, longitude and radius_m together.",
                code="incomplete_location_filter",
            )
        near = None
        if all(given):
            assert latitude is not None and longitude is not None and radius_m is not None  # noqa: S101
            if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                raise UnprocessableError("Coordinates out of range.", code="invalid_location")
            if not 0 < radius_m <= MAX_RADIUS_M:
                raise UnprocessableError(
                    f"radius_m must be above 0 and at most {MAX_RADIUS_M}.", code="invalid_radius"
                )
            near = Near(latitude, longitude, radius_m)
        box = None
        if bbox is not None:
            if near is not None:
                raise UnprocessableError(
                    "Use either bbox or latitude/longitude/radius_m, not both.",
                    code="conflicting_location_filters",
                )
            try:
                box = BBox.parse(bbox)
            except ValueError as exc:
                raise UnprocessableError(str(exc), code="invalid_bbox") from None
        return cls(
            lifecycle=lifecycle,
            statuses=tuple(dict.fromkeys(statuses)),
            department_ids=tuple(dict.fromkeys(department_ids)),
            departments=tuple(dict.fromkeys(departments)),
            severities=tuple(dict.fromkeys(severities)),
            reported_from=reported_from,
            reported_to=reported_to,
            bbox=box,
            near=near,
        )

    def as_dict(self) -> dict[str, object]:
        """The filters applied, for echoing back to the client."""
        return {
            "lifecycle": self.lifecycle,
            "statuses": sorted(self.statuses or LIFECYCLE_STATUSES[self.lifecycle]),
            "department_ids": list(self.department_ids),
            "departments": list(self.departments),
            "severities": list(self.severities),
            "reported_from": self.reported_from,
            "reported_to": self.reported_to,
            "bbox": self.bbox.as_list() if self.bbox else None,
            "near": (
                {
                    "latitude": self.near.latitude,
                    "longitude": self.near.longitude,
                    "radius_m": self.near.radius_m,
                }
                if self.near
                else None
            ),
        }


def _utc(value: datetime | None) -> datetime | None:
    """Naive timestamps are taken as UTC."""
    if value is None or value.tzinfo is not None:
        return value
    return value.replace(tzinfo=UTC)


def time_bound(value: str, *, name: str, end_of_day: bool) -> datetime:
    """A `reported_from` / `reported_to` query value: an ISO 8601 date-time, or a plain date
    (YYYY-MM-DD, a UTC day), which means the start of that day, or for an upper bound its end,
    so `reported_to=2026-12-17` includes the whole of 17 December."""
    text = value.strip()
    try:
        if len(text) == 10:
            start = datetime.combine(date.fromisoformat(text), time.min, tzinfo=UTC)
            return start + timedelta(days=1, microseconds=-1) if end_of_day else start
        parsed = datetime.fromisoformat(text)
    except ValueError:
        raise UnprocessableError(
            f"{name} must be a date (YYYY-MM-DD) or an ISO 8601 date-time.", code="invalid_date"
        ) from None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def filter_clauses(user: AuthenticatedUser, filters: IncidentFilters) -> list[ColumnElement[bool]]:
    """WHERE clauses for `filters`, always including the caller's scope."""
    clauses = [
        scope_filter(
            user, department_column=Incident.department_id, owner_columns=[Incident.reported_by]
        )
    ]
    statuses = set(filters.statuses) or set(LIFECYCLE_STATUSES[filters.lifecycle])
    if statuses != set(IncidentStatus):
        clauses.append(Incident.status.in_(sorted(statuses)))
    if filters.department_ids:
        clauses.append(Incident.department_id.in_(filters.department_ids))
    if filters.departments:
        clauses.append(
            Incident.department_id.in_(
                select(Department.id).where(Department.code.in_(filters.departments))
            )
        )
    if filters.severities:
        clauses.append(Incident.severity.in_(filters.severities))
    if filters.reported_from is not None:
        clauses.append(Incident.reported_at >= filters.reported_from)
    if filters.reported_to is not None:
        clauses.append(Incident.reported_at <= filters.reported_to)
    if filters.bbox is not None:
        clauses.append(func.ST_Intersects(area_or_point(), queries.envelope(filters.bbox)))
    if filters.near is not None:
        near = filters.near
        clauses.append(
            func.ST_DWithin(
                cast(area_or_point(), _GEOGRAPHY),
                cast(queries.point(near.latitude, near.longitude), _GEOGRAPHY),
                near.radius_m,
            )
        )
    return clauses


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


def detail_query():  # noqa: ANN201
    """SELECT incidents with their department and evidence (the IncidentOut shape)."""
    return select(Incident).options(
        joinedload(Incident.department), selectinload(Incident.evidence)
    )


def _load(session: Session, incident_id: uuid.UUID, *, for_update: bool = False) -> Incident:
    statement = detail_query().where(Incident.id == incident_id)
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


def submit(
    session: Session,
    user: AuthenticatedUser,
    data: IncidentSubmit,
    *,
    blueprint: "CityBlueprint | None" = None,
) -> Incident:
    """Save a field report. `blueprint` is given when the point lies inside the City Blueprint
    (see app.blueprint.service.gate_point): the incident is then associated with its district
    and nearby blueprint features."""
    department = reports.resolve_department(session, data.department_id, data.department)
    point = reports.gps_point(data.latitude, data.longitude)
    location_description = data.location_description
    city: dict[str, Any] = {"location_source": "GPS"}
    if blueprint is not None:
        association = blueprint.associate(
            data.longitude,
            data.latitude,
            department.code.value,
            selected_feature_id=data.selected_feature_id,
        )
        city = {
            "location_source": "CITY_BLUEPRINT",
            "city_district_id": association.location.district_id,
            "city_feature_ids": association.feature_ids,
            "city_reference": association.reference(),
        }
        location_description = location_description or association.location.description[:255]
    incident = Incident(
        title=data.title,
        description=data.description,
        incident_type=data.incident_type,
        department_id=department.id,
        reported_by=user.user_id,  # never from the request
        severity=data.severity,
        situation=data.situation,
        location=point,
        location_description=location_description,
        status=IncidentStatus.REPORTED,
        **city,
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
    filters: IncidentFilters | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[Sequence[Incident], int]:
    """Incidents in the caller's scope matching `filters`, newest first."""
    clauses = filter_clauses(user, filters or IncidentFilters())
    total = session.scalar(select(func.count()).select_from(Incident).where(*clauses)) or 0
    items = (
        session.scalars(
            detail_query()
            .where(*clauses)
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
