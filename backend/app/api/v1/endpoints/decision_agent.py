"""Central decision agent (UrbanATCDecisionAgent): coordinated recommendations for incidents and
preflight coordination of planned work, across all four departments.

Running and reading decisions: department and central administrators (SUBMISSION_REVIEW),
within their scope; department administrators only see decisions built within their own
visibility. Decisions are recommendations: nothing here executes an action, changes an
incident, or approves or rejects planned work.
"""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.v1.endpoints.auth import AUTH_RESPONSES
from app.api.v1.endpoints.urban_state import Dependencies
from app.auth.dependencies import require_permissions
from app.core.security import AuthenticatedUser, Permission
from app.db.session import DbSession
from app.intelligence import decision_agent
from app.intelligence.decision_agent import UrbanATCDecisionAgent
from app.models import AgentDecision
from app.schemas.common import ErrorResponse
from app.schemas.decision_agent import DecisionHistory, DecisionResponse, DecisionSummary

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
