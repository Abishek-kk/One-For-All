"""Multi-incident prioritisation by the central decision agent: gathering, storage, reading.

The scoring and ranking rules are in `priority_rules` (pure). This module:

* reads every incident in the caller's scope that matches the filters (by default every
  unresolved one) with the latest analysis and agent decision visible to the caller, through
  the multi-incident service (one entry per incident, a fixed number of batch queries);
* turns them into evidence. An analysis is used only when it is complete and not rejected by
  an administrator; a decision only when it is not older than the incident's last change and
  not rejected. Otherwise the reason is recorded and the factors that need it are UNKNOWN;
* applies administrators' active priority overrides (they rank the incident; the computed
  level is kept beside them);
* checks every incident against the deterministic escalation rules (escalation_rules);
* stores the run (priority_runs), one row per incident (incident_priorities), every computed
  level change (priority_changes) and any new escalation (escalation_events, notified), all
  audited, in one transaction;
* checks a single incident right after its automatic analysis (`check_incident`);
* reads runs back within the caller's visibility, and explains an incident's priority.

No new analysis is run and no AI is called to rank or escalate: prioritisation reuses what the
incident intelligence and the central agent have already produced. The only AI use is the
optional explanation of a stored priority, which cannot change it. Nothing is executed and the
incidents themselves (including their coordinator-set `priority`) are not changed.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import NotFoundError, UnprocessableError
from app.core.security import (
    AccessScope,
    AuthenticatedUser,
    Permission,
    ensure_permissions,
    ensure_record_access,
)
from app.intelligence import (
    decision_explainer,
    escalation,
    escalation_rules,
    priority_explanation,
    priority_rules,
)
from app.intelligence import service as intelligence
from app.intelligence.decision_explainer import DecisionExplainer
from app.intelligence.escalation import Candidate
from app.intelligence.priority_rules import ANALYSIS_FACTORS, PriorityConfig, PriorityEvidence
from app.models import (
    AuditLog,
    EscalationEvent,
    Incident,
    IncidentPriority,
    Place,
    PriorityRun,
)
from app.models.enums import (
    AnalysisReviewStatus,
    ApprovalDecision,
    EntityType,
    EscalationTrigger,
    IncidentLifecycle,
    PriorityLevel,
)
from app.schemas.multi_incident import AppliedFilters
from app.schemas.prioritisation import PrioritisedIncident
from app.services import incident_service, multi_incident_service
from app.services.incident_service import IncidentFilters
from app.services.multi_incident_service import Related

PRIORITISED = "INCIDENTS_PRIORITISED"
# Above this, narrow the filters (for example by department): every incident is evaluated and
# stored in one request.
MAX_INCIDENTS = 1000
NOTES = [
    priority_rules.SCORE_NOTE,
    "Advisory ranking for human review: nothing is executed, and the incidents' own priority "
    "set by coordinators is not changed.",
    "Ranked by effective level: an administrator's override when there is one (with its "
    "reason), else the computed level; within a level, human safety risks come first.",
    "Every incident is checked against the deterministic escalation rules; incidents that meet "
    "one are escalated for immediate administrator attention (GET /decision-agent/emergencies).",
    "Built from the stored analyses and agent decisions visible to you; no new analysis is "
    "run. Incidents without a usable analysis are ranked on what is known, held at MEDIUM or "
    "above, and flagged needs_assessment: run the central agent on them "
    "(POST /decision-agent/incidents/{id}/decide), then prioritise again.",
    "A snapshot taken at generated_at: later changes to incidents are not reflected.",
]


# --------------------------------------------------------------------------- gathering


def evidence_for(
    incident: Incident,
    item: dict[str, Any],
    related: Related,
    *,
    places_dataset: bool,
) -> PriorityEvidence:
    """The recorded evidence for one incident. `item` is its multi-incident list entry."""
    notes: list[str] = []
    issues: list[dict[str, Any]] = []

    def note(kind: str, subject: str, text: str, affects: tuple[str, ...]) -> None:
        notes.append(text)
        issues.append(priority_rules.data_issue(kind, subject, text, affects))

    analysis: dict[str, Any] | None = None
    analysis_id = None
    snapshot = item["analysis"]
    state = item["analysis_state"]
    if state == "COMPLETED" and snapshot is not None:
        row = related.analyses[incident.id]
        if snapshot["review_status"] is AnalysisReviewStatus.REJECTED:
            note(
                "UNRELIABLE",
                "Incident analysis",
                "An administrator rejected the latest analysis; it is not used.",
                ANALYSIS_FACTORS,
            )
        else:
            analysis, analysis_id = row.analysis_result, row.id
    elif state == "INCOMPLETE":
        note(
            "UNRELIABLE",
            "Incident analysis",
            "The stored analysis is incomplete and is not used: "
            + " ".join(item["analysis_issues"]),
            ANALYSIS_FACTORS,
        )
    else:
        note("MISSING", "Incident analysis", item["analysis_message"], ANALYSIS_FACTORS)

    decision: dict[str, Any] | None = None
    decision_id = None
    row = related.decisions.get(incident.id)
    decision_factors = ("human_safety", "urgency")
    if row is not None:
        if row.review_status == ApprovalDecision.REJECTED:
            note(
                "UNRELIABLE",
                "Central agent decision",
                "An administrator rejected the central agent's latest decision.",
                decision_factors,
            )
        elif row.created_at is not None and row.created_at < incident.updated_at:
            note(
                "OUTDATED",
                "Central agent decision",
                "The central agent's latest decision predates the incident's last change; it "
                "is not used.",
                decision_factors,
            )
        elif isinstance(row.decision_result, dict):
            decision, decision_id = row.decision_result, row.id

    return PriorityEvidence(
        incident_id=incident.id,
        incident_number=incident.incident_number,
        title=incident.title,
        department=str(incident.department.code),
        status=str(incident.status),
        severity=str(incident.severity),
        situation=str(incident.situation) if incident.situation else None,
        reported_at=incident.reported_at,
        updated_at=incident.updated_at,
        report_text=f"{incident.title}\n{incident.description}",
        analysis_state=state,
        analysis=analysis,
        analysis_id=analysis_id,
        analysis_stale=bool(snapshot and snapshot["stale"]),
        analysis_notes=notes,
        decision=decision,
        decision_id=decision_id,
        duplicates=[d["incident_number"] for d in item["possible_duplicates"]],
        department_id=incident.department_id,
        data_issues=issues,
        places_dataset=places_dataset,
    )


def gather(
    session: Session, user: AuthenticatedUser, filters: IncidentFilters, *, now: datetime
) -> list[PriorityEvidence]:
    clauses = incident_service.filter_clauses(user, filters)
    total = session.scalar(select(func.count()).select_from(Incident).where(*clauses)) or 0
    if total > MAX_INCIDENTS:
        raise UnprocessableError(
            f"{total} incidents match; at most {MAX_INCIDENTS} can be prioritised together. "
            "Narrow the filters (for example by department or lifecycle).",
            code="too_many_incidents",
        )
    incidents = (
        session.scalars(
            select(Incident)
            .options(joinedload(Incident.department))
            .where(*clauses)
            .order_by(Incident.reported_at, Incident.id)
        )
        .unique()
        .all()
    )
    return _evidence(session, user, list(incidents), now=now)


def _evidence(
    session: Session, user: AuthenticatedUser, incidents: list[Incident], *, now: datetime
) -> list[PriorityEvidence]:
    related = multi_incident_service.load_related(session, user, [i.id for i in incidents])
    items = multi_incident_service.assemble([(i, None) for i in incidents], related, now=now)
    by_id = {i.id: i for i in incidents}
    places_dataset = session.scalar(select(Place.id).limit(1)) is not None
    return [
        evidence_for(by_id[item["incident"].id], item, related, places_dataset=places_dataset)
        for item in items
    ]


def assess(ev: PriorityEvidence, config: PriorityConfig, now: datetime) -> dict[str, Any]:
    """One incident's evaluated priority with its escalation assessment."""
    item = priority_rules.evaluate(ev, config, now)
    item["escalation"] = escalation_rules.assess(ev, item)
    return item


def _is_filtered(filters: IncidentFilters) -> bool:
    return (
        filters.as_dict() != IncidentFilters.build(lifecycle=IncidentLifecycle.UNRESOLVED).as_dict()
    )


# ----------------------------------------------------------------------------- storing


def prioritise(
    session: Session,
    user: AuthenticatedUser,
    filters: IncidentFilters,
    *,
    config: PriorityConfig,
    now: datetime | None = None,
) -> PriorityRun:
    """Evaluate every matching incident together, rank them and store the run, the computed
    priority changes and any new escalation."""
    ensure_permissions(user, Permission.SUBMISSION_REVIEW)
    now = now or datetime.now(UTC)
    visibility = intelligence.visibility_of(user)
    evidence = gather(session, user, filters, now=now)
    by_id = {ev.incident_id: ev for ev in evidence}
    items = [assess(ev, config, now) for ev in evidence]
    overrides = escalation.active_overrides(session, list(by_id))
    for item in items:
        override = overrides.get(item["incident"]["incident_id"])
        if override is not None:
            item["override"] = escalation.override_block(override)
            item["effective_level"] = override.priority_level
    ranked = priority_rules.rank(items)
    counts = priority_rules.level_counts(ranked)
    previous = escalation.previous_entries(session, visibility, list(by_id))
    run = PriorityRun(
        id=uuid.uuid4(),
        requested_by=user.user_id,
        visibility=visibility,
        filters=AppliedFilters.model_validate(filters.as_dict()).model_dump(mode="json"),
        filtered=_is_filtered(filters),
        config=config.describe(),
        config_fingerprint=config.fingerprint,
        engine_version=priority_rules.VERSION,
        incident_count=len(ranked),
        level_counts=counts,
        created_at=now,
    )
    session.add(run)
    stored: list[tuple[dict[str, Any], uuid.UUID]] = []
    for entry in ranked:
        result = PrioritisedIncident.model_validate(entry).model_dump(mode="json")
        entry_id = uuid.uuid4()
        stored.append((entry, entry_id))
        session.add(
            IncidentPriority(
                id=entry_id,
                run_id=run.id,
                incident_id=entry["incident"]["incident_id"],
                rank=entry["rank"],
                priority_level=entry["priority_level"],
                effective_level=entry["effective_level"],
                score=entry["score"],
                score_upper=entry["score_upper"],
                confidence_level=entry["confidence"]["level"],
                needs_assessment=entry["needs_assessment"],
                source_analysis_id=entry["source_analysis_id"],
                source_decision_id=entry["source_decision_id"],
                result=result,
                created_at=now,
            )
        )
    session.flush()  # the entries exist before the changes and escalations that cite them
    changes = escalation.computed_changes(
        previous, stored, run_id=run.id, visibility=visibility, now=now
    )
    for change in changes:
        session.add(change)
    escalated = escalation.record_escalations(
        session,
        [Candidate(by_id[e["incident"]["incident_id"]], e["escalation"], e, i) for e, i in stored],
        trigger=EscalationTrigger.PRIORITISATION,
        visibility=visibility,
        now=now,
    )
    session.add(
        AuditLog(
            actor_id=user.user_id,
            action=PRIORITISED,
            entity_type=EntityType.INCIDENT,
            entity_id=None,  # a run covers many incidents; they are in incident_priorities
            new_values={
                "run_id": str(run.id),
                "incidents": len(ranked),
                "level_counts": counts,
                "config_fingerprint": config.fingerprint,
                "filtered": run.filtered,
                "overrides_applied": len(overrides),
                "priority_changes": len(changes),
                "escalations": [str(e.id) for e in escalated],
                "executed": False,
            },
        )
    )
    session.commit()
    return run


# ----------------------------------------------------------------------------- reading


def _mine(user: AuthenticatedUser) -> Any:
    return PriorityRun.visibility == intelligence.visibility_of(user)


def latest_run(session: Session, user: AuthenticatedUser) -> PriorityRun:
    """The newest unfiltered run built within the caller's visibility."""
    ensure_permissions(user, Permission.SUBMISSION_REVIEW)
    run = session.scalars(
        select(PriorityRun)
        .where(_mine(user), PriorityRun.filtered.is_(False))
        .order_by(PriorityRun.created_at.desc(), PriorityRun.id)
        .limit(1)
    ).first()
    if run is None:
        raise NotFoundError("No prioritisation has been run yet.", code="not_prioritised")
    return run


def get_run(session: Session, user: AuthenticatedUser, run_id: uuid.UUID) -> PriorityRun:
    ensure_permissions(user, Permission.SUBMISSION_REVIEW)
    run = session.get(PriorityRun, run_id)
    visible = run is not None and (
        user.scope is AccessScope.CITY or run.visibility == intelligence.visibility_of(user)
    )
    if not visible:
        raise NotFoundError("Prioritisation not found.")
    assert run is not None  # noqa: S101
    return run


def history(
    session: Session, user: AuthenticatedUser, *, limit: int, offset: int
) -> tuple[list[PriorityRun], int]:
    ensure_permissions(user, Permission.SUBMISSION_REVIEW)
    filters = [] if user.scope is AccessScope.CITY else [_mine(user)]
    total = session.scalar(select(func.count()).select_from(PriorityRun).where(*filters)) or 0
    rows = session.scalars(
        select(PriorityRun)
        .where(*filters)
        .order_by(PriorityRun.created_at.desc(), PriorityRun.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return list(rows), total


def run_items(
    session: Session,
    run: PriorityRun,
    *,
    levels: list[PriorityLevel] | None = None,
    needs_assessment: bool | None = None,
    limit: int,
    offset: int,
) -> tuple[list[IncidentPriority], int]:
    filters: list[Any] = [IncidentPriority.run_id == run.id]
    if levels:
        filters.append(IncidentPriority.effective_level.in_(levels))
    if needs_assessment is not None:
        filters.append(IncidentPriority.needs_assessment.is_(needs_assessment))
    total = session.scalar(select(func.count()).select_from(IncidentPriority).where(*filters)) or 0
    rows = session.scalars(
        select(IncidentPriority)
        .where(*filters)
        .order_by(IncidentPriority.rank)
        .limit(limit)
        .offset(offset)
    ).all()
    return list(rows), total


def incident_priority(
    session: Session, user: AuthenticatedUser, incident_id: uuid.UUID
) -> IncidentPriority:
    """The incident's entry in the newest run built within the caller's visibility."""
    incident = incident_service.get_visible(session, user, incident_id)
    ensure_record_access(user, Permission.SUBMISSION_REVIEW, department_id=incident.department_id)
    row = escalation.latest_entry(session, intelligence.visibility_of(user), incident.id)
    if row is None:
        raise NotFoundError("This incident has not been prioritised yet.", code="not_prioritised")
    return row


# ------------------------------------------------------------- one incident, at once


def check_incident(
    session: Session,
    incident_id: uuid.UUID,
    *,
    config: PriorityConfig,
    trigger: EscalationTrigger,
    now: datetime | None = None,
) -> list[EscalationEvent]:
    """Check one incident against the escalation rules right away (after its automatic
    analysis, or at submission when that is off), as its department sees it, and record any
    escalation. Its priority is evaluated in memory for the rules, not stored as a run."""
    now = now or datetime.now(UTC)
    incident = incident_service.load(session, incident_id)
    if incident_service.lifecycle_of(incident.status) is IncidentLifecycle.CLOSED:
        return []
    viewer = intelligence.department_viewer(incident)
    (ev,) = _evidence(session, viewer, [incident], now=now)
    item = assess(ev, config, now)
    created = escalation.record_escalations(
        session,
        [Candidate(ev, item["escalation"], item)],
        trigger=trigger,
        visibility=intelligence.visibility_of(viewer),
        now=now,
    )
    session.commit()
    return created


# ------------------------------------------------------------------------- explaining


@dataclass(slots=True)
class Explanation:
    entry: IncidentPriority
    content: dict[str, Any]


def explain(
    session: Session,
    user: AuthenticatedUser,
    incident_id: uuid.UUID,
    *,
    explainer: DecisionExplainer | None,
    include_ai: bool,
    now: datetime | None = None,
) -> Explanation:
    """Why the incident has its priority: the factors and their points, the safety rules, the
    escalation, the data issues, the override, and (optionally) the central agent's AI
    explanation of that evidence, kept once it succeeded."""
    now = now or datetime.now(UTC)
    row = incident_priority(session, user, incident_id)
    incident = incident_service.get_visible(session, user, incident_id)
    override = escalation.active_overrides(session, [incident.id]).get(incident.id)
    latest = escalation.latest_escalations(session, [incident.id]).get(incident.id)
    cached = row.ai_explanation if isinstance(row.ai_explanation, dict) else None
    if cached is not None and cached.get("status") == "SUCCEEDED":
        ai = {**cached, "cached": True}
    elif include_ai:
        ai = decision_explainer.explain_priority(
            explainer, decision_explainer.priority_facts(row.result)
        )
        if ai["status"] == "SUCCEEDED":
            row.ai_explanation = ai
            session.commit()
    else:
        ai = decision_explainer.not_requested(explainer)
    content = priority_explanation.build(
        row.result,
        run_created_at=row.run.created_at,
        incident_status=str(incident.status),
        incident_updated_at=incident.updated_at,
        override=escalation.override_block(override) if override is not None else None,
        escalation=escalation.escalation_out(latest, user) if latest is not None else None,
        ai=ai,
        now=now,
    )
    return Explanation(entry=row, content=content)
