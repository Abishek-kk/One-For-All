"""Central decision agent (UrbanATCDecisionAgent): coordinated recommendations for incidents and
preflight coordination of planned work, across all four departments.

Running and reading decisions: department and central administrators (SUBMISSION_REVIEW),
within their scope; department administrators only see decisions built within their own
visibility. Decisions are recommendations: nothing here executes an action, changes an
incident, or approves or rejects planned work.

Prioritisation ranks every open incident in scope together with a transparent, configurable
weighted score (a relative ordering score, not a probability). Runs are stored as snapshots and
read back within the caller's visibility.
"""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.deps import INVALID_FILTERS, incident_filters
from app.api.v1.endpoints.auth import AUTH_RESPONSES
from app.api.v1.endpoints.urban_state import Dependencies
from app.auth.dependencies import require_permissions
from app.core.security import AuthenticatedUser, Permission
from app.db.session import DbSession
from app.intelligence import decision_agent, prioritisation, priority_rules
from app.intelligence.decision_agent import UrbanATCDecisionAgent
from app.models import AgentDecision, IncidentPriority, PriorityRun
from app.models.enums import IncidentLifecycle, PriorityLevel
from app.schemas.common import ErrorResponse
from app.schemas.decision_agent import DecisionHistory, DecisionResponse, DecisionSummary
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
    list[PriorityLevel] | None, Query(alias="level", description="Only these priority levels")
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
