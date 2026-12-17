"""Multi-incident prioritisation: a transparent, configurable weighted score (pure, no I/O).

The central agent (UrbanATCDecisionAgent.prioritise_incidents) evaluates every open incident in
the caller's scope together and ranks them. Only what is already recorded is used: the incident
itself, its latest stored analysis (Phases 09-10) and the central agent's latest decision
(Phase 11). Nothing is estimated or filled in: missing evidence is UNKNOWN.

SCORE (0-100) = 100 x sum(weight x value) / sum(weights), with a value in [0, 1] per factor.
It is a relative ordering score from fixed, documented rules. It is NOT a probability, a risk
estimate or a calibrated measure. Default weights (configurable, see PriorityConfig):

  factor                       weight  value
  severity                       15    reported severity LOW 0, MEDIUM 0.33, HIGH 0.67,
                                       CRITICAL 1.0
  human_safety                   25    1.0 emergency indicators in the report (fire, live wire,
                                       injury...); 0.75 a life-safety cross-department rule
                                       backed by real data (water near electrical equipment,
                                       digging near power cables, dark traffic signals) or a
                                       life-safety conflict in the agent's current decision;
                                       0.5 a public-hazard category (its department playbook has
                                       a life-safety action); 0 none of these in an analysis.
                                       Not analysed and no emergency words: UNKNOWN
  affected_population            10    no population data source exists yet: UNKNOWN. When a
                                       source provides a count: >=10000 1.0, >=1000 0.75,
                                       >=100 0.5, >0 0.25
  critical_facilities            15    hospital within 200 m 1.0, farther 0.8; school, college
                                       or public facility within 200 m 0.6, farther 0.4; none
                                       found 0. No analysis or no places dataset: UNKNOWN
  cross_department               10    other departments the central agent would involve as
                                       COORDINATING (impact backed by real data; proximity alone
                                       never counts): 1 0.5, 2 0.75, 3+ 1.0
  urgency                        15    situation ESCALATING 1.0, ONGOING 0.6, CONTAINED 0.2,
                                       RESOLVED 0; +0.25 waiting for review over 24 h; +0.25
                                       planned work overlapping it soon (agent decision)
  infrastructure_dependencies    10    declared dependency chains with CONFIRMED basis and real
                                       data: 1 0.5, 2 0.75, 3+ 1.0. No dependency configuration:
                                       UNKNOWN

KNOWN factors count fully. PARTIAL factors count what is known; what is missing (an unreported
situation, a department or dependency resting only on simulated or assumed data) only raises
`score_upper`. UNKNOWN factors add nothing to `score` and their full weight to `score_upper`, the
score the incident would reach if every unknown were at its maximum.

LEVEL from the score: CRITICAL >= 60, HIGH >= 40, MEDIUM >= 20, LOW below (configurable).
Safety rules can only raise it, never lower it:

  LIFE_THREAT          emergency indicators and (severity CRITICAL or ESCALATING)  -> CRITICAL
  EMERGENCY_INDICATORS emergency indicators in the report                          -> HIGH
  LIFE_SAFETY_RISK     a life-safety rule backed by real data, or a life-safety
                       conflict in the central agent's current decision            -> HIGH
  IMMEDIATE_REVIEW     the analysis requires immediate human review                -> HIGH
  CRITICAL_SEVERITY    reported severity CRITICAL                                  -> HIGH
  UNKNOWN_SAFETY       human safety UNKNOWN (a risk cannot be ruled out)           -> MEDIUM

DATA RELIABILITY AND FRESHNESS do not add or remove points: weak evidence must not push an
emergency down the list (the analysis applies the same rule to risk). They work in two ways:
(1) evidence that is simulated, assumed, rejected by an administrator or malformed is not
counted (it can only raise score_upper); (2) they set the RANKING CONFIDENCE, a weighted
heuristic (not a probability):

  report_verification  0.25   incident verified by an administrator 1.0, not yet 0.4
  analysis_quality     0.30   by the analysis's confidence HIGH 1.0, MEDIUM 0.7, LOW 0.4,
                              INSUFFICIENT_DATA 0.1, none 0; halved when the incident changed
                              after the analysis
  data_freshness       0.20   incident updated <= 24 h 1.0, <= 7 days 0.6, older 0.2
  evidence_coverage    0.25   share of the factor weight that is known (PARTIAL counts half)

  INSUFFICIENT_DATA when coverage < 0.4; HIGH >= 0.70 (only for a verified incident,
  otherwise capped at MEDIUM), MEDIUM >= 0.45, LOW below.

DATA ISSUES: every entry lists what is MISSING (no evidence), OUTDATED (changed since, or old)
or UNRELIABLE (unverified, simulated, rejected, low confidence) and the factors it affects,
with the points at stake (how far the score could rise if it were known).

RANKING: effective level (an administrator's override, else the computed level; CRITICAL
first), then human safety (the factor's known value: human safety risks come first within a
level), then score, then score_upper (more that could still raise it), then reported earlier
(waiting longer), then incident number. Every entry states why it ranks above the next and
below the previous one.
"""

import hashlib
import json
import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from app.core.logging import get_logger
from app.intelligence import assessment, decision_rules
from app.models.enums import (
    ConfidenceLevel,
    ImpactStatus,
    IncidentSituation,
    PriorityLevel,
    RelationshipBasis,
    Severity,
)

logger = get_logger(__name__)

VERSION = "1.1"
SCORE_NOTE = (
    "Relative priority score from 0 to 100: a weighted sum of the factors with fixed, "
    "configurable weights. It orders incidents against each other. It is not a probability, a "
    "risk estimate or a calibrated measure."
)
CONFIDENCE_NOTE = "Heuristic ranking confidence from weighted rules, not a probability."

# (name, label), in display order.
FACTORS: tuple[tuple[str, str], ...] = (
    ("severity", "Incident severity"),
    ("human_safety", "Human safety risk"),
    ("affected_population", "Affected population"),
    ("critical_facilities", "Critical facility impact"),
    ("cross_department", "Cross-department impact"),
    ("urgency", "Urgency and time sensitivity"),
    ("infrastructure_dependencies", "Verified infrastructure dependencies"),
)
LABELS = dict(FACTORS)
DEFAULT_WEIGHTS: dict[str, float] = {
    "severity": 15,
    "human_safety": 25,
    "affected_population": 10,
    "critical_facilities": 15,
    "cross_department": 10,
    "urgency": 15,
    "infrastructure_dependencies": 10,
}
DEFAULT_THRESHOLDS: dict[str, float] = {"critical": 60, "high": 40, "medium": 20}
DEFAULT_CONFIDENCE_WEIGHTS: dict[str, float] = {
    "report_verification": 0.25,
    "analysis_quality": 0.30,
    "data_freshness": 0.20,
    "evidence_coverage": 0.25,
}

L = PriorityLevel
LEVEL_ORDER = [L.CRITICAL, L.HIGH, L.MEDIUM, L.LOW]
LEVEL_RANK = {level: index for index, level in enumerate(LEVEL_ORDER)}

SEVERITY_VALUES = {
    Severity.LOW: 0.0,
    Severity.MEDIUM: 1 / 3,
    Severity.HIGH: 2 / 3,
    Severity.CRITICAL: 1.0,
}
SITUATION_VALUES = {
    IncidentSituation.ESCALATING: 1.0,
    IncidentSituation.ONGOING: 0.6,
    IncidentSituation.CONTAINED: 0.2,
    IncidentSituation.RESOLVED: 0.0,
}
NEAR_FACILITY_M = 200.0
REVIEW_OVERDUE = timedelta(hours=24)
URGENCY_BONUS = 0.25
ANALYSIS_CONFIDENCE = {
    ConfidenceLevel.HIGH: 1.0,
    ConfidenceLevel.MEDIUM: 0.7,
    ConfidenceLevel.LOW: 0.4,
    ConfidenceLevel.INSUFFICIENT_DATA: 0.1,
}
STALE_AFTER = timedelta(days=7)
# Factors that need the incident's analysis.
ANALYSIS_FACTORS = (
    "human_safety",
    "critical_facilities",
    "cross_department",
    "infrastructure_dependencies",
)
# Statuses of incidents an administrator has verified (ACTIVE lifecycle).
VERIFIED_STATUSES = {"VERIFIED", "ANALYZING", "PLAN_PENDING", "APPROVED", "IN_PROGRESS"}
SUPPORTED = (ImpactStatus.CONFIRMED, ImpactStatus.POTENTIAL)

# Reused from the central agent's rules, so both always agree.
LIFE_SAFETY_RULES = frozenset(
    rule
    for rule, (_, _, criterion, _) in decision_rules.CROSS_DEPARTMENT.items()
    if criterion == "LIFE_SAFETY"
)
HAZARD_CATEGORIES = frozenset(
    str(category)
    for category, plays in decision_rules.DEPARTMENT_PLAYBOOKS.items()
    if any(play.criterion == "LIFE_SAFETY" for play in plays)
)
CRITICAL_PLACES = frozenset(str(c) for c in decision_rules.CRITICAL_PLACES)
SENSITIVE_PLACES = frozenset(str(c) for c in decision_rules.SENSITIVE_PLACES)


# ------------------------------------------------------------------------- configuration


class PriorityConfig(BaseModel):
    """Weights and thresholds. Partial overrides come from the PRIORITY_WEIGHTS and
    PRIORITY_THRESHOLDS settings (JSON); the rest keep their defaults."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    weights: dict[str, float] = dict(DEFAULT_WEIGHTS)
    thresholds: dict[str, float] = dict(DEFAULT_THRESHOLDS)
    confidence_weights: dict[str, float] = dict(DEFAULT_CONFIDENCE_WEIGHTS)

    @field_validator("weights")
    @classmethod
    def _check_weights(cls, value: dict[str, float]) -> dict[str, float]:
        return _check_named("weight", value, DEFAULT_WEIGHTS)

    @field_validator("confidence_weights")
    @classmethod
    def _check_confidence(cls, value: dict[str, float]) -> dict[str, float]:
        return _check_named("confidence weight", value, DEFAULT_CONFIDENCE_WEIGHTS)

    @model_validator(mode="after")
    def _check_thresholds(self) -> "PriorityConfig":
        if set(self.thresholds) != set(DEFAULT_THRESHOLDS):
            raise ValueError("thresholds must be exactly: critical, high, medium")
        t = self.thresholds
        if not 0 < t["medium"] < t["high"] < t["critical"] <= 100:
            raise ValueError("thresholds must satisfy 0 < medium < high < critical <= 100")
        return self

    @classmethod
    def from_overrides(
        cls,
        weights: dict[str, float] | None = None,
        thresholds: dict[str, float] | None = None,
    ) -> "PriorityConfig":
        """Defaults with the given entries replaced. Raises ValueError when invalid."""
        unknown = set(weights or {}) - set(DEFAULT_WEIGHTS)
        unknown |= {f"threshold {k}" for k in set(thresholds or {}) - set(DEFAULT_THRESHOLDS)}
        if unknown:
            raise ValueError(f"Unknown prioritisation setting(s): {', '.join(sorted(unknown))}")
        return cls(
            weights={**DEFAULT_WEIGHTS, **(weights or {})},
            thresholds={**DEFAULT_THRESHOLDS, **(thresholds or {})},
        )

    @property
    def fingerprint(self) -> str:
        text = json.dumps(self.model_dump(), sort_keys=True)
        return hashlib.sha256(text.encode()).hexdigest()[:16]

    def describe(self) -> dict[str, Any]:
        return {**self.model_dump(), "fingerprint": self.fingerprint, "version": VERSION}


def _check_named(
    kind: str, value: dict[str, float], expected: dict[str, float]
) -> dict[str, float]:
    if set(value) != set(expected):
        raise ValueError(f"{kind}s must be given for exactly: {', '.join(expected)}")
    if any(v < 0 for v in value.values()):
        raise ValueError(f"{kind}s must not be negative")
    if not sum(value.values()) > 0:
        raise ValueError(f"at least one {kind} must be above 0")
    return {name: float(value[name]) for name in expected}


def level_for(score: float, thresholds: dict[str, float]) -> PriorityLevel:
    if score >= thresholds["critical"]:
        return L.CRITICAL
    if score >= thresholds["high"]:
        return L.HIGH
    if score >= thresholds["medium"]:
        return L.MEDIUM
    return L.LOW


# ---------------------------------------------------------------------------- the input


@dataclass(slots=True)
class PriorityEvidence:
    """What is recorded about one incident. `analysis` and `decision` are the stored results,
    only when usable (complete, visible to the caller, not rejected; the decision not older
    than the incident's last change); the reasons when not are in `analysis_notes`."""

    incident_id: uuid.UUID
    incident_number: str
    title: str
    department: str
    status: str
    severity: str
    situation: str | None
    reported_at: datetime
    updated_at: datetime
    report_text: str
    analysis_state: str = "NOT_ANALYSED"
    analysis: dict[str, Any] | None = None
    analysis_id: uuid.UUID | None = None
    analysis_stale: bool = False
    analysis_notes: list[str] = field(default_factory=list)
    decision: dict[str, Any] | None = None
    decision_id: uuid.UUID | None = None
    duplicates: list[str] = field(default_factory=list)
    department_id: uuid.UUID | None = None
    # Missing, outdated or unreliable inputs found while gathering (kind, subject, detail,
    # affects); the factors add their own in `evaluate`.
    data_issues: list[dict[str, Any]] = field(default_factory=list)
    # Data sources the run checked once for every incident.
    places_dataset: bool = True
    population: int | None = None
    population_source: str | None = None


@dataclass(slots=True)
class Factor:
    name: str
    status: str  # KNOWN, PARTIAL, UNKNOWN
    value: float | None
    upper: float
    sources: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    explanation: str = ""
    unknown_reason: str | None = None


def _known(
    name: str, value: float, explanation: str, sources: Iterable[str], evidence: Iterable[str] = ()
) -> Factor:
    return Factor(name, "KNOWN", value, value, list(sources), list(evidence), explanation)


def _unknown(name: str, reason: str, sources: Iterable[str] = ()) -> Factor:
    return Factor(name, "UNKNOWN", None, 1.0, list(sources), [], reason, unknown_reason=reason)


def _partial(
    name: str,
    value: float,
    upper: float,
    explanation: str,
    missing: str,
    sources: Iterable[str],
    evidence: Iterable[str] = (),
) -> Factor:
    if upper <= value:
        return _known(name, value, explanation, sources, evidence)
    return Factor(
        name, "PARTIAL", value, upper, list(sources), list(evidence), explanation, missing
    )


def _dicts(value: Any) -> list[dict[str, Any]]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _impacts(analysis: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        impact
        for key in (
            "confirmed_impacts",
            "potential_impacts",
            "unverified_impacts",
            "unknown_impacts",
        )
        for impact in _dicts(analysis.get(key))
    ]


def _entity(impact: dict[str, Any]) -> dict[str, Any]:
    entity = impact.get("entity")
    return entity if isinstance(entity, dict) else {}


def _scale(count: int) -> float:
    return 0.0 if count <= 0 else 0.5 if count == 1 else 0.75 if count == 2 else 1.0


NOT_ANALYSED = "The incident has no usable analysis visible to you"


def _no_analysis(ev: PriorityEvidence) -> str:
    detail = f": {ev.analysis_notes[0]}" if ev.analysis_notes else "."
    return NOT_ANALYSED + detail


# ------------------------------------------------------------------------------ factors


def severity(ev: PriorityEvidence) -> Factor:
    value = SEVERITY_VALUES[Severity(ev.severity)]
    verified = ev.status in VERIFIED_STATUSES
    return _known(
        "severity",
        value,
        f"Severity {ev.severity}"
        + (
            " (incident verified)."
            if verified
            else " as reported; not yet verified by an administrator."
        ),
        ["INCIDENT_REPORT"],
        [f"severity={ev.severity}"],
    )


def emergency_indicators(ev: PriorityEvidence) -> list[str]:
    """Emergency words found in the report: from the analysis, or (not analysed) by the same
    deterministic check the analysis uses."""
    if ev.analysis is not None:
        risk = ev.analysis.get("risk")
        found = risk.get("emergency_indicators") if isinstance(risk, dict) else None
        return [w for w in found or [] if isinstance(w, str)]
    return assessment.emergency_words(ev.report_text)


def life_safety_impacts(ev: PriorityEvidence) -> tuple[list[str], list[str]]:
    """Life-safety cross-department rules in the analysis: (backed by real data, on unverified
    or simulated data only). Both empty without a usable analysis."""
    supported: list[str] = []
    unverified: list[str] = []
    for impact in _impacts(ev.analysis or {}):
        if impact.get("rule_id") not in LIFE_SAFETY_RULES:
            continue
        text = f"{impact['rule_id']}: {impact.get('explanation') or 'cross-department rule'}"
        if impact.get("status") in SUPPORTED:
            supported.append(text)
        elif impact.get("status") == ImpactStatus.UNVERIFIED:
            unverified.append(text)
    return supported, unverified


def life_safety_conflicts(ev: PriorityEvidence) -> list[str]:
    """Conflicts in the central agent's current decision with an option protecting life."""
    if ev.decision is None:
        return []
    return [
        f"The central agent weighs life safety: {c.get('description', '')}"
        for c in _dicts(ev.decision.get("conflicts"))
        if any("LIFE_SAFETY" in (o.get("protects") or []) for o in _dicts(c.get("options")))
    ]


def human_safety(ev: PriorityEvidence) -> Factor:
    analysis = ev.analysis
    words = emergency_indicators(ev)
    value: float | None = None
    upper = 0.0
    sources: list[str] = []
    evidence: list[str] = []
    reasons: list[str] = []
    if words:
        value = 1.0
        sources.append("INCIDENT_REPORT")
        evidence.append(f"The report mentions: {', '.join(words)}.")
        reasons.append("emergency indicators in the report")
    if analysis is not None:
        value = value or 0.0
        sources.append("INCIDENT_ANALYSIS")
        supported, unverified = life_safety_impacts(ev)
        if supported:
            value = max(value, 0.75)
            evidence.extend(supported)
            reasons.append("a life-safety cross-department rule backed by real data")
        if unverified:
            upper = 0.75
            evidence.extend(f"Unverified data only: {text}" for text in unverified)
        category = analysis.get("detected_category")
        if category in HAZARD_CATEGORIES:
            value = max(value, 0.5)
            evidence.append(
                f"{category} is a public-safety hazard: its department playbook includes a "
                "life-safety action."
            )
            reasons.append(f"a public-hazard category ({category})")
    conflicts = life_safety_conflicts(ev)
    if conflicts:
        value = max(value or 0.0, 0.75)
        sources.append("AGENT_DECISION")
        evidence.extend(conflicts)
        reasons.append("a life-safety conflict in the central agent's decision")
    if value is None:
        return _unknown(
            "human_safety",
            f"{_no_analysis(ev)} The report mentions no emergency indicator, but the text alone "
            "cannot rule out a safety risk.",
            ["INCIDENT_REPORT"],
        )
    explanation = (
        "Safety indicators: " + "; ".join(reasons) + "."
        if reasons
        else "No emergency indicator in the report, no life-safety rule backed by real data "
        "and not a public-hazard category."
    )
    return _partial(
        "human_safety",
        value,
        max(value, upper),
        explanation,
        "A life-safety rule fired on simulated or unverified data; it is not counted.",
        sources,
        evidence,
    )


def affected_population(ev: PriorityEvidence) -> Factor:
    if ev.population is None:
        return _unknown(
            "affected_population",
            "No population data source is available in Urban ATC, so the number of people "
            "affected is not estimated.",
        )
    value = (
        1.0
        if ev.population >= 10_000
        else 0.75
        if ev.population >= 1_000
        else 0.5
        if ev.population >= 100
        else 0.25
        if ev.population > 0
        else 0.0
    )
    return _known(
        "affected_population",
        value,
        f"About {ev.population} people affected according to {ev.population_source}.",
        [ev.population_source or "POPULATION_DATA"],
    )


def critical_facilities(ev: PriorityEvidence) -> Factor:
    analysis = ev.analysis
    if analysis is None:
        return _unknown("critical_facilities", _no_analysis(ev))
    if not ev.places_dataset:
        return _unknown(
            "critical_facilities",
            "No public-facility dataset (hospitals, schools) is loaded, so nearby facilities "
            "cannot be checked.",
        )
    sources_used = (
        analysis.get("sources_used") if isinstance(analysis.get("sources_used"), dict) else {}
    )
    radius = sources_used.get("place_radius_m")
    value, evidence, simulated = 0.0, [], []
    seen: set[str] = set()
    for impact in _impacts(analysis):
        entity = _entity(impact)
        if entity.get("entity_type") != "PLACE":
            continue
        reference = str(entity.get("reference") or entity.get("name"))
        if reference in seen:
            continue
        seen.add(reference)
        category = str(entity.get("category"))
        if entity.get("simulated"):
            simulated.append(str(entity.get("name")))
            continue
        distance = impact.get("distance_meters")
        near = isinstance(distance, int | float) and distance <= NEAR_FACILITY_M
        if category in CRITICAL_PLACES:
            item = 1.0 if near else 0.8
        elif category in SENSITIVE_PLACES:
            item = 0.6 if near else 0.4
        else:
            continue
        value = max(value, item)
        where = f"{distance:.0f} m" if isinstance(distance, int | float) else "nearby"
        evidence.append(
            f"{category} {entity.get('name')} at {where} ({entity.get('data_source')}); access "
            "or services may be affected."
        )
    within = f" within {radius:g} m" if isinstance(radius, int | float) else ""
    explanation = (
        f"{len(evidence)} critical or sensitive facility(ies){within}."
        if evidence
        else f"No hospital, school, college or public facility found{within}."
    )
    if simulated:
        return _partial(
            "critical_facilities",
            value,
            1.0,
            explanation,
            f"Simulated facility records are not counted: {', '.join(simulated)}.",
            ["INCIDENT_ANALYSIS", "PLACES"],
            evidence,
        )
    return _known(
        "critical_facilities", value, explanation, ["INCIDENT_ANALYSIS", "PLACES"], evidence
    )


def cross_department(ev: PriorityEvidence) -> Factor:
    analysis = ev.analysis
    if analysis is None:
        return _unknown("cross_department", _no_analysis(ev))
    primary = str(analysis.get("primary_department") or ev.department)
    impacts = [
        i for i in _impacts(analysis) if {"department", "status", "source", "impact_id"} <= i.keys()
    ]
    roles = decision_rules.involvement(primary, impacts, primary_reason="")
    own = {primary, ev.department}
    coordinating = [r for r in roles if r["role"] == "COORDINATING" and r["department"] not in own]
    verify_only = [r for r in roles if r["role"] == "VERIFY_ONLY" and r["department"] not in own]
    evidence = [
        f"{r['department']}: {r['strongest_impact']} impact backed by real data."
        for r in coordinating
    ]
    explanation = (
        f"{len(coordinating)} other department(s) would be involved: "
        + ", ".join(r["department"] for r in coordinating)
        + "."
        if coordinating
        else "No other department is affected according to real data (proximity alone does "
        "not count)."
    )
    return _partial(
        "cross_department",
        _scale(len(coordinating)),
        _scale(len(coordinating) + len(verify_only)),
        explanation,
        "Only simulated, assumed or unverified data suggests an impact on: "
        + ", ".join(r["department"] for r in verify_only)
        + ".",
        ["INCIDENT_ANALYSIS"],
        evidence,
    )


def urgency(ev: PriorityEvidence, now: datetime) -> Factor:
    base = SITUATION_VALUES.get(IncidentSituation(ev.situation)) if ev.situation else None
    bonus = 0.0
    evidence: list[str] = []
    sources = ["INCIDENT_REPORT"]
    if base is not None:
        evidence.append(f"Situation reported as {ev.situation}.")
    waited = now - ev.reported_at
    if ev.status in ("REPORTED", "UNDER_REVIEW") and waited > REVIEW_OVERDUE:
        bonus += URGENCY_BONUS
        evidence.append(f"Waiting for review for {waited.total_seconds() / 3600:.0f} h.")
    if ev.decision is not None:
        works = [
            a
            for a in _dicts(ev.decision.get("overlapping_activities"))
            if a.get("entity_type") == "PLANNED_WORK" and _not_over(a.get("planned_end"), now)
        ]
        if works:
            bonus += URGENCY_BONUS
            sources.append("AGENT_DECISION")
            evidence.append(
                "Planned work overlaps it soon: "
                + ", ".join(f"{a.get('reference')} ({a.get('title')})" for a in works)
                + "."
            )
    value = min(1.0, (base or 0.0) + bonus)
    explanation = (
        f"Situation {ev.situation}" if base is not None else "Situation not reported"
    ) + (f", plus {bonus:g} for time pressure." if bonus else ".")
    if base is None:
        return _partial(
            "urgency",
            value,
            1.0,
            explanation,
            "The reporter did not say whether the situation is escalating or contained.",
            sources,
            evidence,
        )
    return _known("urgency", value, explanation, sources, evidence)


def _not_over(end: Any, now: datetime) -> bool:
    if not isinstance(end, str):
        return True
    try:
        return datetime.fromisoformat(end) >= now
    except ValueError:
        return True


def infrastructure_dependencies(ev: PriorityEvidence) -> Factor:
    analysis = ev.analysis
    if analysis is None:
        return _unknown("infrastructure_dependencies", _no_analysis(ev))
    sources_used = (
        analysis.get("sources_used") if isinstance(analysis.get("sources_used"), dict) else {}
    )
    entries = sources_used.get("dependency_config_entries")
    if not isinstance(entries, int):
        return _unknown(
            "infrastructure_dependencies",
            "The analysis does not record whether a dependency configuration was available.",
        )
    if entries == 0:
        return _unknown(
            "infrastructure_dependencies",
            "No infrastructure dependency configuration is loaded, so dependencies cannot be "
            "checked.",
        )
    chains = [i for i in _impacts(analysis) if i.get("source") == "DEPENDENCY_CONFIG"]
    verified = [
        c
        for c in chains
        if c.get("basis") == RelationshipBasis.CONFIRMED and c.get("status") in SUPPORTED
    ]
    weak = [c for c in chains if c not in verified]
    evidence = [str(c.get("explanation")) for c in verified]
    explanation = (
        f"{len(verified)} verified dependency chain(s) reach other assets."
        if verified
        else "No verified dependency links the incident to other assets."
    )
    return _partial(
        "infrastructure_dependencies",
        _scale(len(verified)),
        _scale(len(verified) + len(weak)),
        explanation,
        f"{len(weak)} dependency chain(s) rest on assumed or simulated data and are not counted.",
        ["INCIDENT_ANALYSIS", "DEPENDENCY_CONFIG"],
        evidence,
    )


FACTOR_FUNCTIONS: dict[str, Callable[[PriorityEvidence, datetime], Factor]] = {
    "severity": lambda ev, now: severity(ev),
    "human_safety": lambda ev, now: human_safety(ev),
    "affected_population": lambda ev, now: affected_population(ev),
    "critical_facilities": lambda ev, now: critical_facilities(ev),
    "cross_department": lambda ev, now: cross_department(ev),
    "urgency": urgency,
    "infrastructure_dependencies": lambda ev, now: infrastructure_dependencies(ev),
}


def _evaluate_factor(name: str, ev: PriorityEvidence, now: datetime) -> Factor:
    """A factor whose stored input cannot be read is UNKNOWN, never an error."""
    try:
        return FACTOR_FUNCTIONS[name](ev, now)
    except (KeyError, TypeError, ValueError, AttributeError, IndexError) as exc:
        logger.warning(
            "Priority factor could not be evaluated",
            extra={"factor": name, "incident": str(ev.incident_id), "error": type(exc).__name__},
        )
        return _unknown(name, "The recorded data for this factor could not be read.")


# ------------------------------------------------------------------------- data issues


def data_issue(
    kind: str,
    subject: str,
    detail: str,
    affects: Iterable[str] = (),
    points_at_stake: float | None = None,
) -> dict[str, Any]:
    """MISSING (no evidence), OUTDATED (changed since, or old) or UNRELIABLE (unverified,
    simulated, rejected or low confidence)."""
    return {
        "kind": kind,
        "subject": subject,
        "detail": detail,
        "affects": list(affects),
        "points_at_stake": points_at_stake,
    }


def _data_issues(
    ev: PriorityEvidence, factors: list[dict[str, Any]], now: datetime
) -> list[dict[str, Any]]:
    issues = list(ev.data_issues)
    if ev.analysis is not None:
        if ev.analysis_stale:
            issues.append(
                data_issue(
                    "OUTDATED",
                    "Incident analysis",
                    "The incident changed after its latest analysis, which may not reflect the "
                    "current report.",
                    ANALYSIS_FACTORS,
                )
            )
        level = ev.analysis.get("confidence_level")
        if level in (ConfidenceLevel.LOW, ConfidenceLevel.INSUFFICIENT_DATA):
            issues.append(
                data_issue(
                    "UNRELIABLE",
                    "Incident analysis",
                    f"The analysis itself has {level} confidence.",
                    ANALYSIS_FACTORS,
                )
            )
    if ev.status not in VERIFIED_STATUSES:
        issues.append(
            data_issue(
                "UNRELIABLE",
                "Incident report",
                "Severity, situation and description are as reported; an administrator has not "
                "verified them yet.",
                ("severity", "urgency"),
            )
        )
    age = now - ev.updated_at
    if age > STALE_AFTER:
        issues.append(
            data_issue(
                "OUTDATED",
                "Incident report",
                f"Last updated {age.days} days ago; the situation may have changed since.",
                ("urgency",),
            )
        )
    for f in factors:
        if f["status"] == "KNOWN":
            continue
        # A situation the reporter did not give is missing; other partial evidence rests on
        # simulated, assumed or unverified data.
        missing = f["status"] == "UNKNOWN" or f["factor"] == "urgency"
        issues.append(
            data_issue(
                "MISSING" if missing else "UNRELIABLE",
                f["label"],
                f["unknown_reason"] or f["explanation"],
                (f["factor"],),
                round(f["upper_points"] - f["points"], 1),
            )
        )
    return issues


# ------------------------------------------------------------------------- evaluation


def _safety_rules(
    ev: PriorityEvidence, factors: dict[str, Factor]
) -> list[tuple[str, PriorityLevel, str]]:
    """(rule_id, minimum level, reason) of every safety rule that applies."""
    analysis = ev.analysis or {}
    safety = factors["human_safety"]
    try:
        emergency = bool(emergency_indicators(ev))
    except (TypeError, AttributeError):
        emergency = False
    rules = []
    if emergency and (
        ev.severity == Severity.CRITICAL or ev.situation == IncidentSituation.ESCALATING
    ):
        rules.append(
            (
                "LIFE_THREAT",
                L.CRITICAL,
                "Emergency indicators in the report together with critical severity or an "
                "escalating situation.",
            )
        )
    if emergency:
        rules.append(("EMERGENCY_INDICATORS", L.HIGH, "Emergency indicators in the report."))
    try:
        life_safety = bool(life_safety_impacts(ev)[0] or life_safety_conflicts(ev))
    except (KeyError, TypeError, AttributeError):
        life_safety = False
    if life_safety:
        rules.append(
            (
                "LIFE_SAFETY_RISK",
                L.HIGH,
                "A life-safety rule backed by real data, or a life-safety conflict in the "
                "central agent's current decision.",
            )
        )
    if analysis.get("requires_immediate_human_review") is True:
        rules.append(
            ("IMMEDIATE_REVIEW", L.HIGH, "The incident analysis requires immediate human review.")
        )
    if ev.severity == Severity.CRITICAL:
        rules.append(("CRITICAL_SEVERITY", L.HIGH, "Reported severity CRITICAL."))
    if safety.status == "UNKNOWN":
        rules.append(
            (
                "UNKNOWN_SAFETY",
                L.MEDIUM,
                "Human safety risk is unknown, so it cannot be ruled out until the incident is "
                "analysed.",
            )
        )
    return rules


def _confidence(
    ev: PriorityEvidence, factors: dict[str, Factor], config: PriorityConfig, now: datetime
) -> dict[str, Any]:
    weights = config.weights
    total = sum(weights.values())
    coverage = (
        sum(
            weights[name] * (1.0 if f.status == "KNOWN" else 0.5 if f.status == "PARTIAL" else 0.0)
            for name, f in factors.items()
        )
        / total
    )
    verified = ev.status in VERIFIED_STATUSES
    quality = 0.0
    reasons: list[str] = []
    if ev.analysis is not None:
        level = ev.analysis.get("confidence_level")
        quality = ANALYSIS_CONFIDENCE.get(level, 0.0) if isinstance(level, str) else 0.0
        if ev.analysis_stale:
            quality /= 2
            reasons.append("The incident changed after its latest analysis.")
        if level in (ConfidenceLevel.LOW, ConfidenceLevel.INSUFFICIENT_DATA):
            reasons.append(f"The analysis itself has {level} confidence.")
    else:
        reasons.append(_no_analysis(ev))
    age = now - ev.updated_at
    freshness = 1.0 if age <= timedelta(hours=24) else 0.6 if age <= timedelta(days=7) else 0.2
    if freshness < 1.0:
        reasons.append(f"The incident was last updated {age.days} day(s) ago.")
    if not verified:
        reasons.append("The report has not been verified by an administrator.")
    values = {
        "report_verification": 1.0 if verified else 0.4,
        "analysis_quality": quality,
        "data_freshness": freshness,
        "evidence_coverage": coverage,
    }
    cw = config.confidence_weights
    score = sum(cw[name] * value for name, value in values.items()) / sum(cw.values())
    if coverage < 0.4:
        level_out = ConfidenceLevel.INSUFFICIENT_DATA
        reasons.insert(0, f"Only {coverage:.0%} of the factor weight is known.")
    elif score >= 0.70 and verified:
        level_out = ConfidenceLevel.HIGH
    elif score >= 0.45:
        if score >= 0.70:
            reasons.append("Capped at MEDIUM: the incident is not verified.")
        level_out = ConfidenceLevel.MEDIUM
    else:
        level_out = ConfidenceLevel.LOW
    return {
        "level": level_out,
        "heuristic_score": round(score, 2),
        "factors": {
            name: {"value": round(value, 2), "weight": cw[name]} for name, value in values.items()
        },
        "evidence_coverage": round(coverage, 2),
        "reasons": reasons,
        "note": CONFIDENCE_NOTE,
    }


def evaluate(ev: PriorityEvidence, config: PriorityConfig, now: datetime) -> dict[str, Any]:
    """One incident's priority, before ranking."""
    factors = {name: _evaluate_factor(name, ev, now) for name, _ in FACTORS}
    total = sum(config.weights.values())
    out: list[dict[str, Any]] = []
    score = upper = 0.0
    for name, factor in factors.items():
        max_points = 100 * config.weights[name] / total
        points = max_points * (factor.value or 0.0)
        upper_points = max_points * factor.upper
        score += points
        upper += upper_points
        out.append(
            {
                "factor": name,
                "label": LABELS[name],
                "status": factor.status,
                "value": round(factor.value, 2) if factor.value is not None else None,
                "weight": config.weights[name],
                "points": round(points, 1),
                "max_points": round(max_points, 1),
                "upper_points": round(upper_points, 1),
                "sources": list(dict.fromkeys(factor.sources)),
                "evidence": factor.evidence,
                "explanation": factor.explanation,
                "unknown_reason": factor.unknown_reason,
            }
        )
    score, upper = round(score, 1), round(min(100.0, max(upper, score)), 1)
    score_level = level_for(score, config.thresholds)
    level = score_level
    rules_applied = []
    for rule_id, minimum, reason in _safety_rules(ev, factors):
        raised = LEVEL_RANK[minimum] < LEVEL_RANK[level]
        rules_applied.append(
            {
                "rule_id": rule_id,
                "minimum_level": minimum,
                "raised_from": level if raised else None,
                "effect": "RAISED" if raised else "NO_CHANGE",
                "reason": reason,
            }
        )
        if raised:
            level = minimum
    assessment_reasons = []
    if factors["human_safety"].status == "UNKNOWN":
        assessment_reasons.append("Human safety risk is unknown.")
    if ev.analysis is None:
        assessment_reasons.append(_no_analysis(ev))
    elif ev.analysis_stale:
        assessment_reasons.append("The incident changed after its latest analysis.")
    return {
        "incident": {
            "incident_id": ev.incident_id,
            "incident_number": ev.incident_number,
            "title": ev.title,
            "department": ev.department,
            "status": ev.status,
            "severity": ev.severity,
            "situation": ev.situation,
            "reported_at": ev.reported_at,
            "updated_at": ev.updated_at,
        },
        "priority_level": level,
        # Until an administrator's override is applied (prioritisation does that).
        "effective_level": level,
        "override": None,
        "score": score,
        "score_upper": upper,
        "score_level": score_level,
        "potential_level": level_for(upper, config.thresholds),
        "factors": out,
        "rules_applied": rules_applied,
        "needs_assessment": bool(assessment_reasons),
        "assessment_reasons": assessment_reasons,
        "confidence": _confidence(ev, factors, config, now),
        "analysis_state": ev.analysis_state,
        "source_analysis_id": ev.analysis_id if ev.analysis is not None else None,
        "source_decision_id": ev.decision_id if ev.decision is not None else None,
        "analysis_notes": ev.analysis_notes,
        "data_issues": _data_issues(ev, out, now),
        "possible_duplicates": ev.duplicates,
    }


# ---------------------------------------------------------------------------- ranking


def effective_level(item: dict[str, Any]) -> PriorityLevel:
    return PriorityLevel(item.get("effective_level") or item["priority_level"])


def safety_value(item: dict[str, Any]) -> float:
    """The human-safety factor's known value (0 when unknown: never estimated)."""
    for factor in item["factors"]:
        if factor["factor"] == "human_safety":
            return float(factor["value"] or 0.0)
    return 0.0


def sort_key(item: dict[str, Any]) -> tuple[Any, ...]:
    incident = item["incident"]
    return (
        LEVEL_RANK[effective_level(item)],
        -safety_value(item),
        -item["score"],
        -item["score_upper"],
        incident["reported_at"],
        incident["incident_number"],
    )


DIFFERENCES = {
    "level": "a higher priority level ({a} vs {b})",
    "safety": "the same level and a higher human-safety risk ({a:g} vs {b:g})",
    "score": "the same level and a higher score ({a:g} vs {b:g})",
    "upper": "the same level and score, and more unknown evidence that could raise it "
    "(upper bound {a:g} vs {b:g})",
    "reported": "the same level and scores, and was reported earlier (waiting longer)",
    "number": "identical ranking values, and comes first by incident number",
}


def _difference(higher: dict[str, Any], lower: dict[str, Any]) -> str:
    """What `higher` has that puts it above `lower`: the first ordering key that differs."""
    pairs = [
        ("level", effective_level(higher), effective_level(lower)),
        ("safety", safety_value(higher), safety_value(lower)),
        ("score", higher["score"], lower["score"]),
        ("upper", higher["score_upper"], lower["score_upper"]),
        ("reported", higher["incident"]["reported_at"], lower["incident"]["reported_at"]),
    ]
    for key, a, b in pairs:
        if a != b:
            return DIFFERENCES[key].format(a=a, b=b)
    return DIFFERENCES["number"]


def _reasoning(item: dict[str, Any]) -> list[str]:
    lines = [
        f"{item['priority_level']} priority, score {item['score']:g} of 100 "
        f"(relative score, not a probability)."
    ]
    override = item.get("override")
    if override:
        lines.append(
            f"Ranked as {override['priority_level']}: overridden by an administrator "
            f"({override['overridden_by_role']}). Reason: {override['reason']} The computed "
            f"level stays {item['priority_level']}."
        )
    contributions = sorted(
        (f for f in item["factors"] if f["points"] > 0), key=lambda f: -f["points"]
    )
    if contributions:
        lines.append(
            "Main contributions: "
            + "; ".join(
                f"{f['label']} {f['points']:g} of {f['max_points']:g} "
                f"({f['explanation'].rstrip('.')})"
                for f in contributions
            )
        )
    for rule in item["rules_applied"]:
        if rule["effect"] == "RAISED":
            lines.append(
                f"Raised from {rule['raised_from']} to {rule['minimum_level']} by safety rule "
                f"{rule['rule_id']}: {rule['reason']}"
            )
    unknown = [f for f in item["factors"] if f["status"] != "KNOWN"]
    if unknown:
        lines.append(
            "Not counted (unknown or unverified, never estimated): "
            + "; ".join(f"{f['label']}: {f['unknown_reason']}" for f in unknown)
        )
    if item["score_upper"] > item["score"]:
        lines.append(
            f"If every unknown were at its maximum the score could reach {item['score_upper']:g} "
            f"({item['potential_level']})."
        )
    confidence = item["confidence"]
    lines.append(
        f"Ranking confidence {confidence['level']}"
        + (": " + " ".join(confidence["reasons"]) if confidence["reasons"] else ".")
    )
    if item["possible_duplicates"]:
        lines.append(
            "Possible duplicate report of "
            + ", ".join(item["possible_duplicates"])
            + ": assess them together (not merged automatically)."
        )
    return lines


def rank(items: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """The items ordered, numbered from 1, each with its ranking reason and reasoning."""
    ordered = sorted(items, key=sort_key)
    total = len(ordered)
    for index, item in enumerate(ordered):
        item["rank"] = index + 1
        parts = [f"Ranked {index + 1} of {total}."]
        if index > 0:
            above = ordered[index - 1]
            parts.append(
                f"Below {above['incident']['incident_number']} (#{index}), which has "
                f"{_difference(above, item)}."
            )
        if index + 1 < total:
            below = ordered[index + 1]
            parts.append(
                f"Above {below['incident']['incident_number']} (#{index + 2}): it has "
                f"{_difference(item, below)}."
            )
        item["ranking_reason"] = " ".join(parts)
        item["reasoning"] = _reasoning(item)
    return ordered


def level_counts(items: Iterable[dict[str, Any]]) -> dict[str, int]:
    counts = {str(level): 0 for level in LEVEL_ORDER}
    for item in items:
        counts[str(effective_level(item))] += 1
    return counts
