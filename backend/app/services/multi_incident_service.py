"""Multi-incident management: one list of the incidents the central decision agent works on.

Reads only existing tables (incidents, incident_analyses, agent_decisions, audit_logs); nothing
is copied or changed. For each incident in the caller's scope that matches the filters (by
default every unresolved one: pending review or being handled), the list carries:

* the incident itself (the same IncidentOut shape as GET /incidents),
* the state of its AI analysis and a snapshot of the latest one visible to the caller,
  validated defensively: a missing, incomplete or malformed stored analysis never fails the
  list, it is reported in `analysis_state` / `analysis_issues`,
* the central agent's latest decision visible to the caller, if any,
* other unresolved incidents that may report the same problem (`possible_duplicates`).

Each incident appears exactly once: analyses, decisions and audit entries are read in separate
batch queries keyed by incident, never joined into the incident rows, so an incident with many
analyses or decisions is still one entry. Possible duplicate REPORTS (two people reporting the
same leak) are flagged, never merged or hidden: only an administrator can decide they are the
same incident.

Query cost per page: a fixed number of queries (count, summary, page, analyses, analysis
existence, events, decisions, duplicates, evidence), independent of the page size.
"""

import uuid
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from geoalchemy2 import Geography
from sqlalchemy import case, cast, func, select
from sqlalchemy.orm import Session, aliased

from app.core.exceptions import UnprocessableError
from app.core.security import (
    AccessScope,
    AuthenticatedUser,
    Permission,
    ensure_permissions,
    scope_filter,
)
from app.gis import queries
from app.intelligence import service as intelligence
from app.models import AgentDecision, AuditLog, Department, Incident, IncidentAnalysis
from app.models.enums import (
    AnalysisReviewStatus,
    AnalysisStatus,
    ConfidenceLevel,
    DepartmentCode,
    EntityType,
    IncidentCategory,
    RiskLevel,
    Severity,
)
from app.models.types import SRID
from app.services import incident_service
from app.services.incident_service import LIFECYCLE_STATUSES, IncidentFilters, lifecycle_of

_GEOGRAPHY = Geography(srid=SRID)
Sort = Literal["newest", "oldest", "severity", "distance"]

# Two unresolved incidents of the same department reported within this distance and time of
# each other are flagged as possible duplicate reports.
DUPLICATE_RADIUS_M = 100.0
DUPLICATE_WINDOW = timedelta(hours=24)
MAX_DUPLICATES_LISTED = 10
# Fields an analysis needs before the list treats it as complete.
REQUIRED_ANALYSIS_FIELDS = (
    "detected_category",
    "primary_department",
    "risk_level",
    "confidence_level",
    "requires_immediate_human_review",
)
SEVERITY_RANK = {Severity.CRITICAL: 0, Severity.HIGH: 1, Severity.MEDIUM: 2, Severity.LOW: 3}
NOTES = [
    "Only incidents within your access are listed; department administrators see their own "
    "department's incidents.",
    "Possible duplicates are flagged by rule (same department, within "
    f"{DUPLICATE_RADIUS_M:g} m and {DUPLICATE_WINDOW.total_seconds() / 3600:g} h); they are "
    "never merged or hidden automatically.",
    "Analyses and decisions are advisory; nothing in this list has been actioned.",
]


# ---------------------------------------------------------------------- pure assembly


@dataclass(slots=True)
class Related:
    """Batch-loaded records related to the incidents of one page, keyed by incident ID."""

    analyses: dict[uuid.UUID, IncidentAnalysis] = field(default_factory=dict)
    any_analysis: set[uuid.UUID] = field(default_factory=set)
    events: dict[uuid.UUID, tuple[str, datetime]] = field(default_factory=dict)
    decisions: dict[uuid.UUID, AgentDecision] = field(default_factory=dict)
    duplicates: dict[uuid.UUID, list[dict[str, Any]]] = field(default_factory=dict)


def _enum_value[E](enum: type[E], value: Any) -> E | None:
    try:
        return enum(value)  # type: ignore[call-arg]
    except (ValueError, TypeError):
        return None


def analysis_snapshot(
    row: IncidentAnalysis, incident_updated_at: datetime | None
) -> tuple[dict[str, Any], list[str]]:
    """The summary of a stored analysis and the problems found in it. Never raises: whatever
    is missing or malformed becomes None and an issue."""
    result = row.analysis_result if isinstance(row.analysis_result, dict) else {}
    issues: list[str] = []
    if not result:
        issues.append("The stored analysis result is empty or not an object.")
    missing = [name for name in REQUIRED_ANALYSIS_FIELDS if result.get(name) in (None, "")]
    if missing and result:
        issues.append(f"The stored analysis lacks: {', '.join(missing)}.")

    def checked(name: str, enum: type[Any]) -> Any:
        value = result.get(name)
        if value in (None, ""):
            return None
        parsed = _enum_value(enum, value)
        if parsed is None:
            issues.append(f"The stored analysis has an unknown {name}: {value!r}.")
        return parsed

    category = result.get("detected_category")
    if category not in (None, "", "UNKNOWN") and _enum_value(IncidentCategory, category) is None:
        issues.append(f"The stored analysis has an unknown detected_category: {category!r}.")
        category = None
    departments = []
    raw_departments = result.get("affected_departments")
    if isinstance(raw_departments, list):
        for entry in raw_departments:
            code = entry.get("department") if isinstance(entry, dict) else None
            if (
                isinstance(entry, dict)
                and entry.get("status") != "UNKNOWN"
                and _enum_value(DepartmentCode, code)
            ):
                departments.append(DepartmentCode(code))
    elif raw_departments is not None:
        issues.append("The stored analysis has malformed affected_departments.")
    review = result.get("requires_immediate_human_review")
    ai = result.get("ai_interpretation")
    stale = bool(
        incident_updated_at is not None
        and row.created_at is not None
        and row.created_at < incident_updated_at
    )
    snapshot = {
        "analysis_id": row.id,
        "analysis_status": _enum_value(AnalysisStatus, row.analysis_status),
        "created_at": row.created_at,
        "detected_category": category or None,
        "primary_department": checked("primary_department", DepartmentCode),
        "affected_departments": list(dict.fromkeys(departments)),
        "risk_level": checked("risk_level", RiskLevel),
        "confidence_level": checked("confidence_level", ConfidenceLevel),
        "requires_immediate_human_review": review if isinstance(review, bool) else None,
        "ai_status": ai.get("status") if isinstance(ai, dict) else None,
        "review_status": _enum_value(AnalysisReviewStatus, row.review_status),
        "stale": stale,
    }
    return snapshot, issues


def _decision_summary(row: AgentDecision | None) -> dict[str, Any] | None:
    if row is None:
        return None
    result = row.decision_result if isinstance(row.decision_result, dict) else {}
    return {
        "decision_id": row.id,
        "generated_at": row.created_at,
        "risk_level": row.risk_level,
        "immediate_review_required": row.immediate_review_required,
        "review_status": row.review_status,
        "actions": len(result.get("recommended_actions") or []),
    }


def assemble(
    rows: Iterable[tuple[Incident, float | None]],
    related: Related,
    *,
    now: datetime,
) -> list[dict[str, Any]]:
    """One entry per incident, in the order given (duplicates in `rows` are dropped)."""
    items: list[dict[str, Any]] = []
    seen: set[uuid.UUID] = set()
    for incident, distance in rows:
        if incident.id in seen:
            continue
        seen.add(incident.id)
        row = related.analyses.get(incident.id)
        event = related.events.get(incident.id)
        state, message = intelligence.derive_state(
            has_visible=row is not None,
            any_analysis=row is not None or incident.id in related.any_analysis,
            last_action=event[0] if event else None,
            last_at=event[1] if event else None,
            now=now,
        )
        snapshot, issues = (None, [])
        if row is not None:
            snapshot, issues = analysis_snapshot(row, incident.updated_at)
            if issues:
                state = "INCOMPLETE"
                message = (
                    "An analysis exists but is incomplete; run a new analysis before relying on it."
                )
        notes = _readiness(state, snapshot, issues)
        items.append(
            {
                "incident": incident,
                "lifecycle": lifecycle_of(incident.status),
                "distance_m": round(distance, 1) if distance is not None else None,
                "analysis_state": state,
                "analysis_message": message,
                "analysis": snapshot,
                "analysis_issues": issues,
                "latest_decision": _decision_summary(related.decisions.get(incident.id)),
                "possible_duplicates": related.duplicates.get(incident.id, []),
                "ready_for_decision": not notes,
                "readiness_notes": notes,
            }
        )
    return items


def _readiness(state: str, snapshot: dict[str, Any] | None, issues: list[str]) -> list[str]:
    """Why the incident does not yet have a complete, current analysis for the central agent
    (empty when it does). The agent can still be asked to decide: it runs a new analysis."""
    if state == "PENDING":
        return ["The automatic analysis is still running."]
    if state == "FAILED":
        return ["The last analysis failed; the central agent will run a new one."]
    if state == "NOT_ANALYSED":
        return ["Not analysed yet; the central agent will run an analysis when asked."]
    if state == "RESTRICTED":
        return ["The existing analysis was built from records outside your access."]
    notes = list(issues)
    if snapshot is not None and snapshot["stale"]:
        notes.append("The incident changed after its latest analysis; it may be out of date.")
    if snapshot is not None and snapshot["review_status"] is AnalysisReviewStatus.REJECTED:
        notes.append("An administrator rejected the latest analysis.")
    return notes


# ------------------------------------------------------------------------ database reads


def _order(sort: Sort, distance: Any) -> list[Any]:
    newest = [Incident.reported_at.desc(), Incident.id]
    if sort == "oldest":
        return [Incident.reported_at.asc(), Incident.id]
    if sort == "severity":
        rank = case(
            *[(Incident.severity == s, r) for s, r in SEVERITY_RANK.items()],
            else_=len(SEVERITY_RANK),
        )
        return [rank, *newest]
    if sort == "distance" and distance is not None:
        return [distance, *newest]
    return newest


def _latest(
    session: Session, model: Any, ids: Sequence[uuid.UUID], visibility: Any
) -> dict[uuid.UUID, Any]:
    """The newest row of `model` (IncidentAnalysis or AgentDecision) per incident."""
    filters = [model.incident_id.in_(ids)]
    if visibility is not None:
        filters.append(visibility)
    ranked = (
        select(
            model.id.label("row_id"),
            func.row_number()
            .over(partition_by=model.incident_id, order_by=(model.created_at.desc(), model.id))
            .label("position"),
        )
        .where(*filters)
        .subquery()
    )
    rows = session.scalars(
        select(model).join(ranked, ranked.c.row_id == model.id).where(ranked.c.position == 1)
    ).all()
    return {row.incident_id: row for row in rows}


def _visibility(user: AuthenticatedUser, column: Any) -> Any:
    return None if user.scope is AccessScope.CITY else column == intelligence.visibility_of(user)


def _events(session: Session, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, tuple[str, datetime]]:
    last = (
        select(func.max(AuditLog.id))
        .where(
            AuditLog.entity_type == EntityType.INCIDENT,
            AuditLog.entity_id.in_(ids),
            AuditLog.action.in_(
                (intelligence.SCHEDULED, intelligence.ANALYZED, intelligence.FAILED)
            ),
        )
        .group_by(AuditLog.entity_id)
    )
    rows = session.execute(
        select(AuditLog.entity_id, AuditLog.action, AuditLog.created_at).where(
            AuditLog.id.in_(last)
        )
    )
    return {row.entity_id: (row.action, row.created_at) for row in rows}


def _duplicates(
    session: Session, user: AuthenticatedUser, ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, list[dict[str, Any]]]:
    """Other unresolved incidents in the caller's scope that may report the same problem."""
    a, b = aliased(Incident), aliased(Incident)
    geo_a = cast(func.coalesce(a.geometry, a.location), _GEOGRAPHY)
    geo_b = cast(func.coalesce(b.geometry, b.location), _GEOGRAPHY)
    distance = func.ST_Distance(geo_a, geo_b)
    rows = session.execute(
        select(
            a.id.label("incident_id"),
            b.id.label("other_id"),
            b.incident_number,
            b.title,
            b.status,
            b.reported_at,
            distance.label("distance_m"),
        )
        .where(
            a.id.in_(ids),
            b.id != a.id,
            b.department_id == a.department_id,
            b.status.in_(LIFECYCLE_STATUSES[incident_service.L.UNRESOLVED]),
            scope_filter(user, department_column=b.department_id, owner_columns=[b.reported_by]),
            b.reported_at >= a.reported_at - DUPLICATE_WINDOW,
            b.reported_at <= a.reported_at + DUPLICATE_WINDOW,
            func.ST_DWithin(geo_a, geo_b, DUPLICATE_RADIUS_M),
        )
        .order_by(a.id, distance, b.reported_at)
    )
    result: dict[uuid.UUID, list[dict[str, Any]]] = {}
    for row in rows:
        listed = result.setdefault(row.incident_id, [])
        if len(listed) < MAX_DUPLICATES_LISTED:
            listed.append(
                {
                    "incident_id": row.other_id,
                    "incident_number": row.incident_number,
                    "title": row.title,
                    "status": row.status,
                    "reported_at": row.reported_at,
                    "distance_m": round(float(row.distance_m), 1),
                }
            )
    return result


def _summary(session: Session, clauses: Sequence[Any]) -> dict[str, Any]:
    rows = session.execute(
        select(Incident.status, Department.code, func.count())
        .join(Department, Incident.department_id == Department.id)
        .where(*clauses)
        .group_by(Incident.status, Department.code)
    ).all()
    by_status: Counter[str] = Counter()
    by_department: Counter[str] = Counter()
    by_lifecycle: Counter[str] = Counter()
    for status, code, count in rows:
        by_status[str(status)] += count
        by_department[str(code)] += count
        by_lifecycle[str(lifecycle_of(status))] += count
    return {
        "by_status": dict(sorted(by_status.items())),
        "by_department": dict(sorted(by_department.items())),
        "by_lifecycle": dict(sorted(by_lifecycle.items())),
    }


def load_related(
    session: Session, user: AuthenticatedUser, incident_ids: Iterable[uuid.UUID]
) -> Related:
    """The latest visible analysis and decision, analysis events and possible duplicates of
    these incidents, in a fixed number of batch queries (also used by prioritisation)."""
    ids = list(dict.fromkeys(incident_ids))
    if not ids:
        return Related()
    return Related(
        analyses=_latest(
            session, IncidentAnalysis, ids, _visibility(user, IncidentAnalysis.visibility)
        ),
        any_analysis=set(
            session.scalars(
                select(IncidentAnalysis.incident_id)
                .where(IncidentAnalysis.incident_id.in_(ids))
                .distinct()
            )
        ),
        events=_events(session, ids),
        decisions=_latest(session, AgentDecision, ids, _visibility(user, AgentDecision.visibility)),
        duplicates=_duplicates(session, user, ids),
    )


def incident_list(
    session: Session,
    user: AuthenticatedUser,
    filters: IncidentFilters,
    *,
    sort: Sort = "newest",
    limit: int = 50,
    offset: int = 0,
    now: datetime | None = None,
) -> dict[str, Any]:
    """The unified incident list for the central decision agent (SUBMISSION_REVIEW)."""
    ensure_permissions(user, Permission.SUBMISSION_REVIEW)
    if sort == "distance" and filters.near is None:
        raise UnprocessableError(
            "sort=distance needs a location filter (latitude, longitude and radius_m).",
            code="distance_sort_needs_location",
        )
    now = now or datetime.now(UTC)
    clauses = incident_service.filter_clauses(user, filters)
    total = session.scalar(select(func.count()).select_from(Incident).where(*clauses)) or 0
    distance = (
        queries.distance_m(
            incident_service.area_or_point(), filters.near.latitude, filters.near.longitude
        )
        if filters.near
        else None
    )
    statement = incident_service.detail_query()
    if distance is not None:
        statement = statement.add_columns(distance.label("distance_m"))
    rows = (
        session.execute(
            statement.where(*clauses).order_by(*_order(sort, distance)).limit(limit).offset(offset)
        )
        .unique()
        .all()
    )
    page = [(row[0], row[1] if distance is not None else None) for row in rows]
    related = load_related(session, user, [incident.id for incident, _ in page])
    return {
        "items": assemble(page, related, now=now),
        "total": total,
        "limit": limit,
        "offset": offset,
        "sort": sort,
        "filters": filters.as_dict(),
        "summary": _summary(session, clauses),
        "generated_at": now,
        "notes": NOTES,
    }
