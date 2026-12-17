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

The AI interpretation never decides anything: it is reported beside the deterministic result,
and its category is used only when the rules find none (category_source "AI").
"""

import hashlib
import json
import uuid
from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, UnprocessableError
from app.core.logging import get_logger
from app.core.security import (
    AccessScope,
    AuthenticatedUser,
    Permission,
    ensure_record_access,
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
from app.models import AuditLog, Incident, IncidentAnalysis, InfrastructureAsset
from app.models.enums import (
    AnalysisReviewStatus,
    AnalysisStatus,
    EntityType,
    ImpactStatus,
    IncidentCategory,
    ReliabilityStatus,
)
from app.schemas.intelligence import AnalysisResult
from app.services import impact_service, incident_service, reports, urban_state

logger = get_logger(__name__)

RULE_BASED_ONLY = "RULE_BASED_ONLY"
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
        requested_by=user.user_id,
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
            actor_id=user.user_id,
            action="INCIDENT_ANALYZED",
            entity_type=EntityType.INCIDENT,
            entity_id=incident.id,
            new_values={
                "analysis_id": str(analysis_id),
                "analysis_status": row.analysis_status.value,
                "ai_status": ai["status"],
                "risk_level": str(risk["level"]),
                "confidence_level": str(confidence["level"]),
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
            }
        )
    if record["reliability"]["status"] != ReliabilityStatus.VERIFIED:
        actions.append(
            {
                "action": "Verify the incident on site (location, extent, photos).",
                "source": "RULE",
                "impact_id": None,
            }
        )
    seen: set[str] = set()
    for impact in impacts:
        action = impact["verification_action"]
        if action and action not in seen:
            seen.add(action)
            actions.append({"action": action, "source": "RULE", "impact_id": impact["impact_id"]})
    if interpretation is not None:
        actions += [
            {"action": f"Ask the reporter: {q}", "source": "AI", "impact_id": None}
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
