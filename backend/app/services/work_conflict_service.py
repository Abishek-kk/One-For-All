"""Planned-work conflict detection: find, store and manage conflicts between planned works.

Detection reads every scheduled or ongoing planned work (status not closed; schedule not yet
passed, or still IN_PROGRESS), compares them with PostGIS (one self-join: distance, drawn zones
intersecting, GPS points inside zones), associates each work with infrastructure through the
existing dependency graph (`dependency_graph.entity_graph`: assets near the work or inside its
zone; asset codes named in the work's record) and links those assets through declared
dependencies (`dependency_graph.build_graph`). The rules in app.intelligence.conflict_rules
decide; this module stores one row per pair and keeps it current.

It always runs city-wide as Urban ATC itself, so the stored result does not depend on who ran
it; a run for one work stores only that work's conflicts. Reading and managing a conflict needs
access to both works (central administrators: all; department administrators: conflicts
between their own department's works). Infrastructure of other departments that the reader may
not see is redacted from the grounds. Nothing changes a planned work.
"""

import uuid
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from itertools import combinations
from typing import Any

from fastapi.encoders import jsonable_encoder
from geoalchemy2 import Geography
from sqlalchemy import and_, case, cast, func, or_, select, true, tuple_
from sqlalchemy.orm import Session, aliased

from app.core.exceptions import NotFoundError, PermissionDeniedError, UnprocessableError
from app.core.security import (
    AccessScope,
    AuthenticatedUser,
    Permission,
    ensure_permissions,
    ensure_record_access,
    scope_filter,
)
from app.gis import sources
from app.gis.dependencies import Dependency
from app.intelligence import conflict_rules
from app.intelligence.conflict_rules import (
    DECLARED,
    INSIDE_ZONE,
    NEAR,
    PROXIMITY_NOTE,
    AssetLink,
    ConflictSettings,
    DependencyLink,
    PairGeometry,
    WorkFacts,
)
from app.intelligence.decision_rules import department_name
from app.intelligence.service import AUTOMATED_ANALYSIS_ID
from app.models import Department, InfrastructureAsset, PlannedWork
from app.models.enums import (
    ConflictCertainty,
    ConflictEventType,
    ConflictResolution,
    ConflictStatus,
    ConflictType,
    DepartmentCode,
    EntityType,
    RelationshipBasis,
    RelationshipType,
    RoleCode,
    Severity,
)
from app.models.types import SRID
from app.models.work_conflict import PlannedWorkConflict, WorkConflictEvent
from app.services import dependency_graph, reports, urban_state

C = PlannedWorkConflict
S = ConflictStatus
E = ConflictEventType
_GEOGRAPHY = Geography(srid=SRID)
# Serialises detection runs (pg_advisory_xact_lock key: "PWCONF").
LOCK_KEY = 0x5057434F4E46
SETTLED = {S.ACKNOWLEDGED, S.RESOLVED, S.DISMISSED}
ACTIVE_STATUSES = {S.OPEN, S.ACKNOWLEDGED}

TRANSITIONS: dict[ConflictStatus, frozenset[ConflictStatus]] = {
    S.OPEN: frozenset({S.ACKNOWLEDGED, S.RESOLVED, S.DISMISSED}),
    S.ACKNOWLEDGED: frozenset({S.RESOLVED, S.DISMISSED}),
    S.RESOLVED: frozenset({S.OPEN}),
    S.DISMISSED: frozenset({S.OPEN}),
    # Only detection reopens a cleared conflict (when it is found again).
    S.CLEARED: frozenset(),
}
EVENT_FOR = {
    S.ACKNOWLEDGED: E.ACKNOWLEDGED,
    S.RESOLVED: E.RESOLVED,
    S.DISMISSED: E.DISMISSED,
    S.OPEN: E.REOPENED,
}

# Urban ATC itself: sees every work and asset, so stored conflicts are the same whoever runs
# detection. Never written to the database as an actor.
SYSTEM = AuthenticatedUser(
    user_id=AUTOMATED_ANALYSIS_ID,
    full_name="Urban ATC conflict detection",
    email="conflict-detection@urban-atc.invalid",
    role=RoleCode.CENTRAL_ADMIN,
    role_name="Automatic conflict detection",
    department_id=None,
    department_code=None,
    department_name=None,
    is_active=True,
)

NOTES = [
    "CONFIRMED: the recorded schedules overlap and a location, road or infrastructure ground "
    "rests on recorded data (intersecting drawn zones, a GPS point inside a drawn zone, an "
    "asset code named by both works, or a CONFIRMED dependency between real assets with the "
    "matching interruption declared). Everything else is POTENTIAL and needs checking.",
    PROXIMITY_NOTE,
    "Only declared dependencies (dependency configuration) link assets; simulated and ASSUMED "
    "dependencies never confirm a conflict.",
    "Service-area boundaries are not held, so SERVICE_AREA grounds are always POTENTIAL.",
    "Scheduling alternatives are recommendations: nothing is changed or executed.",
]


@dataclass(slots=True)
class Detection:
    scope: str
    work_id: uuid.UUID | None
    detected_at: datetime
    activities_checked: int
    pairs_compared: int
    without_location: list[str]
    schedule_passed: list[str]
    counts: Counter[str] = field(default_factory=Counter)
    rows: list[PlannedWorkConflict] = field(default_factory=list)


# ------------------------------------------------------------------------- reading data


def load_activities(session: Session, now: datetime) -> tuple[list[WorkFacts], list[WorkFacts]]:
    """Scheduled and ongoing planned works, and those whose schedule passed without starting."""
    rows = session.execute(
        select(
            PlannedWork.id,
            PlannedWork.work_number,
            PlannedWork.title,
            PlannedWork.description,
            PlannedWork.work_type,
            PlannedWork.location_description,
            PlannedWork.notes,
            PlannedWork.status,
            PlannedWork.planned_start,
            PlannedWork.planned_end,
            PlannedWork.coordination_requirements,
            PlannedWork.department_id,
            PlannedWork.submitted_by,
            Department.code.label("department_code"),
            PlannedWork.location.is_not(None).label("has_point"),
            PlannedWork.geometry.is_not(None).label("has_zone"),
            func.ST_Y(PlannedWork.location).label("latitude"),
            func.ST_X(PlannedWork.location).label("longitude"),
        )
        .join(Department, PlannedWork.department_id == Department.id)
        .where(PlannedWork.status.not_in(urban_state.CLOSED_WORK))
        .order_by(PlannedWork.work_number)
    )
    active, passed = [], []
    for row in rows:
        named = " ".join(
            filter(None, [row.title, row.description, row.location_description, row.notes])
        )
        work = WorkFacts(
            id=row.id,
            reference=row.work_number,
            title=row.title,
            text=" ".join(filter(None, [row.title, row.description, row.work_type])),
            work_type=row.work_type,
            department=str(row.department_code),
            status=row.status,
            start=row.planned_start,
            end=row.planned_end,
            requirements=frozenset(str(r) for r in row.coordination_requirements or ()),
            has_point=bool(row.has_point),
            has_zone=bool(row.has_zone),
            location=None
            if row.latitude is None
            else {"latitude": row.latitude, "longitude": row.longitude},
            department_id=row.department_id,
            submitted_by=row.submitted_by,
            asset_codes=frozenset(conflict_rules.declared_codes(named)),
        )
        (active if conflict_rules.is_active(work, now) else passed).append(work)
    return active, passed


def pair_geometries(
    session: Session,
    ids: Sequence[uuid.UUID],
    *,
    radius_m: float | None = None,
    pairs: Iterable[tuple[uuid.UUID, uuid.UUID]] | None = None,
) -> dict[tuple[uuid.UUID, uuid.UUID], PairGeometry]:
    """PostGIS measurements for pairs of works (a.id < b.id): within `radius_m` of each other,
    or exactly the `pairs` given. Works without a zone or GPS point have none."""
    if len(ids) < 2:
        return {}
    a, b = aliased(PlannedWork), aliased(PlannedWork)
    geom_a = func.coalesce(a.geometry, a.location)
    geom_b = func.coalesce(b.geometry, b.location)
    geog_a, geog_b = cast(geom_a, _GEOGRAPHY), cast(geom_b, _GEOGRAPHY)
    statement = (
        select(
            a.id.label("a_id"),
            b.id.label("b_id"),
            func.ST_Distance(geog_a, geog_b).label("distance_m"),
            case(
                (
                    and_(a.geometry.is_not(None), b.geometry.is_not(None)),
                    func.ST_Intersects(a.geometry, b.geometry),
                )
            ).label("zones_intersect"),
            case(
                (
                    and_(a.location.is_not(None), b.geometry.is_not(None)),
                    func.ST_Intersects(a.location, b.geometry),
                )
            ).label("a_in_b"),
            case(
                (
                    and_(b.location.is_not(None), a.geometry.is_not(None)),
                    func.ST_Intersects(b.location, a.geometry),
                )
            ).label("b_in_a"),
        )
        .select_from(a)
        .join(b, a.id < b.id)
        .where(a.id.in_(ids), b.id.in_(ids), geom_a.is_not(None), geom_b.is_not(None))
    )
    if pairs is not None:
        statement = statement.where(tuple_(a.id, b.id).in_(list(pairs)))
    else:
        statement = statement.where(func.ST_DWithin(geog_a, geog_b, radius_m))
    return {
        (row.a_id, row.b_id): PairGeometry(
            row.distance_m, row.zones_intersect, row.a_in_b, row.b_in_a
        )
        for row in session.execute(statement)
    }


def _link(record: dict[str, Any], association: str, distance: float | None) -> AssetLink:
    return AssetLink(
        asset_id=record["entity_id"],
        reference=record["reference"],
        name=record["name"],
        category=str(record["category"]),
        department=str(record["department"]["code"]),
        data_source=record["data_source"],
        association=association,
        distance_m=distance,
    )


def asset_links(
    session: Session,
    works: Sequence[WorkFacts],
    dependencies: Sequence[Dependency],
    settings: ConflictSettings,
) -> tuple[dict[uuid.UUID, list[AssetLink]], list[DependencyLink]]:
    """Assets associated with each work, and the declared dependencies between them."""
    links: dict[uuid.UUID, dict[uuid.UUID, AssetLink]] = defaultdict(dict)
    records: dict[uuid.UUID, dict[str, Any]] = {}
    for work in works:
        if not work.has_point:  # entity_graph measures from the work's GPS point or zone
            continue
        result = dependency_graph.entity_graph(
            session, SYSTEM, work.id, radius_m=settings.asset_radius_m, dependencies=()
        )
        for _, target, data in result.graph.out_edges(work.id, data=True):
            if data["relationship_type"] != RelationshipType.SPATIAL_PROXIMITY:
                continue
            records[target] = result.graph.nodes[target]
            inside = work.has_zone and data["distance_m"] == 0
            links[work.id][target] = _link(
                records[target], INSIDE_ZONE if inside else NEAR, data["distance_m"]
            )
    wanted = sorted(set().union(*(w.asset_codes for w in works))) if works else []
    if wanted:
        by_code = {
            r["reference"]: r
            for r in urban_state.records_for(
                session,
                SYSTEM,
                EntityType.INFRASTRUCTURE_ASSET,
                [InfrastructureAsset.asset_code.in_(wanted)],
            )
        }
        for work in works:
            for code in sorted(work.asset_codes):
                record = by_code.get(code)
                if record is None:
                    continue
                records[record["entity_id"]] = record
                near = links[work.id].get(record["entity_id"])
                links[work.id][record["entity_id"]] = _link(
                    record, DECLARED, near.distance_m if near else None
                )
    declared = declared_links(records.values(), dependencies)
    return {work_id: list(found.values()) for work_id, found in links.items()}, declared


def declared_links(
    records: Iterable[dict[str, Any]], dependencies: Sequence[Dependency]
) -> list[DependencyLink]:
    """Declared dependencies between the given assets, with the basis the dependency graph
    gives them (CONFIRMED only with evidence between non-simulated assets)."""
    graph = dependency_graph.build_graph(records, dependencies=dependencies)
    return [
        DependencyLink(
            dependent_id=source,
            supplier_id=target,
            dependency_type=data["dependency_type"],
            basis=RelationshipBasis(data["basis"]),
            evidence=data["evidence"],
        )
        for source, target, data in graph.edges(data=True)
        if data["relationship_type"] == RelationshipType.DEPENDS_ON
    ]


def infrastructure_pairs(
    links: dict[uuid.UUID, list[AssetLink]], declared: Iterable[DependencyLink]
) -> set[tuple[uuid.UUID, uuid.UUID]]:
    """Works sharing an asset, or associated with two assets linked by a dependency (these may
    be beyond the comparison radius)."""
    by_asset: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for work_id, found in links.items():
        for link in found:
            by_asset[link.asset_id].add(work_id)
    pairs = {pair for works in by_asset.values() for pair in combinations(sorted(works), 2)}
    for dep in declared:
        for x in by_asset.get(dep.dependent_id, ()):
            for y in by_asset.get(dep.supplier_id, ()):
                if x != y:
                    pairs.add((min(x, y), max(x, y)))
    return pairs


# ---------------------------------------------------------------------------- detection


def detect(
    session: Session,
    user: AuthenticatedUser,
    *,
    dependencies: Sequence[Dependency],
    work_id: uuid.UUID | None = None,
    settings: ConflictSettings = conflict_rules.DEFAULT_SETTINGS,
    now: datetime | None = None,
) -> Detection:
    """Run detection city-wide (central administrators) or for one work in the caller's
    scope, store the result and return it."""
    ensure_permissions(user, Permission.SUBMISSION_REVIEW)
    if work_id is None:
        if user.scope is not AccessScope.CITY:
            raise PermissionDeniedError(
                "City-wide conflict detection is for central administrators; pass work_id "
                "to check one of your department's works."
            )
    else:
        work = session.get(PlannedWork, work_id)
        if work is None:
            raise NotFoundError("Planned work not found.")
        ensure_record_access(user, Permission.SUBMISSION_REVIEW, department_id=work.department_id)
    return run(
        session,
        dependencies=dependencies,
        work_id=work_id,
        actor_id=user.user_id,
        settings=settings,
        now=now,
    )


def run(
    session: Session,
    *,
    dependencies: Sequence[Dependency],
    work_id: uuid.UUID | None = None,
    actor_id: uuid.UUID | None = None,
    settings: ConflictSettings = conflict_rules.DEFAULT_SETTINGS,
    now: datetime | None = None,
) -> Detection:
    session.execute(select(func.pg_advisory_xact_lock(LOCK_KEY)))
    now = now or datetime.now(UTC)
    works, passed = load_activities(session, now)
    by_id = {w.id: w for w in works}
    ids = sorted(by_id)
    geometries = pair_geometries(session, ids, radius_m=settings.candidate_radius_m)
    links, declared = asset_links(session, works, dependencies, settings)
    pairs = set(geometries) | infrastructure_pairs(links, declared)
    extra = sorted(p for p in pairs if p not in geometries)
    if extra:
        geometries.update(pair_geometries(session, ids, pairs=extra))

    # Spatial grounds of every pair (also for alternatives: which works a slot must avoid).
    shared: dict[tuple[uuid.UUID, uuid.UUID], list[conflict_rules.Ground]] = {}
    related: dict[uuid.UUID, list[WorkFacts]] = defaultdict(list)
    for x, y in sorted(pairs):
        grounds = conflict_rules.spatial_grounds(
            by_id[x],
            by_id[y],
            geometries.get((x, y), PairGeometry()),
            links.get(x, []),
            links.get(y, []),
            declared,
            settings,
        )
        if grounds:
            shared[(x, y)] = grounds
            related[x].append(by_id[y])
            related[y].append(by_id[x])

    found: dict[tuple[uuid.UUID, uuid.UUID], dict[str, Any]] = {}
    for pair, grounds in shared.items():
        if work_id is not None and work_id not in pair:
            continue
        conflict = conflict_rules.evaluate(
            by_id[pair[0]],
            by_id[pair[1]],
            geometries.get(pair, PairGeometry()),
            grounds,
            now,
            settings,
        )
        if conflict is not None:
            options, note = conflict_rules.alternatives(conflict, related, now, settings)
            conflict["alternatives"], conflict["alternatives_note"] = options, note
            found[pair] = conflict

    detection = Detection(
        scope="CITY" if work_id is None else "WORK",
        work_id=work_id,
        detected_at=now,
        activities_checked=len(works),
        pairs_compared=len(pairs),
        without_location=[w.reference for w in works if w.location is None and not w.has_zone],
        schedule_passed=[w.reference for w in passed],
    )
    _store(session, detection, found, actor_id=actor_id, active=by_id)
    session.commit()
    return detection


def _snapshot(work: WorkFacts, now: datetime) -> dict[str, Any]:
    return {
        "id": work.id,
        "reference": work.reference,
        "title": work.title,
        "department": work.department,
        "department_id": work.department_id,
        "status": work.status,
        "planned_start": work.start,
        "planned_end": work.end,
        "end_known": conflict_rules.end_known(work, now),
        "work_type": work.work_type,
        "coordination_requirements": sorted(work.requirements),
        "location": work.location,
        "has_zone": work.has_zone,
        "movable": conflict_rules.movable(work, now),
    }


def row_values(conflict: dict[str, Any], now: datetime) -> dict[str, Any]:
    time = conflict["time"]
    overlap = time["relation"] == "OVERLAP"
    detail = {
        "works": [_snapshot(conflict["work_a"], now), _snapshot(conflict["work_b"], now)],
        "time": time,
        "grounds": conflict["grounds"],
        "severity_points": conflict["severity_points"],
        "summary": conflict["summary"],
        "alternatives": conflict["alternatives"],
        "alternatives_note": conflict["alternatives_note"],
    }
    return {
        "certainty": conflict["certainty"],
        "severity": conflict["severity"],
        "conflict_types": conflict["conflict_types"],
        "confirmed_types": conflict["confirmed_types"],
        "cross_department": conflict["cross_department"],
        "uses_simulated_data": conflict["uses_simulated_data"],
        "overlap_start": time["start"] if overlap else None,
        "overlap_end": time["end"] if overlap else None,
        "distance_m": conflict["distance_m"],
        "fingerprint": conflict_rules.fingerprint(conflict),
        "detail": jsonable_encoder(detail),
        "rules_version": conflict_rules.VERSION,
        "last_detected_at": now,
    }


def _event(
    session: Session,
    row: PlannedWorkConflict,
    event_type: ConflictEventType,
    from_status: ConflictStatus | None,
    actor_id: uuid.UUID | None,
    note: str | None = None,
    **detail: Any,
) -> None:
    session.add(
        WorkConflictEvent(
            conflict_id=row.id,
            event_type=event_type,
            from_status=from_status,
            to_status=row.status,
            actor_id=actor_id,
            note=note,
            detail=jsonable_encoder(
                {
                    "certainty": row.certainty,
                    "severity": row.severity,
                    "conflict_types": row.conflict_types,
                    **detail,
                }
            ),
        )
    )


def reconcile(
    status: ConflictStatus, changed: bool
) -> tuple[ConflictStatus, ConflictEventType | None]:
    """What a new detection of an existing conflict does to its status: a cleared conflict
    found again, or a settled one whose material facts changed, is reopened."""
    if status == S.CLEARED or (changed and status in SETTLED):
        return S.OPEN, E.REOPENED
    return status, E.UPDATED if changed else None


def _clear_reason(session: Session, row: PlannedWorkConflict, active: dict) -> str:
    for work_id in (row.work_a_id, row.work_b_id):
        if work_id not in active:
            work = session.get(PlannedWork, work_id)
            if work is None:
                continue
            if work.status in urban_state.CLOSED_WORK:
                return f"{work.work_number} is now {work.status}."
            return f"The schedule of {work.work_number} has passed and it has not started."
    return (
        "No longer detected: the schedules, locations or requirements no longer meet the "
        "conflict rules."
    )


def _store(
    session: Session,
    detection: Detection,
    found: dict[tuple[uuid.UUID, uuid.UUID], dict[str, Any]],
    *,
    actor_id: uuid.UUID | None,
    active: dict[uuid.UUID, WorkFacts],
) -> None:
    now = detection.detected_at
    statement = select(C).with_for_update()
    if detection.work_id is not None:
        statement = statement.where(
            or_(C.work_a_id == detection.work_id, C.work_b_id == detection.work_id)
        )
    existing = {(row.work_a_id, row.work_b_id): row for row in session.scalars(statement)}
    counts = detection.counts
    for pair, conflict in found.items():
        values = row_values(conflict, now)
        row = existing.get(pair)
        if row is None:
            row = C(
                work_a_id=pair[0],
                work_b_id=pair[1],
                status=S.OPEN,
                first_detected_at=now,
                detection_count=1,
                **values,
            )
            session.add(row)
            session.flush()
            _event(session, row, E.DETECTED, None, actor_id)
            counts["new"] += 1
        else:
            old = row.status
            changed = row.fingerprint != values["fingerprint"]
            for key, value in values.items():
                setattr(row, key, value)
            row.detection_count += 1
            new_status, event = reconcile(old, changed)
            if new_status != old:
                reason = (
                    "Detected again after it was cleared."
                    if old == S.CLEARED
                    else f"Reopened: the conflict changed since it was {old.lower()}."
                )
                row.status, row.resolution, row.chosen_alternative = new_status, None, None
                row.status_changed_at, row.status_changed_by = now, None
                row.status_note = reason
                _event(session, row, E.REOPENED, old, actor_id, reason)
                counts["reopened"] += 1
            elif event is not None:
                _event(session, row, event, old, actor_id)
                counts["updated"] += 1
            else:
                counts["unchanged"] += 1
        detection.rows.append(row)
    for pair, row in existing.items():
        if pair in found or row.status not in ACTIVE_STATUSES:
            continue
        old = row.status
        reason = _clear_reason(session, row, active)
        row.status, row.status_changed_at, row.status_changed_by = S.CLEARED, now, None
        row.status_note = reason
        _event(session, row, E.CLEARED, old, actor_id, reason)
        counts["cleared"] += 1
    confirmed = [r for r in detection.rows if r.certainty == ConflictCertainty.CONFIRMED]
    counts["confirmed"] = len(confirmed)
    counts["potential"] = len(detection.rows) - counts["confirmed"]


# ----------------------------------------------------------------------- reading conflicts


def _visible(user: AuthenticatedUser) -> Any:
    if user.scope is AccessScope.CITY and user.is_active:
        return true()
    works = select(PlannedWork.id).where(
        scope_filter(
            user,
            department_column=PlannedWork.department_id,
            owner_columns=[PlannedWork.submitted_by],
        )
    )
    return and_(C.work_a_id.in_(works), C.work_b_id.in_(works))


def can_see(user: AuthenticatedUser, row: PlannedWorkConflict) -> bool:
    """Python form of _visible for stored rows (both works in the caller's scope)."""
    if user.scope is AccessScope.CITY:
        return user.is_active
    departments = {str(w["department_id"]) for w in row.detail["works"]}
    return user.department_id is not None and departments == {str(user.department_id)}


@dataclass(frozen=True, slots=True)
class ConflictFilters:
    statuses: tuple[ConflictStatus, ...] = ()
    certainty: ConflictCertainty | None = None
    conflict_type: ConflictType | None = None
    severity: Severity | None = None
    department: DepartmentCode | None = None
    work_id: uuid.UUID | None = None


def listing(
    session: Session,
    user: AuthenticatedUser,
    filters: ConflictFilters,
    *,
    limit: int,
    offset: int,
) -> tuple[list[PlannedWorkConflict], int]:
    ensure_permissions(user, Permission.SUBMISSION_REVIEW)
    where = [_visible(user)]
    if filters.statuses:
        where.append(C.status.in_(filters.statuses))
    if filters.certainty is not None:
        where.append(C.certainty == filters.certainty)
    if filters.conflict_type is not None:
        where.append(C.conflict_types.any(filters.conflict_type.value))
    if filters.severity is not None:
        where.append(C.severity == filters.severity)
    if filters.work_id is not None:
        where.append(or_(C.work_a_id == filters.work_id, C.work_b_id == filters.work_id))
    if filters.department is not None:
        works = (
            select(PlannedWork.id)
            .join(Department, PlannedWork.department_id == Department.id)
            .where(Department.code == filters.department)
        )
        where.append(or_(C.work_a_id.in_(works), C.work_b_id.in_(works)))
    total = session.scalar(select(func.count()).select_from(C).where(*where)) or 0
    severity_rank = case({"HIGH": 0, "MEDIUM": 1, "LOW": 2}, value=C.severity, else_=3)
    status_rank = case({"OPEN": 0, "ACKNOWLEDGED": 1}, value=C.status, else_=2)
    rows = session.scalars(
        select(C)
        .where(*where)
        .order_by(
            status_rank,
            severity_rank,
            C.certainty,  # CONFIRMED before POTENTIAL
            C.overlap_start.asc().nulls_last(),
            C.id,
        )
        .limit(limit)
        .offset(offset)
    ).all()
    return list(rows), total


def get(
    session: Session, user: AuthenticatedUser, conflict_id: uuid.UUID, *, for_update: bool = False
) -> PlannedWorkConflict:
    ensure_permissions(user, Permission.SUBMISSION_REVIEW)
    row = session.get(C, conflict_id, with_for_update=for_update)
    if row is None or not can_see(user, row):
        raise NotFoundError("Planned-work conflict not found.")
    return row


def events(session: Session, conflict_id: uuid.UUID) -> list[WorkConflictEvent]:
    return list(
        session.scalars(
            select(WorkConflictEvent)
            .where(WorkConflictEvent.conflict_id == conflict_id)
            .order_by(WorkConflictEvent.created_at, WorkConflictEvent.id)
        )
    )


# --------------------------------------------------------------------------- management


def change_status(
    session: Session,
    user: AuthenticatedUser,
    conflict_id: uuid.UUID,
    new_status: ConflictStatus,
    note: str | None,
    *,
    resolution: ConflictResolution | None = None,
    alternative_id: str | None = None,
    now: datetime | None = None,
) -> PlannedWorkConflict:
    """Acknowledge, resolve, dismiss or reopen. Records the decision only: no planned work is
    changed, and choosing an alternative does not apply it."""
    row = get(session, user, conflict_id, for_update=True)
    for work_id in (row.work_a_id, row.work_b_id):
        work = session.get(PlannedWork, work_id)
        if work is None:  # pragma: no cover (RESTRICT foreign key)
            raise NotFoundError("Planned work not found.")
        ensure_record_access(user, Permission.SUBMISSION_REVIEW, department_id=work.department_id)
        reports.ensure_not_own_submission(user, work.submitted_by)
    old = row.status
    reports.ensure_transition(TRANSITIONS, old, new_status)
    if alternative_id is not None:
        known = [a["alternative_id"] for a in row.detail.get("alternatives", [])]
        if alternative_id not in known:
            raise UnprocessableError(
                f"Unknown alternative {alternative_id!r}; this conflict has {known or 'none'}.",
                code="unknown_alternative",
            )
    now = now or datetime.now(UTC)
    row.status = new_status
    row.status_changed_at, row.status_changed_by, row.status_note = now, user.user_id, note
    row.resolution = resolution if new_status == S.RESOLVED else None
    row.chosen_alternative = alternative_id if new_status == S.RESOLVED else None
    event = EVENT_FOR[new_status]
    _event(
        session,
        row,
        event,
        old,
        user.user_id,
        note,
        resolution=row.resolution,
        chosen_alternative=row.chosen_alternative,
    )
    references = [w["reference"] for w in row.detail["works"]]
    for work_id, other in ((row.work_a_id, references[1]), (row.work_b_id, references[0])):
        reports.audit(
            session,
            user,
            action=f"PLANNED_WORK_CONFLICT_{event.value}",
            entity_type=EntityType.PLANNED_WORK,
            entity_id=work_id,
            old_status=old,
            new_status=new_status,
            description=note,
            extra={
                "conflict_id": str(row.id),
                "other_work": other,
                "resolution": row.resolution,
                "chosen_alternative": row.chosen_alternative,
            },
        )
    session.commit()
    return row


# ----------------------------------------------------------------------------- responses


def _restricted(asset: dict[str, Any], user: AuthenticatedUser) -> bool:
    return (
        user.scope is not AccessScope.CITY
        and not sources.is_public(asset["data_source"])
        and asset["department"] != str(user.department_code)
    )


def redact(ground: dict[str, Any], user: AuthenticatedUser) -> dict[str, Any]:
    """Hide other departments' non-public assets from a department reader."""
    hidden = [a for a in ground["assets"] if _restricted(a, user)]
    assets = [
        {**a, "id": None, "reference": None, "name": None, "restricted": True}
        if _restricted(a, user)
        else {**a, "restricted": False}
        for a in ground["assets"]
    ]
    if not hidden:
        return {**ground, "assets": assets}
    owners = ", ".join(sorted({department_name(a["department"]) for a in hidden}))
    return {
        **ground,
        "explanation": f"{ground['type']} ({ground['certainty']}) involving infrastructure of "
        f"{owners} that your department cannot see.",
        "evidence": [],
        "not_confirmed_because": ["Details withheld: they involve restricted records."]
        if ground["not_confirmed_because"]
        else [],
        "assets": assets,
        "dependency": None,
    }


def _checked(items: list[dict[str, str]], user: AuthenticatedUser) -> list[str]:
    own = None if user.scope is AccessScope.CITY else str(user.department_code)
    return [
        item["reference"]
        if own is None or item["department"] == own
        else f"a planned work of {department_name(item['department'])}"
        for item in items
    ]


def response(
    row: PlannedWorkConflict,
    user: AuthenticatedUser,
    *,
    history: Sequence[WorkConflictEvent] | None = None,
) -> dict[str, Any]:
    detail = row.detail
    grounds = [redact(g, user) for g in detail["grounds"]]
    potential = row.certainty != ConflictCertainty.CONFIRMED
    proximity = any(
        g["basis"] in ("NEARBY", "SPATIAL_ASSOCIATION")
        or any(a["association_a"] in (NEAR, INSIDE_ZONE) for a in g["assets"])
        for g in grounds
    )
    alternatives = [
        {**a, "checked_against": _checked(a["checked_against"], user)}
        for a in detail["alternatives"]
    ]
    return {
        "conflict_id": row.id,
        "certainty": row.certainty,
        "status": row.status,
        "severity": row.severity,
        "severity_points": detail["severity_points"],
        "conflict_types": row.conflict_types,
        "confirmed_types": row.confirmed_types,
        "cross_department": row.cross_department,
        "uses_simulated_data": row.uses_simulated_data,
        "works": detail["works"],
        "time": detail["time"],
        "distance_m": row.distance_m,
        "grounds": grounds,
        "explanation": {
            "summary": detail["summary"],
            "why": [g["explanation"] for g in grounds],
            "unconfirmed_because": [
                f"{g['type']}: {reason}" for g in grounds for reason in g["not_confirmed_because"]
            ]
            if potential
            else [],
            "proximity_note": PROXIMITY_NOTE if proximity else None,
        },
        "alternatives": alternatives,
        "alternatives_note": detail["alternatives_note"],
        "first_detected_at": row.first_detected_at,
        "last_detected_at": row.last_detected_at,
        "detection_count": row.detection_count,
        "status_changed_at": row.status_changed_at,
        "status_changed_by": row.status_changed_by,
        "status_note": row.status_note,
        "resolution": row.resolution,
        "chosen_alternative": row.chosen_alternative,
        "rules_version": row.rules_version,
        "execution_status": "NOT_EXECUTED",
        "events": None
        if history is None
        else [
            {
                "event_type": e.event_type,
                "from_status": e.from_status,
                "to_status": e.to_status,
                "actor_id": e.actor_id,
                "note": e.note,
                "detail": e.detail,
                "created_at": e.created_at,
            }
            for e in history
        ],
    }


def detection_response(detection: Detection, user: AuthenticatedUser) -> dict[str, Any]:
    visible = [row for row in detection.rows if can_see(user, row)]
    return {
        "scope": detection.scope,
        "work_id": detection.work_id,
        "detected_at": detection.detected_at,
        "activities_checked": detection.activities_checked,
        "pairs_compared": detection.pairs_compared,
        "works_without_location": detection.without_location,
        "schedule_passed": detection.schedule_passed,
        "counts": dict(detection.counts),
        "conflicts": [response(row, user) for row in visible],
        "not_visible": len(detection.rows) - len(visible),
        "notes": NOTES,
    }
