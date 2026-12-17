"""Central decision agent (UrbanATCDecisionAgent): coordinated recommendations for incidents and
preflight coordination of planned work, across all four departments.

Running and reading decisions: department and central administrators (SUBMISSION_REVIEW),
within their scope; department administrators only see decisions built within their own
visibility. Decisions are recommendations: nothing here executes an action, changes an
incident, or approves or rejects planned work.

Prioritisation ranks every open incident in scope together with a transparent, configurable
weighted score (a relative ordering score, not a probability). Runs are stored as snapshots and
read back within the caller's visibility.

Emergency escalation: deterministic rules, human safety first, flag incidents for immediate
administrator attention (stored, audited, notified); administrators acknowledge them. Each
incident's priority can be explained (factors, rules, data issues, optional AI explanation of
that evidence) and overridden by an administrator with a mandatory reason; every change is kept
in its priority history.

Cross-department impacts: which of the four departments an incident may concern, with
VERIFIED_DEPENDENCY (declared, evidenced, real assets), SPATIAL_PROXIMITY (location only, never
a connection), POSSIBLE_IMPACT and UNKNOWN findings and their evidence. Stored and read back
within the caller's visibility. Information only: nothing is executed.
"""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, Query, Request, status

from app.api.deps import INVALID_FILTERS, incident_filters
from app.api.v1.endpoints.auth import AUTH_RESPONSES
from app.api.v1.endpoints.urban_state import Dependencies
from app.auth.dependencies import require_permissions
from app.core.security import AuthenticatedUser, Permission
from app.db.session import DbSession
from app.intelligence import (
    decision_agent,
    escalation,
    escalation_rules,
    impact_coordination,
    prioritisation,
    priority_rules,
)
from app.intelligence.decision_agent import UrbanATCDecisionAgent
from app.models import (
    AgentDecision,
    EscalationEvent,
    IncidentPriority,
    PriorityChange,
    PriorityOverride,
    PriorityRun,
)
from app.models.enums import (
    DepartmentCode,
    EscalationLevel,
    EscalationStatus,
    ImpactFindingClass,
    IncidentLifecycle,
    PriorityLevel,
)
from app.schemas.common import ErrorResponse
from app.schemas.decision_agent import DecisionHistory, DecisionResponse, DecisionSummary
from app.schemas.escalation import (
    CurrentPriorityOut,
    EmergencyItem,
    EmergencyList,
    EscalationAcknowledgeRequest,
    EscalationOut,
    PriorityChangeOut,
    PriorityExplanationOut,
    PriorityHistoryOut,
    PriorityOverrideClearRequest,
    PriorityOverrideOut,
    PriorityOverrideRequest,
)
from app.schemas.impact_coordination import (
    CoordinationList,
    CoordinationOut,
    CoordinationSummaryOut,
)
from app.schemas.multi_incident import MultiIncidentList
from app.schemas.prioritisation import (
    IncidentPriorityOut,
    PrioritisationHistory,
    PrioritisationRunOut,
    PrioritisationRunSummary,
    PrioritisedIncident,
)
from app.services import multi_incident_service
from app.services.incident_service import IncidentFilters
from app.services.multi_incident_service import Sort

router = APIRouter(
    prefix="/decision-agent",
    tags=["Central decision agent"],
    responses={
        **AUTH_RESPONSES,
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Not found"},
    },
)

Reviewer = Annotated[AuthenticatedUser, Depends(require_permissions(Permission.SUBMISSION_REVIEW))]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


def get_agent(request: Request) -> UrbanATCDecisionAgent:
    """The one central agent, built at startup."""
    return request.app.state.decision_agent


Agent = Annotated[UrbanATCDecisionAgent, Depends(get_agent)]
OpenIncidentFilters = Annotated[
    IncidentFilters, Depends(incident_filters(IncidentLifecycle.UNRESOLVED))
]
ItemLimit = Annotated[int, Query(ge=1, le=200)]
LevelFilter = Annotated[
    list[PriorityLevel] | None,
    Query(alias="level", description="Only these effective priority levels"),
]
AssessmentFilter = Annotated[
    bool | None, Query(description="Only entries that need (true) or do not need assessment")
]


def to_response(row: AgentDecision) -> DecisionResponse:
    return DecisionResponse.model_validate(
        {
            **row.decision_result,
            "requested_by": row.requested_by,
            "model_name": row.model_name,
            "review": {"status": row.review_status},
        }
    )


def to_summary(row: AgentDecision) -> DecisionSummary:
    result: dict[str, Any] = row.decision_result
    return DecisionSummary.model_validate(
        {
            "decision_id": row.id,
            "decision_type": row.decision_type,
            "incident_id": row.incident_id,
            "planned_work_id": row.planned_work_id,
            "summary": result["summary"],
            "primary_department": result["primary_department"],
            "involved_departments": [d["department"] for d in result["involved_departments"]],
            "risk_level": row.risk_level,
            "confidence_level": result["confidence_level"],
            "actions": len(result["recommended_actions"]),
            "conflicts": len(result["conflicts"]),
            "immediate_review_required": row.immediate_review_required,
            "ai_status": row.ai_status,
            "review": {"status": row.review_status},
            "generated_at": result["generated_at"],
        }
    )


def run_summary(run: PriorityRun) -> PrioritisationRunSummary:
    return PrioritisationRunSummary.model_validate(
        {
            "run_id": run.id,
            "generated_at": run.created_at,
            "requested_by": run.requested_by,
            "visibility": run.visibility,
            "filtered": run.filtered,
            "filters": run.filters,
            "incident_count": run.incident_count,
            "level_counts": run.level_counts,
            "config_fingerprint": run.config_fingerprint,
            "engine_version": run.engine_version,
        }
    )


def run_response(
    run: PriorityRun,
    agent: UrbanATCDecisionAgent,
    items: list[IncidentPriority],
    *,
    total: int,
    limit: int,
    offset: int,
) -> PrioritisationRunOut:
    return PrioritisationRunOut(
        **run_summary(run).model_dump(),
        agent={"name": agent.NAME, "version": agent.VERSION},
        score_note=priority_rules.SCORE_NOTE,
        config=run.config,  # type: ignore[arg-type]
        items=[PrioritisedIncident.model_validate(row.result) for row in items],
        total=total,
        limit=limit,
        offset=offset,
        notes=prioritisation.NOTES,
    )


@router.get(
    "/incidents",
    summary="Incidents prepared for coordinated decision-making (multi-incident list)",
    description="One entry per incident in your scope that matches the filters (by default "
    "every unresolved one: pending review or being handled), with the state of its AI "
    "analysis, a snapshot of the latest analysis visible to you, the central agent's latest "
    "decision, possible duplicate reports, and whether a complete, current analysis exists. "
    "A missing, failed or incomplete analysis is reported, never an error. Read-only: "
    "nothing is analysed, decided, merged or changed.",
    responses=INVALID_FILTERS,
)
def incident_list(
    user: Reviewer,
    session: DbSession,
    filters: Annotated[IncidentFilters, Depends(incident_filters(IncidentLifecycle.UNRESOLVED))],
    sort: Annotated[
        Sort,
        Query(
            description="newest or oldest (reported), severity (critical first), or distance "
            "(nearest first; needs latitude, longitude and radius_m)"
        ),
    ] = "newest",
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Offset = 0,
) -> MultiIncidentList:
    result = multi_incident_service.incident_list(
        session, user, filters, sort=sort, limit=limit, offset=offset
    )
    return MultiIncidentList.model_validate(result)


@router.post(
    "/prioritisations",
    status_code=status.HTTP_201_CREATED,
    summary="Prioritise every open incident together (central agent)",
    description="Evaluates every incident in your scope that matches the filters (by default "
    "every unresolved one) together, from the stored analyses and agent decisions: a "
    "transparent weighted score per factor, safety rules that can only raise a level, a "
    "CRITICAL / HIGH / MEDIUM / LOW level, the ranking and the reasoning behind each place. "
    "Missing evidence is UNKNOWN, never estimated. The score orders incidents; it is not a "
    "probability. Stored as a snapshot; nothing is executed and no incident is changed. "
    "Returns the first `limit` entries; read the rest with GET /prioritisations/{run_id}.",
    responses=INVALID_FILTERS,
)
def prioritise(
    user: Reviewer,
    session: DbSession,
    agent: Agent,
    filters: OpenIncidentFilters,
    limit: ItemLimit = 50,
) -> PrioritisationRunOut:
    run = agent.prioritise_incidents(session, user, filters)
    items, total = prioritisation.run_items(session, run, limit=limit, offset=0)
    return run_response(run, agent, items, total=total, limit=limit, offset=0)


@router.get("/prioritisations", summary="Prioritisation runs, newest first")
def prioritisation_history(
    user: Reviewer, session: DbSession, limit: Limit = 20, offset: Offset = 0
) -> PrioritisationHistory:
    rows, total = prioritisation.history(session, user, limit=limit, offset=offset)
    return PrioritisationHistory(
        items=[run_summary(r) for r in rows], total=total, limit=limit, offset=offset
    )


@router.get(
    "/prioritisations/latest",
    summary="The latest prioritised incident list, in rank order",
    description="The newest unfiltered run built within your visibility. 404 "
    "`not_prioritised` when none has been run yet.",
)
def latest_prioritisation(
    user: Reviewer,
    session: DbSession,
    agent: Agent,
    level: LevelFilter = None,
    needs_assessment: AssessmentFilter = None,
    limit: ItemLimit = 50,
    offset: Offset = 0,
) -> PrioritisationRunOut:
    run = prioritisation.latest_run(session, user)
    items, total = prioritisation.run_items(
        session, run, levels=level, needs_assessment=needs_assessment, limit=limit, offset=offset
    )
    return run_response(run, agent, items, total=total, limit=limit, offset=offset)


@router.get("/prioritisations/{run_id}", summary="One stored prioritisation, in rank order")
def get_prioritisation(
    run_id: uuid.UUID,
    user: Reviewer,
    session: DbSession,
    agent: Agent,
    level: LevelFilter = None,
    needs_assessment: AssessmentFilter = None,
    limit: ItemLimit = 50,
    offset: Offset = 0,
) -> PrioritisationRunOut:
    run = prioritisation.get_run(session, user, run_id)
    items, total = prioritisation.run_items(
        session, run, levels=level, needs_assessment=needs_assessment, limit=limit, offset=offset
    )
    return run_response(run, agent, items, total=total, limit=limit, offset=offset)


@router.get(
    "/incidents/{incident_id}/priority",
    summary="An incident's latest priority, with its factors and reasoning",
    description="Its entry in the newest prioritisation built within your visibility. 404 "
    "`not_prioritised` when it has not been prioritised yet.",
)
def incident_priority(
    incident_id: uuid.UUID, user: Reviewer, session: DbSession
) -> IncidentPriorityOut:
    row = prioritisation.incident_priority(session, user, incident_id)
    return IncidentPriorityOut.model_validate(
        {**row.result, "run": run_summary(row.run), "score_note": priority_rules.SCORE_NOTE}
    )


@router.post(
    "/incidents/{incident_id}/decide",
    status_code=status.HTTP_201_CREATED,
    summary="Run the central agent for an incident: coordinated cross-department decision",
    description="Runs the incident analysis, examines nearby infrastructure, dependencies, "
    "public facilities and overlapping activities, and recommends coordinated actions for "
    "every department involved, with reasons, evidence, conflicts and their resolution. "
    "Stored as a new history entry. Nothing is executed.",
)
def decide_incident(
    incident_id: uuid.UUID,
    user: Reviewer,
    session: DbSession,
    deps: Dependencies,
    agent: Agent,
) -> DecisionResponse:
    row = agent.decide_incident(session, user, incident_id, dependencies=deps)
    return to_response(row)


@router.post(
    "/planned-works/{work_id}/analyze",
    status_code=status.HTTP_201_CREATED,
    summary="Preflight coordination of planned work before approval",
    description="Checks the work zone's infrastructure, dependencies, public facilities, "
    "overlapping planned works and active incidents in the work's time window, and recommends "
    "scheduling and coordination changes for administrative review. It never approves or "
    "rejects the work.",
)
def analyze_planned_work(
    work_id: uuid.UUID,
    user: Reviewer,
    session: DbSession,
    deps: Dependencies,
    agent: Agent,
) -> DecisionResponse:
    row = agent.analyze_planned_work(session, user, work_id, dependencies=deps)
    return to_response(row)


@router.get("/decisions/{decision_id}", summary="One stored decision")
def get_decision(decision_id: uuid.UUID, user: Reviewer, session: DbSession) -> DecisionResponse:
    return to_response(decision_agent.get_decision(session, user, decision_id))


@router.get("/incidents/{incident_id}/decisions", summary="Decision history, newest first")
def incident_decisions(
    incident_id: uuid.UUID,
    user: Reviewer,
    session: DbSession,
    limit: Limit = 20,
    offset: Offset = 0,
) -> DecisionHistory:
    rows, total = decision_agent.history(
        session, user, incident_id=incident_id, limit=limit, offset=offset
    )
    return DecisionHistory(
        items=[to_summary(r) for r in rows], total=total, limit=limit, offset=offset
    )


@router.get(
    "/planned-works/{work_id}/decisions", summary="Preflight history of planned work, newest first"
)
def planned_work_decisions(
    work_id: uuid.UUID,
    user: Reviewer,
    session: DbSession,
    limit: Limit = 20,
    offset: Offset = 0,
) -> DecisionHistory:
    rows, total = decision_agent.history(
        session, user, planned_work_id=work_id, limit=limit, offset=offset
    )
    return DecisionHistory(
        items=[to_summary(r) for r in rows], total=total, limit=limit, offset=offset
    )


# ------------------------------------------------------- escalation, overrides, explanations

CONFLICT = {status.HTTP_409_CONFLICT: {"model": ErrorResponse, "description": "Conflict"}}
FORBIDDEN_OWN = {
    status.HTTP_403_FORBIDDEN: {
        "model": ErrorResponse,
        "description": "Not an administrator of the incident's department, your own submission "
        "(`own_submission`), or a central administrator's override (`central_override`)",
    }
}
EMERGENCY_NOTES = [
    escalation_rules.NOTE,
    "An escalation stays OPEN until an administrator acknowledges it, even if later evidence "
    "lowers the priority. Overrides never close an escalation.",
    "Unverified reports and missing analyses never suppress an escalation; unverified or "
    "simulated data never causes one on its own.",
]


def escalation_response(row: EscalationEvent, user: AuthenticatedUser) -> EscalationOut:
    return EscalationOut.model_validate(escalation.escalation_out(row, user))


def override_response(row: PriorityOverride) -> PriorityOverrideOut:
    return PriorityOverrideOut(
        override_id=row.id,
        incident_id=row.incident_id,
        priority_level=row.priority_level,
        reason=row.reason,
        overridden_by=row.overridden_by,
        overridden_by_role=row.overridden_by_role,
        computed_level=row.computed_level,
        incident_priority_id=row.incident_priority_id,
        created_at=row.created_at,
        active=row.cleared_at is None,
        cleared_at=row.cleared_at,
        cleared_by=row.cleared_by,
        clear_reason=row.clear_reason,
    )


def change_response(row: PriorityChange) -> PriorityChangeOut:
    return PriorityChangeOut(
        change_id=row.id,
        change_type=row.change_type,
        from_level=row.from_level,
        to_level=row.to_level,
        previous_score=row.previous_score,
        score=row.score,
        reason=row.reason,
        detail=row.detail,
        incident_priority_id=row.incident_priority_id,
        override_id=row.override_id,
        changed_by=row.changed_by,
        visibility=row.visibility,
        created_at=row.created_at,
    )


@router.get(
    "/emergencies",
    summary="Escalated incidents needing immediate administrator attention",
    description="Incidents in your scope that met a deterministic escalation rule (no AI "
    "decides this), EMERGENCY (a risk to human safety) first, then the longest waiting. By "
    "default only OPEN (unacknowledged) escalations. Escalations are recorded when incidents "
    "are prioritised and right after an incident's automatic analysis; each notifies the "
    "central administrators and the department's administrators.",
)
def emergencies(
    user: Reviewer,
    session: DbSession,
    statuses: Annotated[
        list[EscalationStatus] | None,
        Query(alias="status", description="Default: OPEN"),
    ] = None,
    level: Annotated[
        list[EscalationLevel] | None, Query(description="Only these escalation levels")
    ] = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> EmergencyList:
    rows, total, counts = escalation.emergencies(
        session,
        user,
        statuses=statuses or [EscalationStatus.OPEN],
        levels=level,
        limit=limit,
        offset=offset,
    )
    overrides = escalation.active_overrides(session, [r.incident_id for r in rows])
    items = []
    for row in rows:
        incident = row.incident
        override = overrides.get(incident.id)
        items.append(
            EmergencyItem.model_validate(
                {
                    "incident": {
                        "incident_id": incident.id,
                        "incident_number": incident.incident_number,
                        "title": incident.title,
                        "department": incident.department.code,
                        "status": incident.status,
                        "severity": incident.severity,
                        "situation": incident.situation,
                        "reported_at": incident.reported_at,
                    },
                    "escalation": escalation.escalation_out(row, user),
                    "override": escalation.override_block(override) if override else None,
                }
            )
        )
    return EmergencyList(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
        open_counts=counts,
        rules={
            rule_id: f"{level}: {reason}"
            for rule_id, (level, reason) in escalation_rules.RULES.items()
        },
        notes=EMERGENCY_NOTES,
    )


@router.post(
    "/escalations/{escalation_id}/acknowledge",
    summary="Acknowledge an escalation (an administrator has looked at the incident)",
    description="Closes an OPEN escalation as seen, with an optional note. Executes nothing. "
    "409 `escalation_not_open` when it is already acknowledged or superseded.",
    responses={**CONFLICT, **FORBIDDEN_OWN},
)
def acknowledge_escalation(
    escalation_id: uuid.UUID,
    user: Reviewer,
    session: DbSession,
    body: Annotated[EscalationAcknowledgeRequest | None, Body()] = None,
) -> EscalationOut:
    row = escalation.acknowledge(session, user, escalation_id, body.note if body else None)
    return escalation_response(row, user)


@router.get(
    "/incidents/{incident_id}/priority-explanation",
    summary="Why an incident has its priority",
    description="From its entry in the newest prioritisation built within your visibility: "
    "each factor's points, share of the score, evidence or the reason it is unknown; the "
    "safety rules; the escalation rules met; the missing, outdated or unreliable data "
    "affecting the decision (with the points at stake); the active override and the latest "
    "escalation; and a plain-language summary. With include_ai (default), the central agent "
    "also explains that evidence with Gemini (labelled AI-generated; it cannot change the "
    "priority or an escalation; kept once it succeeded). 404 `not_prioritised` when the "
    "incident has not been prioritised in your view yet.",
)
def priority_explanation(
    incident_id: uuid.UUID,
    user: Reviewer,
    session: DbSession,
    agent: Agent,
    include_ai: Annotated[
        bool, Query(description="Ask the central agent for an AI explanation of the evidence")
    ] = True,
) -> PriorityExplanationOut:
    explanation = agent.explain_priority(session, user, incident_id, include_ai=include_ai)
    return PriorityExplanationOut.model_validate(
        {
            **explanation.content,
            "run": run_summary(explanation.entry.run),
            "score_note": priority_rules.SCORE_NOTE,
        }
    )


@router.post(
    "/incidents/{incident_id}/priority-override",
    status_code=status.HTTP_201_CREATED,
    summary="Override an incident's priority level (mandatory reason)",
    description="Department administrators for their department's incidents, central "
    "administrators for any; never on your own submission, and only for an unresolved "
    "incident. Replaces an active override (a department administrator cannot replace a "
    "central administrator's). The override ranks the incident in later prioritisations; the "
    "computed level, the incident and any escalation are unchanged. 409 `escalation_open` "
    "when lowering below HIGH while an EMERGENCY escalation is unacknowledged; 409 "
    "`incident_closed` for a resolved incident. Audited and kept in the priority history.",
    responses={**CONFLICT, **FORBIDDEN_OWN},
)
def override_priority(
    incident_id: uuid.UUID, body: PriorityOverrideRequest, user: Reviewer, session: DbSession
) -> PriorityOverrideOut:
    row = escalation.set_override(session, user, incident_id, body.priority_level, body.reason)
    return override_response(row)


@router.post(
    "/incidents/{incident_id}/priority-override/clear",
    summary="Remove an incident's priority override (mandatory reason)",
    description="The computed level ranks the incident again from the next prioritisation. "
    "404 `no_override` when there is none. Audited and kept in the priority history.",
    responses=FORBIDDEN_OWN,
)
def clear_priority_override(
    incident_id: uuid.UUID,
    body: PriorityOverrideClearRequest,
    user: Reviewer,
    session: DbSession,
) -> PriorityOverrideOut:
    row = escalation.clear_override(session, user, incident_id, body.reason)
    return override_response(row)


@router.get(
    "/incidents/{incident_id}/priority-history",
    summary="An incident's priority changes, overrides and escalations",
    description="Computed level changes in your view (with the factor and rule changes behind "
    "them), every override set or cleared (with its reason and author) and every escalation, "
    "newest first; plus the current computed and effective level.",
)
def priority_history(
    incident_id: uuid.UUID,
    user: Reviewer,
    session: DbSession,
    limit: Limit = 50,
    offset: Offset = 0,
) -> PriorityHistoryOut:
    found = escalation.history(session, user, incident_id, limit=limit, offset=offset)
    active = next((o for o in found.overrides if o.cleared_at is None), None)
    entry = found.entry
    computed = entry.priority_level if entry is not None else None
    return PriorityHistoryOut(
        incident_id=found.incident.id,
        incident_number=found.incident.incident_number,
        current=CurrentPriorityOut.model_validate(
            {
                "computed_level": computed,
                "effective_level": active.priority_level if active else computed,
                "score": entry.score if entry is not None else None,
                "prioritised_at": entry.run.created_at if entry is not None else None,
                "override": escalation.override_block(active) if active else None,
            }
        ),
        changes=[change_response(c) for c in found.changes],
        total=found.total,
        limit=limit,
        offset=offset,
        overrides=[override_response(o) for o in found.overrides],
        escalations=[escalation_response(e, user) for e in found.escalations],
    )


# ------------------------------------------------------------ cross-department impacts

FindingClassFilter = Annotated[
    ImpactFindingClass | None, Query(description="Only findings of this class")
]
FindingDepartmentFilter = Annotated[
    DepartmentCode | None, Query(description="Only findings that concern this department")
]


def coordination_list(rows: list[Any], total: int, *, limit: int, offset: int) -> CoordinationList:
    return CoordinationList(
        items=[
            CoordinationSummaryOut.model_validate(impact_coordination.summary(row)) for row in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/incidents/{incident_id}/cross-department-impacts",
    status_code=status.HTTP_201_CREATED,
    summary="Run the central agent's cross-department impact analysis of an incident",
    description="Searches the infrastructure near the incident and inside its drawn area "
    "(PostGIS), critical facilities nearby, declared dependencies (dependency graph, chains) "
    "and cross-department rules. Every finding is VERIFIED_DEPENDENCY, SPATIAL_PROXIMITY, "
    "POSSIBLE_IMPACT or UNKNOWN, with its evidence and data basis (REAL or SIMULATED); each of "
    "the four departments gets a relevance. Proximity is never treated as a connection. "
    "Stored as a new history entry. Nothing is executed.",
)
def coordinate_departments(
    incident_id: uuid.UUID,
    user: Reviewer,
    session: DbSession,
    deps: Dependencies,
    agent: Agent,
) -> CoordinationOut:
    row = agent.coordinate_departments(session, user, incident_id, dependencies=deps)
    return impact_coordination.response(row)


@router.get(
    "/incidents/{incident_id}/cross-department-impacts",
    summary="The latest cross-department impact analysis of an incident",
)
def latest_coordination(
    incident_id: uuid.UUID,
    user: Reviewer,
    session: DbSession,
    finding_class: FindingClassFilter = None,
    department: FindingDepartmentFilter = None,
) -> CoordinationOut:
    row = impact_coordination.latest(session, user, incident_id)
    return impact_coordination.response(row, finding_class=finding_class, department=department)


@router.get(
    "/incidents/{incident_id}/cross-department-impacts/history",
    summary="Cross-department impact analyses of an incident, newest first",
)
def coordination_history(
    incident_id: uuid.UUID,
    user: Reviewer,
    session: DbSession,
    limit: Limit = 20,
    offset: Offset = 0,
) -> CoordinationList:
    rows, total = impact_coordination.history(
        session, user, incident_id, limit=limit, offset=offset
    )
    return coordination_list(rows, total, limit=limit, offset=offset)


@router.get(
    "/cross-department-impacts",
    summary="Stored cross-department impact analyses, newest first",
    description="Within the caller's visibility. `department`: only analyses where it is the "
    "primary department or potentially relevant. `latest_only`: the newest analysis of each "
    "incident.",
)
def coordinations(
    user: Reviewer,
    session: DbSession,
    department: Annotated[
        DepartmentCode | None,
        Query(description="Primary or potentially relevant department"),
    ] = None,
    latest_only: bool = True,
    limit: Limit = 20,
    offset: Offset = 0,
) -> CoordinationList:
    rows, total = impact_coordination.listing(
        session, user, department=department, latest_only=latest_only, limit=limit, offset=offset
    )
    return coordination_list(rows, total, limit=limit, offset=offset)


@router.get(
    "/cross-department-impacts/{coordination_id}",
    summary="One stored cross-department impact analysis with its findings and evidence",
)
def get_coordination(
    coordination_id: uuid.UUID,
    user: Reviewer,
    session: DbSession,
    finding_class: FindingClassFilter = None,
    department: FindingDepartmentFilter = None,
) -> CoordinationOut:
    row = impact_coordination.get(session, user, coordination_id)
    return impact_coordination.response(row, finding_class=finding_class, department=department)
