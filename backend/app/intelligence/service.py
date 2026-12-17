"""Incident analysis: understand, classify, trace cascading impacts, assess confidence and risk.

Pipeline (POST /intelligence/incidents/{id}/analyze):

1. Load the incident (404 / 403 as elsewhere); the caller needs SUBMISSION_REVIEW.
2. Shared urban state + dependency graph -> first-order impacts (Phase 08 search).
3. Rule-based classification.                                     deterministic
4. Gemini interpretation of the report text, or a stored one       AI-generated
   for the same report and model (no repeated call), or none.
5. Cascading impacts: GIS, declared dependency chains, rules.      deterministic
6. Confidence (heuristic) and risk (rule points).                   deterministic
7. Store as a new IncidentAnalysis row (history), audit, return.

Each submitted incident is also analysed automatically (`schedule_analysis` /
`run_scheduled`), after the submission has been answered, from the incident department's view
of the data. `analysis_state` tells a reader whether that analysis is pending, finished, failed
or not visible to them; `recent` lists the latest analyses for the dashboard.

The AI interpretation never decides anything: it is reported beside the deterministic result,
and its category is used only when the rules find none (category_source "AI").
"""

import hashlib
import json
import uuid
from collections import Counter
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, sessionmaker

from app.core.exceptions import ConflictError, NotFoundError, UnprocessableError
from app.core.logging import get_logger
from app.core.security import (
    AccessScope,
    AuthenticatedUser,
    Permission,
    can_access_record,
    ensure_record_access,
    scope_filter,
)
from app.gis.dependencies import Dependency
from app.intelligence import assessment, cascade
from app.intelligence.classification import CATEGORY_DEPARTMENT, classify
from app.intelligence.gemini import (
    IncidentInterpretation,
    IncidentInterpreter,
    InterpreterUnavailableError,
    InvalidInterpretationError,
)
from app.models import AgentDecision, AuditLog, Incident, IncidentAnalysis, InfrastructureAsset
from app.models.enums import (
    AnalysisReviewStatus,
    AnalysisStatus,
    EntityType,
    ImpactStatus,
    IncidentCategory,
    ReliabilityStatus,
    RoleCode,
)
from app.schemas.intelligence import AnalysisResult
from app.services import impact_service, incident_service, reports, urban_state

logger = get_logger(__name__)

RULE_BASED_ONLY = "RULE_BASED_ONLY"

# Audit actions that track an incident's analysis.
SCHEDULED = "INCIDENT_ANALYSIS_SCHEDULED"
ANALYZED = "INCIDENT_ANALYZED"
FAILED = "INCIDENT_ANALYSIS_FAILED"
# An automatic analysis not finished after this long is reported as failed (for example, the
# server restarted while it was running).
PENDING_TIMEOUT = timedelta(minutes=5)
# Stands in for "Urban ATC itself" where a user is needed to decide visibility. Never stored:
# automatic runs record requested_by / actor_id as NULL.
AUTOMATED_ANALYSIS_ID = uuid.UUID(int=0)
AI_LABEL = (
    "AI-generated interpretation of the report text only. Not verified; it does not decide "
    "the category, impacts, confidence or risk."
)
DETERMINISTIC_FIELDS = [
    "detected_category (unless category_source is AI)",
    "primary_department",
    "affected_departments",
    "confirmed_impacts",
    "potential_impacts",
    "unverified_impacts",
    "unknown_impacts",
    "risk_level",
    "confidence_level",
    "heuristic_confidence_score",
    "evidence",
]


def visibility_of(user: AuthenticatedUser) -> str:
    return "CITY" if user.scope is AccessScope.CITY else f"DEPARTMENT:{user.department_id}"


def report_snapshot(incident: Incident) -> dict[str, Any]:
    """The report fields analysed (also what is sent to Gemini). No reporter identity, no
    coordinates."""
    return {
        "incident_number": incident.incident_number,
        "title": incident.title,
        "description": incident.description,
        "department": incident.department.code.value,
        "department_name": incident.department.name,
        "incident_type": incident.incident_type,
        "severity": str(incident.severity),
        "situation": str(incident.situation) if incident.situation else None,
        "location_description": incident.location_description,
        "gps_available": incident.location is not None,
        "evidence_count": len(incident.evidence),
        "reported_at": incident.reported_at.isoformat(),
    }


def fingerprint(report: dict[str, Any], model_name: str) -> str:
    data = {k: v for k, v in report.items() if k not in ("incident_number", "reported_at")}
    text = json.dumps({"model": model_name, "report": data}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------------- AI step


def _interpret(
    session: Session,
    incident_id: uuid.UUID,
    interpreter: IncidentInterpreter | None,
    report: dict[str, Any],
    digest: str,
    force_refresh: bool,
) -> dict[str, Any]:
    if interpreter is None:
        return {
            "status": "NOT_CONFIGURED",
            "model_name": None,
            "error": "GEMINI_API_KEY is not set; rule-based analysis only.",
        }
    if not force_refresh:
        previous = session.scalars(
            select(IncidentAnalysis)
            .where(
                IncidentAnalysis.incident_id == incident_id,
                IncidentAnalysis.input_fingerprint == digest,
                IncidentAnalysis.model_name == interpreter.model_name,
                IncidentAnalysis.analysis_status == AnalysisStatus.COMPLETED,
            )
            .order_by(IncidentAnalysis.created_at.desc())
            .limit(1)
        ).first()
        stored = previous and previous.analysis_result.get("ai_interpretation", {}).get("result")
        if previous is not None and stored:
            return {
                "status": "REUSED",
                "model_name": interpreter.model_name,
                "reused_from_analysis_id": str(previous.id),
                "result": IncidentInterpretation.model_validate(stored),
            }
    try:
        result = interpreter.interpret(report)
    except InterpreterUnavailableError as exc:
        logger.warning("Gemini unavailable; rule-based analysis only", extra={"reason": exc.reason})
        return {"status": "UNAVAILABLE", "model_name": interpreter.model_name, "error": exc.reason}
    except InvalidInterpretationError as exc:
        logger.warning("Gemini response rejected", extra={"reason": exc.reason})
        return {
            "status": "INVALID_RESPONSE",
            "model_name": interpreter.model_name,
            "error": exc.reason,
        }
    return {"status": "SUCCEEDED", "model_name": interpreter.model_name, "result": result}


# ------------------------------------------------------------------------------- analysis


def analyze(
    session: Session,
    user: AuthenticatedUser,
    incident_id: uuid.UUID,
    *,
    interpreter: IncidentInterpreter | None,
    dependencies: Sequence[Dependency],
    radius_m: float = 200,
    place_radius_m: float = 500,
    max_depth: int = cascade.DEFAULT_MAX_DEPTH,
    force_refresh: bool = False,
) -> IncidentAnalysis:
    incident = incident_service.get_visible(session, user, incident_id)
    ensure_record_access(user, Permission.SUBMISSION_REVIEW, department_id=incident.department_id)
    return _run(
        session,
        user,
        incident,
        requested_by=user.user_id,
        interpreter=interpreter,
        dependencies=dependencies,
        radius_m=radius_m,
        place_radius_m=place_radius_m,
        max_depth=max_depth,
        force_refresh=force_refresh,
    )


def _run(
    session: Session,
    user: AuthenticatedUser,
    incident: Incident,
    *,
    requested_by: uuid.UUID | None,
    interpreter: IncidentInterpreter | None,
    dependencies: Sequence[Dependency],
    radius_m: float = 200,
    place_radius_m: float = 500,
    max_depth: int = cascade.DEFAULT_MAX_DEPTH,
    force_refresh: bool = False,
) -> IncidentAnalysis:
    """The pipeline itself. `user` decides which records are used (and the visibility the
    result is stored under); `requested_by` is the person who asked, None when automatic."""
    now = datetime.now(UTC)

    first_order = impact_service.potential_impacts(
        session,
        user,
        incident.id,
        radius_m=radius_m,
        place_radius_m=place_radius_m,
        dependencies=dependencies,
    )
    record = first_order["incident"]
    report = report_snapshot(incident)
    report_text = " ".join(
        filter(None, [incident.title, incident.description, incident.location_description])
    )

    classification = classify(
        incident_type=incident.incident_type,
        title=incident.title,
        description=incident.description,
        reported_department=incident.department.code,
    )
    model_name = interpreter.model_name if interpreter else RULE_BASED_ONLY
    digest = fingerprint(report, model_name)
    ai = _interpret(session, incident.id, interpreter, report, digest, force_refresh)
    interpretation: IncidentInterpretation | None = ai.get("result")

    detected, category_source = classification.label, classification.source
    if (
        classification.category is None
        and interpretation is not None
        and interpretation.incident_category != "UNKNOWN"
    ):
        detected, category_source = str(interpretation.incident_category), "AI"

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
            classification=classification,
            report_text=report_text,
            first_order=first_order,
            dependencies=dependencies,
            lookup_assets=lookup,
            max_depth=max_depth,
        )
    )
    impacts = cascade_result["impacts"]
    confidence = assessment.confidence(
        report=report,
        incident_reliability=record["reliability"]["status"],
        incident_updated_at=record["last_updated"],
        impacts=impacts,
        now=now,
    )
    risk = assessment.risk(
        severity=report["severity"],
        situation=report["situation"],
        report_text=report_text,
        impacts=impacts,
        affected_departments=cascade_result["affected_departments"],
        confidence_level=confidence["level"],
    )

    by_status = {s: [i for i in impacts if i["status"] is s] for s in ImpactStatus}
    analysis_id = uuid.uuid4()
    ai_block = {
        "status": ai["status"],
        "label": AI_LABEL,
        "model_name": ai.get("model_name"),
        "reused_from_analysis_id": ai.get("reused_from_analysis_id"),
        "error": ai.get("error"),
        "result": interpretation.model_dump(mode="json") if interpretation else None,
        "notes": _ai_notes(interpretation, classification.category, record),
    }
    result = {
        "analysis_id": analysis_id,
        "incident_id": incident.id,
        "incident_number": incident.incident_number,
        "analyzed_at": now,
        "detected_category": detected,
        "category_source": category_source,
        "classification": {
            "category": classification.label,
            "department": classification.department,
            "source": classification.source,
            "matched_keywords": classification.matched_keywords,
            "explanation": classification.explanation,
            "notes": classification.notes,
        },
        "primary_department": cascade_result["primary_department"],
        "affected_departments": cascade_result["affected_departments"],
        "confirmed_impacts": by_status[ImpactStatus.CONFIRMED],
        "potential_impacts": by_status[ImpactStatus.POTENTIAL],
        "unverified_impacts": by_status[ImpactStatus.UNVERIFIED],
        "unknown_impacts": by_status[ImpactStatus.UNKNOWN],
        "risk_level": risk["level"],
        "risk": risk,
        "confidence_level": confidence["level"],
        "heuristic_confidence_score": confidence["heuristic_score"],
        "confidence": confidence,
        "requires_immediate_human_review": risk["requires_immediate_human_review"],
        "evidence": _evidence(record, report, impacts),
        "missing_information": _missing(report, record, impacts, cascade_result, interpretation),
        "recommended_verification_actions": _actions(record, impacts, risk, interpretation),
        "explanation": _explanation(detected, category_source, impacts, risk, confidence),
        "ai_interpretation": ai_block,
        "result_sources": {
            "deterministic": DETERMINISTIC_FIELDS,
            "ai_generated": [
                "ai_interpretation",
                "missing_information and recommended_verification_actions items with source AI",
            ],
        },
        "sources_used": {
            "report": report,
            "incident_reliability": record["reliability"],
            "infrastructure_by_data_source": dict(
                Counter(
                    i["entity"]["data_source"]
                    for i in impacts
                    if i["source"] == "GIS" and i["entity"]
                )
            ),
            "dependency_config_entries": len(dependencies),
            "asset_radius_m": radius_m,
            "place_radius_m": place_radius_m,
            "max_dependency_depth": max_depth,
            "omitted_relationships": cascade_result["omitted_relationships"],
            "rules_evaluated": cascade_result["rules_evaluated"],
        },
    }
    stored = AnalysisResult.model_validate(result).model_dump(mode="json")

    row = IncidentAnalysis(
        id=analysis_id,
        incident_id=incident.id,
        requested_by=requested_by,
        analysis_result=stored,
        model_name=ai["model_name"] if interpretation else RULE_BASED_ONLY,
        analysis_status=AnalysisStatus.COMPLETED
        if interpretation
        else AnalysisStatus.COMPLETED_WITHOUT_AI,
        input_fingerprint=digest,
        visibility=visibility_of(user),
    )
    session.add(row)
    session.add(
        AuditLog(
            actor_id=requested_by,
            action=ANALYZED,
            entity_type=EntityType.INCIDENT,
            entity_id=incident.id,
            new_values={
                "analysis_id": str(analysis_id),
                "analysis_status": row.analysis_status.value,
                "ai_status": ai["status"],
                "risk_level": str(risk["level"]),
                "confidence_level": str(confidence["level"]),
                "trigger": "REQUEST" if requested_by else "AUTOMATIC",
            },
        )
    )
    session.commit()
    return row


def _ai_notes(
    interpretation: IncidentInterpretation | None,
    rule_category: IncidentCategory | None,
    record: dict[str, Any],
) -> list[str]:
    if interpretation is None:
        return []
    notes = []
    ai_category = interpretation.incident_category
    if ai_category != "UNKNOWN" and rule_category and ai_category != rule_category:
        notes.append(
            f"The AI suggests {ai_category}; the rules found {rule_category.value}. "
            "The rule-based category is used; an administrator can correct it."
        )
    ai_department = interpretation.primary_department
    if ai_department != "UNKNOWN" and ai_department != record["department"]["code"]:
        notes.append(f"The AI suggests {ai_department} as the primary department.")
    return notes


def _evidence(
    record: dict[str, Any], report: dict[str, Any], impacts: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    reliability = record["reliability"]
    evidence = [
        {
            "type": "INCIDENT_REPORT",
            "source": record["data_source"],
            "detail": f"Reported severity {report['severity']}; reliability "
            f"{reliability['status']} ({'; '.join(reliability['reasons'])})",
        }
    ]
    if report["evidence_count"]:
        evidence.append(
            {
                "type": "PHOTO_EVIDENCE",
                "source": record["data_source"],
                "detail": f"{report['evidence_count']} photo(s) attached (not analysed).",
            }
        )
    for impact in impacts:
        if impact["status"] in (ImpactStatus.CONFIRMED, ImpactStatus.POTENTIAL):
            evidence.append(
                {
                    "type": impact["source"],
                    "source": impact["entity"]["data_source"] if impact["entity"] else None,
                    "detail": f"[{impact['impact_id']}] " + " ".join(impact["evidence"]),
                }
            )
    return evidence


def _missing(
    report: dict[str, Any],
    record: dict[str, Any],
    impacts: list[dict[str, Any]],
    cascade_result: dict[str, Any],
    interpretation: IncidentInterpretation | None,
) -> list[dict[str, str]]:
    _, gaps = assessment.completeness(report)
    items = [{"item": gap, "source": "RULE"} for gap in gaps]
    if record["reliability"]["status"] != ReliabilityStatus.VERIFIED:
        items.append({"item": "On-site verification of the incident", "source": "RULE"})
    if not any(i["source"] == "GIS" and i["entity"]["entity_type"] != "PLACE" for i in impacts):
        items.append(
            {"item": "Mapped infrastructure near the incident (none found)", "source": "RULE"}
        )
    if any(i["entity"] and i["entity"]["simulated"] for i in impacts):
        items.append(
            {"item": "Official records for assets shown only as SIMULATED data", "source": "RULE"}
        )
    if cascade_result["omitted_relationships"]:
        items.append(
            {
                "item": "Dependencies outside your access or not in the database "
                f"({cascade_result['omitted_relationships']})",
                "source": "RULE",
            }
        )
    for impact in impacts:
        if impact["status"] is ImpactStatus.UNKNOWN:
            item = f"[{impact['impact_id']}] Unknown: {impact['explanation']}"
            items.append({"item": item, "source": "RULE"})
    if interpretation is not None:
        items += [{"item": text, "source": "AI"} for text in interpretation.missing_information]
    return items


def _actions(
    record: dict[str, Any],
    impacts: list[dict[str, Any]],
    risk: dict[str, Any],
    interpretation: IncidentInterpretation | None,
) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []
    if risk["requires_immediate_human_review"]:
        actions.append(
            {
                "action": "Escalate for immediate human review by the duty officer.",
                "source": "RULE",
                "impact_id": None,
                "reason": risk["explanation"],
                "evidence": [p["detail"] for p in risk["breakdown"]] + risk["floors_applied"],
            }
        )
    reliability = record["reliability"]
    if reliability["status"] != ReliabilityStatus.VERIFIED:
        actions.append(
            {
                "action": "Verify the incident on site (location, extent, photos).",
                "source": "RULE",
                "impact_id": None,
                "reason": f"The incident report is {reliability['status']}, not verified.",
                "evidence": list(reliability["reasons"]),
            }
        )
    seen: set[str] = set()
    for impact in impacts:
        action = impact["verification_action"]
        if action and action not in seen:
            seen.add(action)
            actions.append(
                {
                    "action": action,
                    "source": "RULE",
                    "impact_id": impact["impact_id"],
                    "reason": f"{impact['status']} impact: {impact['explanation']}",
                    "evidence": list(impact["evidence"]),
                }
            )
    if interpretation is not None:
        actions += [
            {
                "action": f"Ask the reporter: {q}",
                "source": "AI",
                "impact_id": None,
                "reason": "The AI interpretation found this missing or unclear in the report.",
                "evidence": [],
            }
            for q in interpretation.clarification_questions
        ]
    return actions


def _explanation(
    category: str,
    category_source: str,
    impacts: list[dict[str, Any]],
    risk: dict[str, Any],
    confidence: dict[str, Any],
) -> str:
    counts = Counter(str(i["status"]) for i in impacts)
    parts = [
        f"Category {category} (from {category_source.lower().replace('_', ' ')}).",
        f"{len(impacts)} possible impact(s): {counts.get('CONFIRMED', 0)} confirmed, "
        f"{counts.get('POTENTIAL', 0)} potential, {counts.get('UNVERIFIED', 0)} unverified, "
        f"{counts.get('UNKNOWN', 0)} unknown.",
        risk["explanation"],
        f"Confidence {confidence['level']} (heuristic score {confidence['heuristic_score']}, "
        "not a probability).",
    ]
    if risk["requires_immediate_human_review"]:
        parts.append("Flagged for immediate human review.")
    return " ".join(parts)


# ------------------------------------------------------------------- history and review


def _visible(user: AuthenticatedUser) -> Any:
    if user.scope is AccessScope.CITY:
        return None
    return IncidentAnalysis.visibility == visibility_of(user)


def history(
    session: Session,
    user: AuthenticatedUser,
    incident_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
) -> tuple[list[IncidentAnalysis], int]:
    incident = incident_service.get_visible(session, user, incident_id)
    ensure_record_access(user, Permission.SUBMISSION_REVIEW, department_id=incident.department_id)
    filters = [IncidentAnalysis.incident_id == incident.id]
    if (clause := _visible(user)) is not None:
        filters.append(clause)
    total = session.scalar(select(func.count()).select_from(IncidentAnalysis).where(*filters))
    rows = session.scalars(
        select(IncidentAnalysis)
        .where(*filters)
        .order_by(IncidentAnalysis.created_at.desc(), IncidentAnalysis.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return list(rows), total or 0


def get_analysis(
    session: Session, user: AuthenticatedUser, analysis_id: uuid.UUID, *, for_update: bool = False
) -> IncidentAnalysis:
    statement = select(IncidentAnalysis).where(IncidentAnalysis.id == analysis_id)
    if for_update:
        statement = statement.with_for_update()
    row = session.scalars(statement).one_or_none()
    if row is None:
        raise NotFoundError("Analysis not found.")
    incident = session.get(Incident, row.incident_id)
    assert incident is not None  # noqa: S101 (foreign key)
    ensure_record_access(user, Permission.SUBMISSION_REVIEW, department_id=incident.department_id)
    if user.scope is not AccessScope.CITY and row.visibility != visibility_of(user):
        # Built from data outside the caller's visibility: do not reveal it.
        raise NotFoundError("Analysis not found.")
    return row


def review(
    session: Session,
    user: AuthenticatedUser,
    analysis_id: uuid.UUID,
    *,
    decision: AnalysisReviewStatus,
    corrected_category: IncidentCategory | None,
    notes: str | None,
) -> IncidentAnalysis:
    row = get_analysis(session, user, analysis_id, for_update=True)
    incident = session.get(Incident, row.incident_id)
    assert incident is not None  # noqa: S101
    reports.ensure_not_own_submission(user, incident.reported_by)
    if row.review_status is not AnalysisReviewStatus.PENDING_REVIEW:
        raise ConflictError("This analysis has already been reviewed.", code="already_reviewed")
    if decision is AnalysisReviewStatus.PENDING_REVIEW:
        raise UnprocessableError("Choose ACCEPTED, CORRECTED or REJECTED.", code="invalid_review")
    if decision is AnalysisReviewStatus.CORRECTED and corrected_category is None:
        raise UnprocessableError(
            "A correction needs corrected_category.", code="correction_needs_category"
        )
    category = corrected_category if decision is AnalysisReviewStatus.CORRECTED else None
    row.review_status = decision
    row.reviewed_by = user.user_id
    row.reviewed_at = datetime.now(UTC)
    row.reviewed_category = category
    row.review_notes = notes
    session.add(
        AuditLog(
            actor_id=user.user_id,
            action="INCIDENT_ANALYSIS_REVIEWED",
            entity_type=EntityType.INCIDENT,
            entity_id=incident.id,
            old_values={"review_status": AnalysisReviewStatus.PENDING_REVIEW.value},
            new_values={
                "analysis_id": str(row.id),
                "review_status": decision.value,
                "reviewed_category": category.value if category else None,
                "category_department": CATEGORY_DEPARTMENT[category].value if category else None,
            },
            description=notes,
        )
    )
    session.commit()
    return row


# --------------------------------------------------------------------- automatic analysis


def department_viewer(incident: Incident) -> AuthenticatedUser:
    """Urban ATC itself, seeing what the incident's department sees: public records and the
    department's own. Automatic analyses are built, and stored, with this visibility, so the
    department's staff can read them and nobody outside it sees its restricted records."""
    department = incident.department
    return AuthenticatedUser(
        user_id=AUTOMATED_ANALYSIS_ID,
        full_name="Urban ATC automatic analysis",
        email="automatic-analysis@urban-atc.invalid",
        role=RoleCode.DEPARTMENT_ADMIN,
        role_name="Automatic analysis",
        department_id=incident.department_id,
        department_code=department.code,
        department_name=department.name,
        is_active=True,
    )


def mark_scheduled(session: Session, incident_id: uuid.UUID) -> None:
    """Record that an automatic analysis was queued (readers see it as PENDING)."""
    session.add(
        AuditLog(
            actor_id=None,
            action=SCHEDULED,
            entity_type=EntityType.INCIDENT,
            entity_id=incident_id,
            new_values={"trigger": "INCIDENT_SUBMITTED"},
        )
    )
    session.commit()


FollowUp = Callable[[Session, uuid.UUID], object]


def run_scheduled(
    session_factory: sessionmaker[Session],
    incident_id: uuid.UUID,
    *,
    interpreter: IncidentInterpreter | None,
    load_dependencies: Callable[[], Sequence[Dependency]],
    followup: FollowUp | None = None,
) -> IncidentAnalysis | None:
    """Background task: analyse a newly submitted incident. Uses its own session (the
    request's is closed by now) and never raises: a failure is logged and audited, and readers
    then see the analysis as FAILED. Then runs `followup` (the central agent's escalation
    check), whether the analysis succeeded or not: a failed analysis must not hold back an
    emergency the report itself shows."""
    result: IncidentAnalysis | None = None
    try:
        with session_factory() as session:
            incident = incident_service.load(session, incident_id)
            result = _run(
                session,
                department_viewer(incident),
                incident,
                requested_by=None,
                interpreter=interpreter,
                dependencies=load_dependencies(),
            )
    except Exception as exc:  # noqa: BLE001 (background task: record, never propagate)
        logger.exception("Automatic incident analysis failed", extra={"incident": str(incident_id)})
        _record_failure(session_factory, incident_id, type(exc).__name__)
    if followup is not None:
        run_followup(session_factory, incident_id, followup)
    return result


def run_followup(
    session_factory: sessionmaker[Session], incident_id: uuid.UUID, followup: FollowUp
) -> None:
    """Background task: `followup(session, incident_id)` in its own session. Never raises."""
    try:
        with session_factory() as session:
            followup(session, incident_id)
    except Exception:  # noqa: BLE001 (background task: log, never propagate)
        logger.exception("Escalation check failed", extra={"incident": str(incident_id)})


def _record_failure(
    session_factory: sessionmaker[Session], incident_id: uuid.UUID, error: str
) -> None:
    try:
        with session_factory() as session:
            session.add(
                AuditLog(
                    actor_id=None,
                    action=FAILED,
                    entity_type=EntityType.INCIDENT,
                    entity_id=incident_id,
                    new_values={"error": error},
                )
            )
            session.commit()
    except Exception:  # noqa: BLE001
        logger.exception(
            "Could not record the failed analysis",
            extra={"incident": str(incident_id)},
        )


# -------------------------------------------------------------- state for the mobile app

AnalysisState = Literal["COMPLETED", "PENDING", "FAILED", "NOT_ANALYSED", "RESTRICTED"]


def derive_state(
    *,
    has_visible: bool,
    any_analysis: bool,
    last_action: str | None,
    last_at: datetime | None,
    now: datetime,
) -> tuple[AnalysisState, str]:
    """Where the reader's view of an incident's analysis stands. `last_action` / `last_at`:
    the newest SCHEDULED, ANALYZED or FAILED audit entry for the incident."""
    if has_visible:
        return "COMPLETED", "Analysis completed. It is advisory until an administrator reviews it."
    if last_action == SCHEDULED and last_at is not None:
        if now - last_at <= PENDING_TIMEOUT:
            return "PENDING", "Urban ATC is analysing this incident. This takes under a minute."
        return "FAILED", "The automatic analysis did not finish. It can be run again."
    if last_action == FAILED:
        return "FAILED", "The automatic analysis could not be completed. It can be run again."
    if any_analysis:
        return (
            "RESTRICTED",
            "An analysis exists, but it was built from records outside your access, so it is "
            "not shown to you.",
        )
    return "NOT_ANALYSED", "This incident has not been analysed yet."


def can_request_analysis(user: AuthenticatedUser, incident: Incident) -> bool:
    return user.has_permission(Permission.SUBMISSION_REVIEW) and can_access_record(
        user, department_id=incident.department_id
    )


def _last_event(session: Session, incident_id: uuid.UUID) -> AuditLog | None:
    return session.scalars(
        select(AuditLog)
        .where(
            AuditLog.entity_type == EntityType.INCIDENT,
            AuditLog.entity_id == incident_id,
            AuditLog.action.in_((SCHEDULED, ANALYZED, FAILED)),
        )
        .order_by(AuditLog.id.desc())
        .limit(1)
    ).first()


def analysis_state(
    session: Session,
    user: AuthenticatedUser,
    incident_id: uuid.UUID,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """The incident (for anyone who may view it: field workers their own reports), its
    latest analysis visible to the reader (or why there is none), and the central agent's
    latest decision visible to the reader."""
    incident = incident_service.get_visible(session, user, incident_id)
    filters = [IncidentAnalysis.incident_id == incident.id]
    if (clause := _visible(user)) is not None:
        filters.append(clause)
    latest = session.scalars(
        select(IncidentAnalysis)
        .where(*filters)
        .order_by(IncidentAnalysis.created_at.desc(), IncidentAnalysis.id)
        .limit(1)
    ).first()
    any_analysis = latest is not None or bool(
        session.scalar(
            select(func.count())
            .select_from(IncidentAnalysis)
            .where(IncidentAnalysis.incident_id == incident.id)
        )
    )
    event = _last_event(session, incident.id)
    decision_filters = [AgentDecision.incident_id == incident.id]
    if user.scope is not AccessScope.CITY:
        decision_filters.append(AgentDecision.visibility == visibility_of(user))
    # The central agent's latest decision built within the reader's visibility (Phase 11).
    decision = session.scalars(
        select(AgentDecision)
        .where(*decision_filters)
        .order_by(AgentDecision.created_at.desc(), AgentDecision.id)
        .limit(1)
    ).first()
    state, message = derive_state(
        has_visible=latest is not None,
        any_analysis=any_analysis,
        last_action=event.action if event else None,
        last_at=event.created_at if event else None,
        now=now or datetime.now(UTC),
    )
    return {
        "incident": incident,
        "state": state,
        "message": message,
        "analysis": latest,
        "last_event_at": event.created_at if event else None,
        "can_request_analysis": can_request_analysis(user, incident),
        "decision": decision,
    }


def _completed_item(row: IncidentAnalysis, incident: Incident) -> dict[str, Any]:
    result = row.analysis_result
    others = [
        d["department"]
        for d in result["affected_departments"]
        if d["status"] != ImpactStatus.UNKNOWN.value
    ]
    departments = [result["primary_department"], *sorted(set(others))]
    return {
        "incident_id": incident.id,
        "incident_number": incident.incident_number,
        "title": incident.title,
        "department": incident.department.code,
        "incident_status": incident.status,
        "state": "COMPLETED",
        "analysis_id": row.id,
        "analysis_status": row.analysis_status,
        "ai_status": result["ai_interpretation"]["status"],
        "review_status": row.review_status,
        "risk_level": result["risk_level"],
        "confidence_level": result["confidence_level"],
        "requires_immediate_human_review": result["requires_immediate_human_review"],
        "affected_departments": departments,
        "updated_at": row.created_at,
    }


def _pending_item(incident: Incident, scheduled_at: datetime) -> dict[str, Any]:
    return {
        "incident_id": incident.id,
        "incident_number": incident.incident_number,
        "title": incident.title,
        "department": incident.department.code,
        "incident_status": incident.status,
        "state": "PENDING",
        "analysis_id": None,
        "analysis_status": None,
        "ai_status": None,
        "review_status": None,
        "risk_level": None,
        "confidence_level": None,
        "requires_immediate_human_review": None,
        "affected_departments": [],
        "updated_at": scheduled_at,
    }


def recent(
    session: Session,
    user: AuthenticatedUser,
    *,
    limit: int,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Newest first: incidents in the reader's scope with an automatic analysis still running,
    and the latest visible analysis of each analysed incident."""
    now = now or datetime.now(UTC)
    in_scope = scope_filter(
        user, department_column=Incident.department_id, owner_columns=[Incident.reported_by]
    )
    filters = [in_scope]
    if (clause := _visible(user)) is not None:
        filters.append(clause)
    ranked = (
        select(
            IncidentAnalysis.id.label("analysis_id"),
            func.row_number()
            .over(
                partition_by=IncidentAnalysis.incident_id,
                order_by=(IncidentAnalysis.created_at.desc(), IncidentAnalysis.id),
            )
            .label("position"),
        )
        .join(Incident, Incident.id == IncidentAnalysis.incident_id)
        .where(*filters)
        .subquery()
    )
    completed = session.execute(
        select(IncidentAnalysis, Incident)
        .join(ranked, ranked.c.analysis_id == IncidentAnalysis.id)
        .join(Incident, Incident.id == IncidentAnalysis.incident_id)
        .options(joinedload(Incident.department))
        .where(ranked.c.position == 1)
        .order_by(IncidentAnalysis.created_at.desc(), IncidentAnalysis.id)
        .limit(limit)
    ).all()

    # Incidents whose newest analysis event, within the timeout, is still SCHEDULED.
    last_event = (
        select(AuditLog.entity_id.label("incident_id"), func.max(AuditLog.id).label("event_id"))
        .where(
            AuditLog.entity_type == EntityType.INCIDENT,
            AuditLog.action.in_((SCHEDULED, ANALYZED, FAILED)),
            AuditLog.created_at >= now - PENDING_TIMEOUT,
        )
        .group_by(AuditLog.entity_id)
        .subquery()
    )
    pending = session.execute(
        select(Incident, AuditLog.created_at)
        .join(last_event, last_event.c.incident_id == Incident.id)
        .join(AuditLog, AuditLog.id == last_event.c.event_id)
        .options(joinedload(Incident.department))
        .where(in_scope, AuditLog.action == SCHEDULED)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
    ).all()

    items = [_pending_item(incident, at) for incident, at in pending]
    items += [_completed_item(row, incident) for row, incident in completed]
    items.sort(key=lambda item: item["updated_at"], reverse=True)
    return items[:limit]
