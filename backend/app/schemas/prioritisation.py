"""Multi-incident prioritisation by the central decision agent (see
app/intelligence/priority_rules.py for the scoring rules).

The priority score is a RELATIVE ordering score from 0 to 100 built from fixed, configurable
weights. It is not a probability, a risk estimate or a calibrated measure. Evidence that does
not exist is reported as UNKNOWN, never estimated.
"""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import (
    ConfidenceLevel,
    DepartmentCode,
    IncidentSituation,
    IncidentStatus,
    PriorityLevel,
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
    "LIFE_THREAT", "EMERGENCY_INDICATORS", "IMMEDIATE_REVIEW", "CRITICAL_SEVERITY", "UNKNOWN_SAFETY"
]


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
    priority_level: PriorityLevel = Field(description="After the safety rules")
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
    possible_duplicates: list[str] = Field(description="Incident numbers (flagged, not merged)")
    ranking_reason: str
    reasoning: list[str]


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
    level_counts: dict[str, int]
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
