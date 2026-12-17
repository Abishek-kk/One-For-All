"""Shared urban state: one read-only view of assets, incidents and planned works.

Nothing is copied: each call reads the existing tables (scoped to what the caller may see) and
turns every row into the same record shape, with a reliability classification. Records are
read with light columns only (no geometries), so a few thousand assets stay cheap.

Visibility is the same as everywhere else in the API:

* assets: `queries.asset_visibility` (public map data + own department; central: all)
* incidents / planned works: `scope_filter` (own submissions / department / city)
"""

import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser, scope_filter
from app.gis import sources
from app.gis.queries import asset_visibility
from app.models import AuditLog, Department, Incident, InfrastructureAsset, PlannedWork
from app.models.enums import (
    DepartmentCode,
    EntityType,
    IncidentStatus,
    PlannedWorkStatus,
    ReliabilityStatus,
    VerificationReferenceType,
    VerificationStatus,
)
from app.models.verification import Verification
from app.services import reliability

Asset = InfrastructureAsset

CLOSED_INCIDENT = frozenset(
    {IncidentStatus.RESOLVED, IncidentStatus.REJECTED, IncidentStatus.CLOSED}
)
CLOSED_WORK = frozenset(
    {PlannedWorkStatus.COMPLETED, PlannedWorkStatus.CANCELLED, PlannedWorkStatus.REJECTED}
)
ENTITY_TYPES = (EntityType.INFRASTRUCTURE_ASSET, EntityType.INCIDENT, EntityType.PLANNED_WORK)


@dataclass(frozen=True, slots=True)
class EntityFilters:
    entity_types: tuple[EntityType, ...] = ENTITY_TYPES
    department: DepartmentCode | None = None
    reliability: ReliabilityStatus | None = None
    active_only: bool = False
    include_simulated: bool = True


def _department(row: Any) -> dict[str, Any]:
    return {"id": row.department_id, "code": row.department_code, "name": row.department_name}


def _location(row: Any) -> dict[str, float] | None:
    if row.latitude is None or row.longitude is None:
        return None
    return {"latitude": row.latitude, "longitude": row.longitude}


def _department_columns() -> list[Any]:
    return [
        Department.id.label("department_id"),
        Department.code.label("department_code"),
        Department.name.label("department_name"),
    ]


def _verified_at(
    reference_type: VerificationReferenceType,
    entity_type: EntityType,
    entity_id: ColumnElement[uuid.UUID],
    audit_action: str,
    audit_status: str,
) -> ColumnElement[datetime]:
    """Latest supporting verification of a record: a decided VERIFIED Verification row, or an
    admin's audited status change to `audit_status`. NULL when there is none."""
    by_verification = (
        select(func.max(Verification.verified_at))
        .where(
            Verification.reference_type == reference_type,
            Verification.reference_id == entity_id,
            Verification.verification_status == VerificationStatus.VERIFIED,
        )
        .scalar_subquery()
    )
    by_audit = (
        select(func.max(AuditLog.created_at))
        .where(
            AuditLog.entity_type == entity_type,
            AuditLog.entity_id == entity_id,
            AuditLog.action == audit_action,
            AuditLog.actor_id.is_not(None),
            AuditLog.new_values["status"].astext == audit_status,
        )
        .scalar_subquery()
    )
    # GREATEST ignores NULLs in PostgreSQL.
    return func.greatest(by_verification, by_audit)


# ------------------------------------------------------------------------ record builders


def asset_records(
    session: Session,
    user: AuthenticatedUser,
    filters: EntityFilters,
    now: datetime,
    where: Sequence[ColumnElement[bool]] = (),
) -> list[dict[str, Any]]:
    statement = (
        select(
            Asset.id,
            Asset.asset_code,
            Asset.name,
            Asset.category,
            Asset.data_source,
            Asset.data_reliability,
            Asset.verification_status,
            Asset.last_verified_at,
            Asset.updated_at,
            func.ST_Y(Asset.location).label("latitude"),
            func.ST_X(Asset.location).label("longitude"),
            *_department_columns(),
        )
        .join(Department, Asset.department_id == Department.id)
        .where(asset_visibility(user), *where)
    )
    if filters.department is not None:
        statement = statement.where(Department.code == filters.department)
    if not filters.include_simulated:
        statement = statement.where(Asset.data_source != sources.SIMULATED)
    records = []
    for row in session.execute(statement):
        verified = row.verification_status == "VERIFIED"
        rel = reliability.classify(
            data_source=row.data_source,
            updated_at=row.updated_at,
            has_location=row.latitude is not None,
            verified_at=row.last_verified_at if verified else None,
            asset_verification=row.verification_status,
            max_age=reliability.ASSET_MAX_AGE,
            now=now,
        )
        records.append(
            {
                "entity_id": row.id,
                "entity_type": EntityType.INFRASTRUCTURE_ASSET,
                "reference": row.asset_code,
                "name": row.name,
                "category": row.category,
                "department": _department(row),
                # The asset register holds no operational status (in service, faulty...).
                "status": None,
                "is_active": True,
                "location": _location(row),
                "data_source": row.data_source,
                "verification_status": row.verification_status,
                "last_updated": row.updated_at,
                "reliability": rel.as_dict(),
                "source_reliability": row.data_reliability,
            }
        )
    return records


def incident_records(
    session: Session,
    user: AuthenticatedUser,
    filters: EntityFilters,
    now: datetime,
    where: Sequence[ColumnElement[bool]] = (),
) -> list[dict[str, Any]]:
    verified_at = _verified_at(
        VerificationReferenceType.INCIDENT,
        EntityType.INCIDENT,
        Incident.id,
        "INCIDENT_STATUS_CHANGED",
        IncidentStatus.VERIFIED,
    ).label("verified_at")
    statement = (
        select(
            Incident.id,
            Incident.incident_number,
            Incident.title,
            Incident.incident_type,
            Incident.status,
            Incident.severity,
            Incident.reported_by,
            Incident.updated_at,
            func.ST_Y(Incident.location).label("latitude"),
            func.ST_X(Incident.location).label("longitude"),
            verified_at,
            *_department_columns(),
        )
        .join(Department, Incident.department_id == Department.id)
        .where(
            scope_filter(
                user,
                department_column=Incident.department_id,
                owner_columns=[Incident.reported_by],
            ),
            *where,
        )
    )
    if filters.department is not None:
        statement = statement.where(Department.code == filters.department)
    records = []
    for row in session.execute(statement):
        source = sources.FIELD_REPORT if row.reported_by else sources.AUTOMATED_SOURCE
        active = row.status not in CLOSED_INCIDENT
        rejected = row.status == IncidentStatus.REJECTED
        rel = reliability.classify(
            data_source=source,
            updated_at=row.updated_at,
            has_location=row.latitude is not None,
            verified_at=None if rejected else row.verified_at,
            is_active=active,
            max_age=reliability.INCIDENT_MAX_AGE,
            now=now,
        )
        records.append(
            {
                "entity_id": row.id,
                "entity_type": EntityType.INCIDENT,
                "reference": row.incident_number,
                "name": row.title,
                "category": row.incident_type,
                "department": _department(row),
                "status": row.status,
                "is_active": active,
                "location": _location(row),
                "data_source": source,
                "verification_status": _verification_label(rejected, row.verified_at),
                "last_updated": row.updated_at,
                "reliability": rel.as_dict(),
                "severity": row.severity,
            }
        )
    return records


def planned_work_records(
    session: Session,
    user: AuthenticatedUser,
    filters: EntityFilters,
    now: datetime,
    where: Sequence[ColumnElement[bool]] = (),
) -> list[dict[str, Any]]:
    verified_at = _verified_at(
        VerificationReferenceType.PLANNED_WORK,
        EntityType.PLANNED_WORK,
        PlannedWork.id,
        "PLANNED_WORK_STATUS_CHANGED",
        PlannedWorkStatus.APPROVED,
    ).label("verified_at")
    statement = (
        select(
            PlannedWork.id,
            PlannedWork.work_number,
            PlannedWork.title,
            PlannedWork.work_type,
            PlannedWork.status,
            PlannedWork.planned_start,
            PlannedWork.planned_end,
            PlannedWork.updated_at,
            func.ST_Y(PlannedWork.location).label("latitude"),
            func.ST_X(PlannedWork.location).label("longitude"),
            verified_at,
            *_department_columns(),
        )
        .join(Department, PlannedWork.department_id == Department.id)
        .where(
            scope_filter(
                user,
                department_column=PlannedWork.department_id,
                owner_columns=[PlannedWork.submitted_by],
            ),
            *where,
        )
    )
    if filters.department is not None:
        statement = statement.where(Department.code == filters.department)
    records = []
    for row in session.execute(statement):
        active = row.status not in CLOSED_WORK
        rejected = row.status == PlannedWorkStatus.REJECTED
        rel = reliability.classify(
            data_source=sources.DEPARTMENT_SUBMISSION,
            updated_at=row.updated_at,
            has_location=row.latitude is not None,
            verified_at=None if rejected else row.verified_at,
            is_active=active,
            max_age=reliability.PLANNED_WORK_MAX_AGE,
            past_schedule=active and row.planned_end < now,
            now=now,
        )
        records.append(
            {
                "entity_id": row.id,
                "entity_type": EntityType.PLANNED_WORK,
                "reference": row.work_number,
                "name": row.title,
                "category": row.work_type,
                "department": _department(row),
                "status": row.status,
                "is_active": active,
                "location": _location(row),
                "data_source": sources.DEPARTMENT_SUBMISSION,
                "verification_status": _verification_label(rejected, row.verified_at),
                "last_updated": row.updated_at,
                "reliability": rel.as_dict(),
                "planned_start": row.planned_start,
                "planned_end": row.planned_end,
            }
        )
    return records


def _verification_label(rejected: bool, verified_at: datetime | None) -> str:
    if rejected:
        return "REJECTED"
    return "VERIFIED" if verified_at is not None else "UNVERIFIED"


_BUILDERS = {
    EntityType.INFRASTRUCTURE_ASSET: asset_records,
    EntityType.INCIDENT: incident_records,
    EntityType.PLANNED_WORK: planned_work_records,
}


def records_for(
    session: Session,
    user: AuthenticatedUser,
    entity_type: EntityType,
    where: Sequence[ColumnElement[bool]],
    *,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Shared-state records of one type matching `where`, within the user's visibility."""
    return _BUILDERS[entity_type](session, user, EntityFilters(), now or datetime.now(UTC), where)


def entities(
    session: Session,
    user: AuthenticatedUser,
    filters: EntityFilters | None = None,
    *,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Every visible record matching `filters`, most recently updated first."""
    filters = filters or EntityFilters()
    now = now or datetime.now(UTC)
    records: list[dict[str, Any]] = []
    for entity_type in filters.entity_types:
        records += _BUILDERS[entity_type](session, user, filters, now)
    if filters.reliability is not None:
        records = [r for r in records if r["reliability"]["status"] == filters.reliability]
    if filters.active_only:
        records = [r for r in records if r["is_active"]]
    records.sort(key=lambda r: (r["last_updated"], str(r["entity_id"])), reverse=True)
    return records


def entity_page(
    session: Session,
    user: AuthenticatedUser,
    filters: EntityFilters,
    *,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    records = entities(session, user, filters)
    return records[offset : offset + limit], len(records)


# ------------------------------------------------------------------------------- overview


def _counts(records: list[dict[str, Any]], key: str) -> dict[str, int]:
    return dict(sorted(Counter(str(r[key]) for r in records).items()))


def _reliability_counts(records: list[dict[str, Any]]) -> dict[str, int]:
    counts = Counter(r["reliability"]["status"] for r in records)
    return {status.value: counts.get(status, 0) for status in ReliabilityStatus}


def overview(session: Session, user: AuthenticatedUser) -> dict[str, Any]:
    now = datetime.now(UTC)
    records = entities(session, user, now=now)
    by_type = {t: [r for r in records if r["entity_type"] == t] for t in ENTITY_TYPES}
    incidents = by_type[EntityType.INCIDENT]
    works = by_type[EntityType.PLANNED_WORK]
    assets = by_type[EntityType.INFRASTRUCTURE_ASSET]

    departments = session.execute(
        select(Department.id, Department.code, Department.name).order_by(Department.code)
    ).all()
    summaries = []
    for department in departments:
        own = [r for r in records if r["department"]["id"] == department.id]

        def of(kind: EntityType, rows: list[dict[str, Any]] = own) -> list[dict[str, Any]]:
            return [r for r in rows if r["entity_type"] == kind]

        summaries.append(
            {
                "department": {
                    "id": department.id,
                    "code": department.code,
                    "name": department.name,
                },
                "incidents": {
                    "total": len(of(EntityType.INCIDENT)),
                    "active": sum(r["is_active"] for r in of(EntityType.INCIDENT)),
                },
                "planned_work": {
                    "total": len(of(EntityType.PLANNED_WORK)),
                    "active": sum(r["is_active"] for r in of(EntityType.PLANNED_WORK)),
                },
                "infrastructure_assets": len(of(EntityType.INFRASTRUCTURE_ASSET)),
                "reliability": _reliability_counts(own),
            }
        )

    return {
        "generated_at": now,
        "scope": user.scope,
        "incidents": {
            "total": len(incidents),
            "active": sum(r["is_active"] for r in incidents),
            "by_status": _counts(incidents, "status"),
        },
        "planned_work": {
            "total": len(works),
            "active": sum(r["is_active"] for r in works),
            "by_status": _counts(works, "status"),
        },
        "infrastructure": {
            "total": len(assets),
            "by_category": _counts(assets, "category"),
            "by_data_source": _counts(assets, "data_source"),
            "simulated": sum(r["reliability"]["simulated"] for r in assets),
        },
        "departments": summaries,
        "reliability": {
            "overall": _reliability_counts(records),
            "by_entity_type": {t.value: _reliability_counts(by_type[t]) for t in ENTITY_TYPES},
        },
        "notes": [
            "Counts include only records you are allowed to see.",
            "SIMULATED records are synthetic sample data, not real infrastructure.",
            "Reliability is a category with reasons, not a measured accuracy.",
        ],
    }
