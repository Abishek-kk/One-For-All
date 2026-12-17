"""Cross-department impact coordination: run, store and read (used by the central agent).

    incident -> first-order search (impact_service: PostGIS nearby assets, assets inside the
                drawn area, important places; dependency graph)            existing, reused
             -> cascade (declared dependency chains, cross-department rules)  existing, reused
             -> cross_department.build: findings in four classes, the four departments'
                relevance, critical facilities, data basis                   deterministic
             -> ImpactCoordination + one ImpactFinding per finding, audited  PostgreSQL

No AI is involved and nothing is executed. Visibility follows the incident analyses: a result
is stored with the caller's visibility (CITY or DEPARTMENT:<id>), and department staff never
read one built from records outside their access.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import NotFoundError
from app.core.security import AccessScope, AuthenticatedUser, Permission, ensure_record_access
from app.gis.dependencies import Dependency
from app.intelligence import cascade, cross_department
from app.intelligence.classification import classify
from app.intelligence.service import visibility_of
from app.models import AuditLog, ImpactCoordination, ImpactFinding, Incident, InfrastructureAsset
from app.models.enums import (
    DepartmentCode,
    EntityType,
    ImpactFindingClass,
    ImpactUnknownReason,
    RelationshipBasis,
)
from app.schemas.impact_coordination import CoordinationOut, CoordinationResult
from app.services import impact_service, incident_service, urban_state

ANALYSED = "CROSS_DEPARTMENT_IMPACTS_ANALYSED"
F = ImpactFindingClass
# Finding fields kept in the `detail` column (the rest have columns of their own).
DETAIL_FIELDS = (
    "subject",
    "related",
    "relationship",
    "cross_department",
    "sensitive_facility",
    "supporting_finding_ids",
    "verification_action",
)


# ------------------------------------------------------------------------------------- run


def analyse(
    session: Session,
    user: AuthenticatedUser,
    incident: Incident,
    *,
    dependencies: Sequence[Dependency],
    coverage: dict[str, dict[str, int]],
    radius_m: float,
    place_radius_m: float,
    max_depth: int = cascade.DEFAULT_MAX_DEPTH,
) -> dict[str, Any]:
    """The validated analysis (not stored). Uses only records `user` may see."""
    first_order = impact_service.potential_impacts(
        session,
        user,
        incident.id,
        radius_m=radius_m,
        place_radius_m=place_radius_m,
        dependencies=dependencies,
    )
    record = first_order["incident"]
    report_text = " ".join(
        filter(None, [incident.title, incident.description, incident.location_description])
    )

    def lookup(codes: list[str]) -> list[dict[str, Any]]:
        return urban_state.records_for(
            session,
            user,
            EntityType.INFRASTRUCTURE_ASSET,
            [InfrastructureAsset.asset_code.in_(codes)],
        )

    cascade_result = cascade.analyse(
        cascade.CascadeInput(
            incident=record,
            classification=classify(
                incident_type=incident.incident_type,
                title=incident.title,
                description=incident.description,
                reported_department=incident.department.code,
            ),
            report_text=report_text,
            first_order=first_order,
            dependencies=dependencies,
            lookup_assets=lookup,
            max_depth=max_depth,
        )
    )
    result = cross_department.build(
        cross_department.CoordinationInput(
            # The shared-state record, completed from the row where a field is missing.
            incident={
                **record,
                "name": record.get("name") or incident.title,
                "category": record.get("category") or incident.incident_type,
            },
            first_order=first_order,
            cascade=cascade_result,
            dependencies=dependencies,
            coverage=coverage,
        )
    )
    return CoordinationResult.model_validate(result).model_dump(mode="json")


def coordinate(
    session: Session,
    user: AuthenticatedUser,
    incident_id: uuid.UUID,
    *,
    dependencies: Sequence[Dependency],
    coverage: dict[str, dict[str, int]],
    radius_m: float,
    place_radius_m: float,
    agent: dict[str, str],
    max_depth: int = cascade.DEFAULT_MAX_DEPTH,
    now: datetime | None = None,
) -> ImpactCoordination:
    """Analyse and store (SUBMISSION_REVIEW). Added to the session, not committed: the caller
    commits (alone, or together with the decision that cites it)."""
    incident = incident_service.get_visible(session, user, incident_id)  # 404 / 403
    ensure_record_access(user, Permission.SUBMISSION_REVIEW, department_id=incident.department_id)
    result = analyse(
        session,
        user,
        incident,
        dependencies=dependencies,
        coverage=coverage,
        radius_m=radius_m,
        place_radius_m=place_radius_m,
        max_depth=max_depth,
    )
    return store(session, user, incident.id, result, agent=agent, now=now or datetime.now(UTC))


def store(
    session: Session,
    user: AuthenticatedUser,
    incident_id: uuid.UUID,
    result: dict[str, Any],
    *,
    agent: dict[str, str],
    now: datetime,
) -> ImpactCoordination:
    counts = result["counts"]
    findings = [_finding_row(item, now) for item in result["findings"]]
    row = ImpactCoordination(
        id=uuid.uuid4(),
        incident_id=incident_id,
        requested_by=user.user_id,
        primary_department=DepartmentCode(result["primary_department"]),
        relevant_departments=[d["department"] for d in result["relevant_departments"]],
        verified_dependencies=counts["VERIFIED_DEPENDENCY"],
        spatial_proximities=counts["SPATIAL_PROXIMITY"],
        possible_impacts=counts["POSSIBLE_IMPACT"],
        unknowns=counts["UNKNOWN"],
        location_available=result["incident"]["location_available"],
        uses_simulated_data=result["data_basis"]["simulated_records"] > 0,
        result={**{k: v for k, v in result.items() if k != "findings"}, "agent": agent},
        rules_version=result["version"],
        visibility=visibility_of(user),
        created_at=now,
        findings=findings,
    )
    session.add(row)  # the findings follow (relationship cascade)
    session.add(
        AuditLog(
            actor_id=user.user_id,
            action=ANALYSED,
            entity_type=EntityType.INCIDENT,
            entity_id=incident_id,
            new_values={
                "coordination_id": str(row.id),
                "relevant_departments": row.relevant_departments,
                **{str(k): v for k, v in counts.items()},
                "uses_simulated_data": row.uses_simulated_data,
                "executed": False,
            },
        )
    )
    return row


def _finding_row(item: dict[str, Any], now: datetime) -> ImpactFinding:
    subject, related = item["subject"], item["related"]
    relationship = item["relationship"] or {}
    return ImpactFinding(
        id=uuid.uuid4(),
        finding_code=item["finding_id"],
        finding_class=F(item["finding_class"]),
        department=_maybe(DepartmentCode, item["department"]),
        departments=item["departments"],
        unknown_reason=_maybe(ImpactUnknownReason, item["unknown_reason"]),
        support_level=item["support_level"],
        entity_type=subject["entity_type"] if subject else None,
        entity_id=uuid.UUID(subject["entity_id"]) if subject else None,
        entity_reference=subject["reference"] if subject else None,
        related_entity_id=uuid.UUID(related["entity_id"]) if related else None,
        related_reference=related["reference"] if related else None,
        relationship_basis=_maybe(RelationshipBasis, relationship.get("basis")),
        distance_m=relationship.get("distance_meters"),
        connection_established=item["connection_established"],
        data_basis=item["data_basis"],
        critical_facility=item["critical_facility"],
        statement=item["statement"],
        evidence=item["evidence"],
        detail={key: item[key] for key in DETAIL_FIELDS},
        created_at=now,
    )


def _maybe[E](enum: type[E], value: Any) -> E | None:
    return None if value is None else enum(value)  # type: ignore[call-arg]


# ------------------------------------------------------------------------------------ read


def finding_out(row: ImpactFinding) -> dict[str, Any]:
    return {
        "finding_id": row.finding_code,
        "finding_class": row.finding_class,
        "department": row.department,
        "departments": row.departments,
        "statement": row.statement,
        "connection_established": row.connection_established,
        "support_level": row.support_level,
        "unknown_reason": row.unknown_reason,
        "data_basis": row.data_basis,
        "critical_facility": row.critical_facility,
        "evidence": row.evidence,
        **row.detail,
    }


def response(
    row: ImpactCoordination,
    *,
    finding_class: ImpactFindingClass | None = None,
    department: DepartmentCode | None = None,
) -> CoordinationOut:
    findings = [finding_out(f) for f in sorted(row.findings, key=lambda f: f.finding_code)]
    if finding_class is not None:
        findings = [f for f in findings if f["finding_class"] == finding_class]
    if department is not None:
        findings = [f for f in findings if department in f["departments"]]
    return CoordinationOut.model_validate(
        {
            **row.result,
            "findings": findings,
            "findings_filtered": finding_class is not None or department is not None,
            "coordination_id": row.id,
            "incident_id": row.incident_id,
            "requested_by": row.requested_by,
            "created_at": row.created_at,
        }
    )


def summary(row: ImpactCoordination) -> dict[str, Any]:
    return {
        "coordination_id": row.id,
        "incident_id": row.incident_id,
        "incident_reference": row.result["incident"]["reference"],
        "primary_department": row.primary_department,
        "relevant_departments": row.relevant_departments,
        "counts": row.result["counts"],
        "location_available": row.location_available,
        "uses_simulated_data": row.uses_simulated_data,
        "summary": row.result["summary"],
        "created_at": row.created_at,
    }


def decision_block(row: ImpactCoordination) -> dict[str, Any]:
    """What an incident decision of the central agent carries from the coordination."""
    findings = sorted(row.findings, key=lambda f: f.finding_code)
    return {
        "coordination_id": row.id,
        "summary": row.result["summary"],
        "relevant_departments": row.result["relevant_departments"],
        "counts": row.result["counts"],
        "verified_dependencies": [
            f.statement for f in findings if f.finding_class is F.VERIFIED_DEPENDENCY
        ],
        "critical_facilities": [
            f.statement for f in findings if f.critical_facility or f.detail["sensitive_facility"]
        ],
        "unknowns": [f.statement for f in findings if f.finding_class is F.UNKNOWN],
    }


def _visible(user: AuthenticatedUser) -> Any:
    if user.scope is AccessScope.CITY:
        return None
    return ImpactCoordination.visibility == visibility_of(user)


def _with_findings(statement: Select[Any]) -> Select[Any]:
    return statement.options(selectinload(ImpactCoordination.findings))


def get(
    session: Session, user: AuthenticatedUser, coordination_id: uuid.UUID
) -> ImpactCoordination:
    row = session.scalars(
        _with_findings(select(ImpactCoordination).where(ImpactCoordination.id == coordination_id))
    ).one_or_none()
    if row is None:
        raise NotFoundError("Cross-department impact analysis not found.")
    incident = session.get(Incident, row.incident_id)
    assert incident is not None  # noqa: S101 (foreign key)
    ensure_record_access(user, Permission.SUBMISSION_REVIEW, department_id=incident.department_id)
    if user.scope is not AccessScope.CITY and row.visibility != visibility_of(user):
        # Built from data outside the caller's visibility: do not reveal it.
        raise NotFoundError("Cross-department impact analysis not found.")
    return row


def _incident_filters(
    session: Session, user: AuthenticatedUser, incident_id: uuid.UUID
) -> list[Any]:
    incident = incident_service.get_visible(session, user, incident_id)
    ensure_record_access(user, Permission.SUBMISSION_REVIEW, department_id=incident.department_id)
    filters = [ImpactCoordination.incident_id == incident.id]
    if (clause := _visible(user)) is not None:
        filters.append(clause)
    return filters


def latest(session: Session, user: AuthenticatedUser, incident_id: uuid.UUID) -> ImpactCoordination:
    filters = _incident_filters(session, user, incident_id)
    row = session.scalars(
        _with_findings(
            select(ImpactCoordination)
            .where(*filters)
            .order_by(ImpactCoordination.created_at.desc(), ImpactCoordination.id)
            .limit(1)
        )
    ).first()
    if row is None:
        raise NotFoundError(
            "No cross-department impact analysis of this incident is visible to you yet."
        )
    return row


def history(
    session: Session,
    user: AuthenticatedUser,
    incident_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
) -> tuple[list[ImpactCoordination], int]:
    filters = _incident_filters(session, user, incident_id)
    return _page(session, filters, limit=limit, offset=offset)


def listing(
    session: Session,
    user: AuthenticatedUser,
    *,
    department: DepartmentCode | None,
    latest_only: bool,
    limit: int,
    offset: int,
) -> tuple[list[ImpactCoordination], int]:
    """Stored analyses within the caller's visibility and scope, newest first. `department`:
    only those where it is the primary department or potentially relevant. `latest_only`:
    the newest analysis of each incident."""
    filters: list[Any] = []
    if (clause := _visible(user)) is not None:
        # Department staff: what was built within their visibility (their department's
        # incidents, the only ones they may analyse).
        filters.append(clause)
    if department is not None:
        filters.append(
            (ImpactCoordination.primary_department == department)
            | ImpactCoordination.relevant_departments.contains([department.value])
        )
    if latest_only:
        newest = (
            select(
                ImpactCoordination.id,
                func.row_number()
                .over(
                    partition_by=ImpactCoordination.incident_id,
                    order_by=(ImpactCoordination.created_at.desc(), ImpactCoordination.id),
                )
                .label("position"),
            )
            .where(*filters)
            .subquery()
        )
        filters = [ImpactCoordination.id.in_(select(newest.c.id).where(newest.c.position == 1))]
    return _page(session, filters, limit=limit, offset=offset)


def _page(
    session: Session, filters: list[Any], *, limit: int, offset: int
) -> tuple[list[ImpactCoordination], int]:
    total = session.scalar(select(func.count()).select_from(ImpactCoordination).where(*filters))
    rows = session.scalars(
        select(ImpactCoordination)
        .where(*filters)
        .order_by(ImpactCoordination.created_at.desc(), ImpactCoordination.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return list(rows), total or 0
