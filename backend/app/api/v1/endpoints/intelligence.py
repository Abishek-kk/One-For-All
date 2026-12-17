"""Incident intelligence: AI-assisted understanding and rule-based cascading impact analysis.

Running, reviewing and browsing analyses: department and central administrators
(SUBMISSION_REVIEW), within their scope. Reading an incident's latest analysis, and the recent
list: anyone who may view the incident (field workers: their own reports), limited to analyses
built within their own visibility. Every submitted incident is also analysed automatically.
Results are advisory: nothing here changes an incident, closes a road or takes any operational
decision.
"""

import uuid
from functools import partial
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.api.v1.endpoints import decision_agent as decision_endpoint
from app.api.v1.endpoints.auth import AUTH_RESPONSES
from app.api.v1.endpoints.urban_state import Dependencies, get_dependencies
from app.auth.dependencies import CurrentUser, require_permissions
from app.core.logging import get_logger
from app.core.security import AuthenticatedUser, Permission
from app.db.session import DbSession
from app.intelligence import cascade, service
from app.intelligence.gemini import IncidentInterpreter
from app.models import IncidentAnalysis
from app.models.enums import AnalysisReviewStatus, EscalationTrigger
from app.schemas.common import ErrorResponse
from app.schemas.intelligence import (
    AnalysisHistory,
    AnalysisResponse,
    AnalysisReviewRequest,
    AnalysisSummary,
    IncidentAnalysisStatus,
    RecentAnalyses,
)
from app.schemas.reports import IncidentOut

logger = get_logger(__name__)
POLL_AFTER_SECONDS = 5

router = APIRouter(
    prefix="/intelligence",
    tags=["Incident intelligence"],
    responses={
        **AUTH_RESPONSES,
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Not found"},
    },
)

Reviewer = Annotated[AuthenticatedUser, Depends(require_permissions(Permission.SUBMISSION_REVIEW))]


def get_interpreter(request: Request) -> IncidentInterpreter | None:
    """The Gemini interpreter built at startup (None without GEMINI_API_KEY)."""
    return request.app.state.incident_interpreter


Interpreter = Annotated[IncidentInterpreter | None, Depends(get_interpreter)]


def _review(row: IncidentAnalysis) -> dict[str, Any]:
    return {
        "status": row.review_status,
        "reviewed_by": row.reviewed_by,
        "reviewed_at": row.reviewed_at,
        "reviewed_category": row.reviewed_category,
        "notes": row.review_notes,
    }


def to_response(row: IncidentAnalysis) -> AnalysisResponse:
    return AnalysisResponse.model_validate(
        {
            **row.analysis_result,
            "analysis_status": row.analysis_status,
            "model_name": row.model_name,
            "requested_by": row.requested_by,
            "created_at": row.created_at,
            "review": _review(row),
        }
    )


@router.post(
    "/incidents/{incident_id}/analyze",
    status_code=status.HTTP_201_CREATED,
    summary="Analyse an incident: classification, cascading impacts, confidence, risk",
    description="Runs the rule-based analysis and, when GEMINI_API_KEY is set, a Gemini "
    "interpretation of the report text (reused from an earlier run when the report and model "
    "are unchanged, unless force_refresh). Each call is stored as a new history entry. If "
    "Gemini fails, the result is COMPLETED_WITHOUT_AI and says why.",
)
def analyze_incident(
    incident_id: uuid.UUID,
    user: Reviewer,
    session: DbSession,
    deps: Dependencies,
    interpreter: Interpreter,
    radius_m: Annotated[float, Query(gt=0, le=2000)] = 200,
    place_radius_m: Annotated[float, Query(gt=0, le=5000)] = 500,
    max_depth: Annotated[int, Query(ge=1, le=cascade.MAX_DEPTH)] = cascade.DEFAULT_MAX_DEPTH,
    force_refresh: bool = False,
) -> AnalysisResponse:
    row = service.analyze(
        session,
        user,
        incident_id,
        interpreter=interpreter,
        dependencies=deps,
        radius_m=radius_m,
        place_radius_m=place_radius_m,
        max_depth=max_depth,
        force_refresh=force_refresh,
    )
    return to_response(row)


@router.get("/incidents/{incident_id}/analyses", summary="Analysis history, newest first")
def analysis_history(
    incident_id: uuid.UUID,
    user: Reviewer,
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AnalysisHistory:
    rows, total = service.history(session, user, incident_id, limit=limit, offset=offset)
    items = [
        AnalysisSummary.model_validate(
            {
                "analysis_id": row.id,
                "incident_id": row.incident_id,
                "analysis_status": row.analysis_status,
                "model_name": row.model_name,
                "ai_status": row.analysis_result["ai_interpretation"]["status"],
                "detected_category": row.analysis_result["detected_category"],
                "risk_level": row.analysis_result["risk_level"],
                "confidence_level": row.analysis_result["confidence_level"],
                "requires_immediate_human_review": row.analysis_result[
                    "requires_immediate_human_review"
                ],
                "review": _review(row),
                "created_at": row.created_at,
            }
        )
        for row in rows
    ]
    return AnalysisHistory(items=items, total=total, limit=limit, offset=offset)


@router.get(
    "/incidents/{incident_id}/analysis",
    summary="The incident and its latest analysis, or whether one is still running",
    description="For anyone who may view the incident (field workers: their own reports). "
    "Only analyses built within the reader's own visibility are returned. While the automatic "
    "analysis of a new incident runs, `state` is PENDING: poll again after "
    "`poll_after_seconds`. `decision` carries the central agent's latest coordinated decision "
    "visible to the reader, when one has been run.",
)
def incident_analysis(
    incident_id: uuid.UUID, user: CurrentUser, session: DbSession
) -> IncidentAnalysisStatus:
    state = service.analysis_state(session, user, incident_id)
    decision = state.get("decision")
    return IncidentAnalysisStatus.model_validate(
        {
            **state,
            "incident": IncidentOut.model_validate(state["incident"]),
            "analysis": to_response(state["analysis"]) if state["analysis"] else None,
            "poll_after_seconds": POLL_AFTER_SECONDS if state["state"] == "PENDING" else None,
            "decision": decision_endpoint.to_response(decision) if decision else None,
        }
    )


@router.get(
    "/analyses/recent",
    summary="Recently analysed incidents you can see, and analyses still running",
)
def recent_analyses(
    user: CurrentUser,
    session: DbSession,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> RecentAnalyses:
    return RecentAnalyses.model_validate({"items": service.recent(session, user, limit=limit)})


@router.get("/analyses/{analysis_id}", summary="One stored analysis with the report it used")
def get_analysis(analysis_id: uuid.UUID, user: Reviewer, session: DbSession) -> AnalysisResponse:
    return to_response(service.get_analysis(session, user, analysis_id))


@router.post(
    "/analyses/{analysis_id}/review",
    summary="Accept, correct or reject an analysis's classification",
    responses={
        status.HTTP_409_CONFLICT: {"model": ErrorResponse, "description": "Already reviewed"}
    },
)
def review_analysis(
    analysis_id: uuid.UUID, user: Reviewer, session: DbSession, body: AnalysisReviewRequest
) -> AnalysisResponse:
    row = service.review(
        session,
        user,
        analysis_id,
        decision=AnalysisReviewStatus(body.decision),
        corrected_category=body.corrected_category,
        notes=body.notes,
    )
    return to_response(row)


def _escalation_check(request: Request, trigger: EscalationTrigger) -> service.FollowUp | None:
    """The central agent's deterministic escalation check, as a background follow-up."""
    agent = getattr(request.app.state, "decision_agent", None)
    return partial(agent.check_escalation, trigger=trigger) if agent is not None else None


def schedule_analysis(
    request: Request, background: BackgroundTasks, session: Session, incident_id: uuid.UUID
) -> bool:
    """Queue the automatic analysis of a just-submitted incident, followed by the central
    agent's escalation check. Both run after the response has been sent, so the submission is
    never held up; a failure here never fails the submission either (the incident is already
    saved). When no analysis is queued, the escalation check still runs on the report itself.
    Returns whether the analysis was queued."""
    settings = request.app.state.settings
    database = request.app.state.database
    if database is None:
        return False
    if settings.AUTO_ANALYZE_INCIDENTS:
        try:
            service.mark_scheduled(session, incident_id)
        except Exception:  # noqa: BLE001 (the incident is saved; analysis can be requested later)
            logger.exception("Could not schedule the incident analysis")
            session.rollback()
        else:
            background.add_task(
                service.run_scheduled,
                database.session_factory,
                incident_id,
                interpreter=request.app.state.incident_interpreter,
                load_dependencies=partial(get_dependencies, settings),
                followup=_escalation_check(request, EscalationTrigger.ANALYSIS),
            )
            return True
    check = _escalation_check(request, EscalationTrigger.SUBMISSION)
    if check is not None:
        background.add_task(service.run_followup, database.session_factory, incident_id, check)
    return False
