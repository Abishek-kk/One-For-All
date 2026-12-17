"""Multi-incident prioritisation by the central decision agent (see
app/intelligence/priority_rules.py for the scoring rules).

The priority score is a RELATIVE ordering score from 0 to 100 built from fixed, configurable
weights. It is not a probability, a risk estimate or a calibrated measure. Evidence that does
not exist is reported as UNKNOWN, never estimated.
"""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.models.enums import (
    ConfidenceLevel,
    DepartmentCode,
    EscalationLevel,
    IncidentSituation,
    IncidentStatus,
    PriorityLevel,
    RoleCode,
    Severity,
)
from app.schemas.multi_incident import AppliedFilters, ListAnalysisState

FactorName = Literal[
    "severity",
    "human_safety",
    "affected_population",
    "critical_facilities",
    "cross_department",
    "urgency",
    "infrastructure_dependencies",
]
SafetyRule = Literal[
    "LIFE_THREAT",
    "EMERGENCY_INDICATORS",
    "LIFE_SAFETY_RISK",
    "IMMEDIATE_REVIEW",
    "CRITICAL_SEVERITY",
    "UNKNOWN_SAFETY",
]
EscalationRule = Literal[
    "LIFE_THREAT_REPORTED",
    "LIFE_SAFETY_HAZARD",
    "CRITICAL_PRIORITY",
    "CRITICAL_SEVERITY_REPORTED",
    "IMMEDIATE_REVIEW_REQUIRED",
    "CRITICAL_FACILITY_AT_RISK",
    "SAFETY_UNASSESSED",
]
DataIssueKind = Literal["MISSING", "OUTDATED", "UNRELIABLE"]


class PriorityFactorOut(BaseModel):
    factor: FactorName
    label: str
    status: Literal["KNOWN", "PARTIAL", "UNKNOWN"] = Field(
        description="KNOWN: fully evidenced. PARTIAL: part is known, the rest (unverified or "
        "unreported) is not counted. UNKNOWN: no evidence; contributes nothing, never estimated."
    )
    value: float | None = Field(ge=0, le=1, description="Null when UNKNOWN")
    weight: float = Field(ge=0, description="Configured weight")
    points: float = Field(ge=0, description="Contribution to the score")
    max_points: float = Field(ge=0, description="Contribution at the factor's maximum")
    upper_points: float = Field(ge=0, description="Contribution if what is unknown were maximal")
    sources: list[str]
    evidence: list[str]
    explanation: str
    unknown_reason: str | None = Field(description="What is missing and why")


class SafetyRuleOut(BaseModel):
    rule_id: SafetyRule
    minimum_level: PriorityLevel
    raised_from: PriorityLevel | None
    effect: Literal["RAISED", "NO_CHANGE"]
    reason: str


class DataIssueOut(BaseModel):
    """Missing, outdated or unreliable data affecting the priority."""

    kind: DataIssueKind = Field(
        description="MISSING: no evidence. OUTDATED: changed since, or old. UNRELIABLE: "
        "unverified, simulated, rejected or low-confidence evidence (not counted as verified)."
    )
    subject: str
    detail: str
    affects: list[str] = Field(description="The factors it affects")
    points_at_stake: float | None = Field(
        description="How many points the score could gain if it were known (factor issues)"
    )


class EscalationRuleOut(BaseModel):
    rule_id: EscalationRule
    level: EscalationLevel
    reason: str
    basis: Literal["REPORT", "RECORDED_DATA", "COMPUTED_PRIORITY", "MISSING_DATA"] = Field(
        description="REPORT: the report as submitted. RECORDED_DATA: stored analysis or "
        "decision backed by real data. COMPUTED_PRIORITY: the computed level. MISSING_DATA: "
        "escalated because the risk cannot be assessed."
    )
    evidence: list[str]


class EscalationAssessmentOut(BaseModel):
    """The deterministic escalation rules, evaluated with the priority (no AI)."""

    escalate: bool
    level: EscalationLevel | None
    rules: list[EscalationRuleOut] = Field(description="Human-safety (EMERGENCY) rules first")
    human_safety_risk: bool = Field(description="An EMERGENCY rule (risk to people) is met")
    caveats: list[str] = Field(description="Uncertain data affecting the escalation")
    version: str
    note: str


class OverrideBlockOut(BaseModel):
    """An administrator's override in force when the incident was ranked."""

    override_id: uuid.UUID
    priority_level: PriorityLevel
    reason: str
    overridden_by: uuid.UUID
    overridden_by_role: RoleCode
    created_at: datetime


class ConfidenceFactorOut(BaseModel):
    value: float
    weight: float


class RankingConfidenceOut(BaseModel):
    """How far the ranking can be relied on (data reliability and freshness)."""

    level: ConfidenceLevel
    heuristic_score: float = Field(ge=0, le=1, description="Not a probability")
    factors: dict[str, ConfidenceFactorOut]
    evidence_coverage: float = Field(ge=0, le=1, description="Share of factor weight known")
    reasons: list[str]
    note: str


class IncidentSnapshotOut(BaseModel):
    """The incident as it was when prioritised."""

    incident_id: uuid.UUID
    incident_number: str
    title: str
    department: DepartmentCode
    status: IncidentStatus
    severity: Severity
    situation: IncidentSituation | None
    reported_at: datetime
    updated_at: datetime


class PrioritisedIncident(BaseModel):
    rank: int = Field(ge=1)
    incident: IncidentSnapshotOut
    priority_level: PriorityLevel = Field(description="Computed, after the safety rules")
    effective_level: PriorityLevel | None = Field(
        default=None,
        description="What the ranking used: the administrator's override, else priority_level",
    )
    override: OverrideBlockOut | None = None
    score: float = Field(ge=0, le=100, description="Relative score; not a probability")
    score_upper: float = Field(
        ge=0, le=100, description="The score if every unknown factor were at its maximum"
    )
    score_level: PriorityLevel = Field(description="Level from the score alone")
    potential_level: PriorityLevel = Field(description="Level of score_upper")
    factors: list[PriorityFactorOut]
    rules_applied: list[SafetyRuleOut]
    needs_assessment: bool = Field(
        description="Key evidence is missing: analyse the incident before relying on its rank"
    )
    assessment_reasons: list[str]
    confidence: RankingConfidenceOut
    analysis_state: ListAnalysisState
    source_analysis_id: uuid.UUID | None = Field(description="The analysis used, if any")
    source_decision_id: uuid.UUID | None = Field(description="The agent decision used, if any")
    analysis_notes: list[str] = Field(description="Why an analysis or decision was not used")
    data_issues: list[DataIssueOut] = Field(
        default_factory=list, description="Missing, outdated or unreliable data"
    )
    escalation: EscalationAssessmentOut | None = Field(
        default=None, description="Escalation rules (null for entries stored before them)"
    )
    possible_duplicates: list[str] = Field(description="Incident numbers (flagged, not merged)")
    ranking_reason: str
    reasoning: list[str]

    @model_validator(mode="before")
    @classmethod
    def _effective(cls, data: Any) -> Any:
        if isinstance(data, dict) and not data.get("effective_level"):
            return {**data, "effective_level": data.get("priority_level")}
        return data


class PriorityConfigOut(BaseModel):
    weights: dict[str, float]
    thresholds: dict[str, float]
    confidence_weights: dict[str, float]
    fingerprint: str
    version: str


class PrioritisationRunSummary(BaseModel):
    run_id: uuid.UUID
    generated_at: datetime
    requested_by: uuid.UUID | None
    visibility: str = Field(description="CITY or DEPARTMENT:<id>: whose data it was built from")
    filtered: bool = Field(description="Narrower than every unresolved incident in scope")
    filters: AppliedFilters
    incident_count: int
    level_counts: dict[str, int] = Field(description="Incidents per effective level")
    config_fingerprint: str
    engine_version: str


class PrioritisationRunOut(PrioritisationRunSummary):
    agent: dict[str, str]
    score_note: str
    config: PriorityConfigOut
    items: list[PrioritisedIncident] = Field(description="In rank order")
    total: int = Field(description="Entries matching the level / assessment filters")
    limit: int
    offset: int
    notes: list[str]


class PrioritisationHistory(BaseModel):
    items: list[PrioritisationRunSummary]
    total: int
    limit: int
    offset: int


class IncidentPriorityOut(PrioritisedIncident):
    run: PrioritisationRunSummary
    score_note: str
