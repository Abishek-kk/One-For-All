"""Uncertainty (confidence) and risk assessment: transparent rules with documented weights.

The confidence score is a PROTOTYPE HEURISTIC between 0 and 1: a weighted sum of the factors
below. It is not a probability and has not been calibrated against outcomes.

    factor                       weight  values
    report_completeness           0.25   description >= 30 chars 0.3, location description
                                         0.2, GPS 0.2, photo evidence 0.2, situation 0.1
    incident_verification         0.20   VERIFIED 1.0, UNVERIFIED 0.4, OUTDATED 0.2, other 0
    infrastructure_data_quality   0.20   mean over nearby assets: VERIFIED 1.0, UNVERIFIED 0.6,
                                         OUTDATED 0.3, SIMULATED 0, UNKNOWN 0 (none found: 0)
    dependency_support            0.15   mean over dependency chains: CONFIRMED 1.0, ASSUMED
                                         0.4, SIMULATED 0 (no chains, proximity only: 0.3)
    data_freshness                0.10   incident updated <= 24 h 1.0, <= 7 days 0.6, older 0.2
    impact_evidence               0.10   share of rule impacts whose condition is reported
                                         (no rule fired: 0.5)

    INSUFFICIENT_DATA  no GPS location, or report completeness < 0.4
    HIGH               score >= 0.70, and the incident is VERIFIED (cap otherwise: MEDIUM)
    (cap)              at most LOW when every nearby asset is SIMULATED
    MEDIUM             score >= 0.45
    LOW                otherwise

Risk is a points total (advisory, never an operational decision):

    severity               LOW 0, MEDIUM 1, HIGH 2, CRITICAL 3
    other departments      +1 per department with a confirmed/potential/unverified impact (max 3)
    critical facilities    hospital nearby +2, school or college nearby +1 (max 2)
    confirmed impacts      +1 each (max 2)
    confirmed dependency   +1 if a CONFIRMED dependency chain reaches another asset
    time sensitivity       situation ESCALATING +2, ONGOING +1
    emergency words        +3 (fire, explosion, electrocution, live wire, injury...)

    LOW <= 2, MEDIUM 3-4, HIGH 5-7, CRITICAL >= 8. Severity CRITICAL or emergency words: at
    least HIGH. Weak evidence never lowers the risk (safety first); it marks the result
    provisional. CRITICAL, CRITICAL severity or emergency words: immediate human review.
"""

import re
from datetime import datetime
from typing import Any

from app.models.enums import (
    ConfidenceLevel,
    ImpactStatus,
    IncidentSituation,
    PlaceCategory,
    RelationshipBasis,
    ReliabilityStatus,
    RiskLevel,
    Severity,
)

WEIGHTS = {
    "report_completeness": 0.25,
    "incident_verification": 0.20,
    "infrastructure_data_quality": 0.20,
    "dependency_support": 0.15,
    "data_freshness": 0.10,
    "impact_evidence": 0.10,
}
SCORE_LABEL = "Prototype heuristic score (weighted rules), not a calibrated probability."
HIGH_THRESHOLD, MEDIUM_THRESHOLD = 0.70, 0.45

_VERIFICATION = {
    ReliabilityStatus.VERIFIED: 1.0,
    ReliabilityStatus.UNVERIFIED: 0.4,
    ReliabilityStatus.OUTDATED: 0.2,
}
_ASSET_QUALITY = {
    ReliabilityStatus.VERIFIED: 1.0,
    ReliabilityStatus.UNVERIFIED: 0.6,
    ReliabilityStatus.OUTDATED: 0.3,
}
_BASIS = {RelationshipBasis.CONFIRMED: 1.0, RelationshipBasis.ASSUMED: 0.4}

SEVERITY_POINTS = {Severity.LOW: 0, Severity.MEDIUM: 1, Severity.HIGH: 2, Severity.CRITICAL: 3}
SITUATION_POINTS = {IncidentSituation.ESCALATING: 2, IncidentSituation.ONGOING: 1}
EMERGENCY_WORDS = (
    "fire",
    "smoke",
    "explosion",
    "explode",
    "electrocut",
    "shock",
    "live wire",
    "injur",
    "casualt",
    "trapped",
    "drown",
    "gas leak",
    "collapse",
)


def completeness(report: dict[str, Any]) -> tuple[float, list[str]]:
    """Score in [0, 1] and what is missing."""
    parts = [
        (0.3, len(report.get("description") or "") >= 30, "A fuller description of the problem"),
        (0.2, bool(report.get("location_description")), "A description of the location"),
        (0.2, report.get("gps_available", False), "A GPS location"),
        (0.2, (report.get("evidence_count") or 0) > 0, "Photo evidence"),
        (0.1, bool(report.get("situation")), "Whether the situation is escalating or contained"),
    ]
    score = sum(weight for weight, present, _ in parts if present)
    return round(score, 2), [label for _, present, label in parts if not present]


def confidence(
    *,
    report: dict[str, Any],
    incident_reliability: str,
    incident_updated_at: datetime,
    impacts: list[dict[str, Any]],
    now: datetime,
) -> dict[str, Any]:
    complete, _ = completeness(report)
    assets = [i for i in impacts if i["source"] == "GIS" and i["entity"]["entity_type"] != "PLACE"]
    chains = [i for i in impacts if i["source"] == "DEPENDENCY_CONFIG"]
    rules = [i for i in impacts if i["source"] == "RULE"]

    def mean(values: list[float], empty: float) -> float:
        return sum(values) / len(values) if values else empty

    age_hours = (now - incident_updated_at).total_seconds() / 3600
    factors = {
        "report_completeness": complete,
        "incident_verification": _VERIFICATION.get(ReliabilityStatus(incident_reliability), 0.0),
        "infrastructure_data_quality": mean(
            [_ASSET_QUALITY.get(i["entity"]["reliability_status"], 0.0) for i in assets], 0.0
        ),
        "dependency_support": mean([_BASIS.get(i["basis"], 0.0) for i in chains], 0.3),
        "data_freshness": 1.0 if age_hours <= 24 else 0.6 if age_hours <= 24 * 7 else 0.2,
        "impact_evidence": mean(
            [0.0 if i["status"] is ImpactStatus.UNKNOWN else 1.0 for i in rules], 0.5
        ),
    }
    score = round(sum(WEIGHTS[name] * value for name, value in factors.items()), 2)

    reasons: list[str] = []
    if not report.get("gps_available"):
        level = ConfidenceLevel.INSUFFICIENT_DATA
        reasons.append("The incident has no GPS location, so nothing nearby could be measured.")
    elif complete < 0.4:
        level = ConfidenceLevel.INSUFFICIENT_DATA
        reasons.append("The report is too incomplete to assess (completeness below 0.4).")
    elif score >= HIGH_THRESHOLD:
        level = ConfidenceLevel.HIGH
    elif score >= MEDIUM_THRESHOLD:
        level = ConfidenceLevel.MEDIUM
    else:
        level = ConfidenceLevel.LOW
    if level is ConfidenceLevel.HIGH and incident_reliability != ReliabilityStatus.VERIFIED:
        level = ConfidenceLevel.MEDIUM
        reasons.append("Capped at MEDIUM: the incident itself is not verified.")
    if (
        assets
        and all(i["entity"]["simulated"] for i in assets)
        and level in (ConfidenceLevel.HIGH, ConfidenceLevel.MEDIUM)
    ):
        level = ConfidenceLevel.LOW
        reasons.append("Capped at LOW: all nearby infrastructure is SIMULATED sample data.")
    if not assets:
        reasons.append("No mapped infrastructure was found near the incident.")
    if any(i["entity"]["simulated"] for i in impacts if i.get("entity")):
        reasons.append("Some infrastructure is SIMULATED sample data and counts for nothing.")
    return {
        "level": level,
        "heuristic_score": score,
        "score_label": SCORE_LABEL,
        "factors": {
            name: {"value": round(value, 2), "weight": WEIGHTS[name]}
            for name, value in factors.items()
        },
        "reasons": reasons,
    }


def emergency_words(text: str) -> list[str]:
    return [w for w in EMERGENCY_WORDS if re.search(rf"\b{re.escape(w)}", text, re.IGNORECASE)]


def risk(
    *,
    severity: str,
    situation: str | None,
    report_text: str,
    impacts: list[dict[str, Any]],
    affected_departments: list[dict[str, Any]],
    confidence_level: ConfidenceLevel,
) -> dict[str, Any]:
    points: list[dict[str, Any]] = []

    def add(rule: str, value: int, detail: str) -> None:
        if value:
            points.append({"rule": rule, "points": value, "detail": detail})

    add("severity", SEVERITY_POINTS[Severity(severity)], f"Reported severity {severity}.")
    others = [
        d["department"] for d in affected_departments if d["status"] is not ImpactStatus.UNKNOWN
    ]
    add(
        "other_departments",
        min(len(others), 3),
        f"Other departments possibly affected: {', '.join(others)}." if others else "",
    )
    places = [i["entity"] for i in impacts if i["entity"] and i["entity"]["entity_type"] == "PLACE"]
    hospitals = [p["name"] for p in places if p["category"] == PlaceCategory.HOSPITAL]
    schools = [
        p["name"] for p in places if p["category"] in (PlaceCategory.SCHOOL, PlaceCategory.COLLEGE)
    ]
    add(
        "critical_facilities",
        min((2 if hospitals else 0) + (1 if schools else 0), 2),
        "Nearby: " + ", ".join(hospitals + schools) + ".",
    )
    confirmed = [i for i in impacts if i["status"] is ImpactStatus.CONFIRMED]
    add("confirmed_impacts", min(len(confirmed), 2), f"{len(confirmed)} confirmed impact(s).")
    confirmed_chain = any(
        i["source"] == "DEPENDENCY_CONFIG" and i["basis"] is RelationshipBasis.CONFIRMED
        for i in impacts
    )
    add(
        "confirmed_dependency",
        1 if confirmed_chain else 0,
        "A confirmed dependency links a nearby asset to another asset.",
    )
    situation_points = SITUATION_POINTS.get(IncidentSituation(situation), 0) if situation else 0
    add("time_sensitivity", situation_points, f"Situation reported as {situation}.")
    emergency = emergency_words(report_text)
    add("emergency_words", 3 if emergency else 0, f"The report mentions: {', '.join(emergency)}.")

    total = sum(p["points"] for p in points)
    level = (
        RiskLevel.CRITICAL
        if total >= 8
        else RiskLevel.HIGH
        if total >= 5
        else RiskLevel.MEDIUM
        if total >= 3
        else RiskLevel.LOW
    )
    floors: list[str] = []
    if (severity == Severity.CRITICAL or emergency) and level in (RiskLevel.LOW, RiskLevel.MEDIUM):
        level = RiskLevel.HIGH
        floors.append("Raised to HIGH: critical severity or emergency words in the report.")
    review = level is RiskLevel.CRITICAL or severity == Severity.CRITICAL or bool(emergency)
    provisional = confidence_level in (ConfidenceLevel.LOW, ConfidenceLevel.INSUFFICIENT_DATA)
    explanation = f"{level} risk from {total} rule point(s)" + (
        ": " + "; ".join(p["detail"] for p in points) if points else "."
    )
    if provisional:
        explanation += (
            " Provisional: evidence is weak, so the level is not lowered but must be confirmed."
        )
    return {
        "level": level,
        "points": total,
        "breakdown": points,
        "floors_applied": floors,
        "emergency_indicators": emergency,
        "provisional": provisional,
        "requires_immediate_human_review": review,
        "explanation": explanation,
        "note": "Advisory rule-based assessment. No operational decision is taken automatically.",
    }
