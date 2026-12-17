"""Emergency escalation, priority overrides, priority history and priority explanations
(see app/intelligence/escalation_rules.py and app/intelligence/escalation.py)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    DepartmentCode,
    EscalationLevel,
    EscalationStatus,
    EscalationTrigger,
    IncidentSituation,
    IncidentStatus,
    PriorityChangeType,
    PriorityLevel,
    RoleCode,
    Severity,
)
from app.models.escalation import MIN_REASON
from app.schemas.prioritisation import (
    DataIssueKind,
    DataIssueOut,
    EscalationAssessmentOut,
    EscalationRuleOut,
    IncidentSnapshotOut,
    OverrideBlockOut,
    PrioritisationRunSummary,
    PriorityFactorOut,
    RankingConfidenceOut,
    SafetyRuleOut,
)

REASON_DESCRIPTION = f"Mandatory, at least {MIN_REASON} characters: why, for the audit history"


# ---------------------------------------------------------------------------- requests


class PriorityOverrideRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    priority_level: PriorityLevel
    reason: str = Field(min_length=MIN_REASON, max_length=1000, description=REASON_DESCRIPTION)


class PriorityOverrideClearRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    reason: str = Field(min_length=MIN_REASON, max_length=1000, description=REASON_DESCRIPTION)


class EscalationAcknowledgeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    note: str | None = Field(default=None, max_length=1000, description="What was done or seen")


# --------------------------------------------------------------------------- responses


class EscalationOut(BaseModel):
    escalation_id: uuid.UUID
    incident_id: uuid.UUID
    level: EscalationLevel = Field(description="EMERGENCY: risk to people. URGENT: critical")
    status: EscalationStatus
    trigger: EscalationTrigger
    rules: list[EscalationRuleOut]
    human_safety_risk: bool
    priority_level: PriorityLevel = Field(description="The computed priority when escalated")
    score: float = Field(description="Relative score when escalated; not a probability")
    caveats: list[str]
    data_issues: list[DataIssueOut]
    evidence_hidden: bool = Field(
        description="Built from records outside your visibility: evidence and caveats withheld"
    )
    evidence_note: str | None
    visibility: str
    incident_priority_id: uuid.UUID | None
    previous_escalation_id: uuid.UUID | None
    notified: int = Field(description="Administrators notified")
    created_at: datetime
    acknowledged_by: uuid.UUID | None
    acknowledged_at: datetime | None
    acknowledgement_note: str | None


class EmergencyIncidentOut(BaseModel):
    incident_id: uuid.UUID
    incident_number: str
    title: str
    department: DepartmentCode
    status: IncidentStatus
    severity: Severity
    situation: IncidentSituation | None
    reported_at: datetime


class EmergencyItem(BaseModel):
    incident: EmergencyIncidentOut
    escalation: EscalationOut
    override: OverrideBlockOut | None = Field(description="Active priority override, if any")


class EmergencyList(BaseModel):
    items: list[EmergencyItem] = Field(description="EMERGENCY first, then the longest waiting")
    total: int
    limit: int
    offset: int
    open_counts: dict[str, int] = Field(description="OPEN escalations per level, in your scope")
    rules: dict[str, str] = Field(description="Every escalation rule and its level")
    notes: list[str]


class PriorityOverrideOut(BaseModel):
    override_id: uuid.UUID
    incident_id: uuid.UUID
    priority_level: PriorityLevel
    reason: str
    overridden_by: uuid.UUID
    overridden_by_role: RoleCode
    computed_level: PriorityLevel | None = Field(
        description="The computed level in the administrator's latest prioritisation"
    )
    incident_priority_id: uuid.UUID | None
    created_at: datetime
    active: bool
    cleared_at: datetime | None
    cleared_by: uuid.UUID | None
    clear_reason: str | None


class PriorityChangeOut(BaseModel):
    change_id: uuid.UUID
    change_type: PriorityChangeType
    from_level: PriorityLevel | None
    to_level: PriorityLevel | None
    previous_score: float | None
    score: float | None
    reason: str
    detail: dict[str, object]
    incident_priority_id: uuid.UUID | None
    override_id: uuid.UUID | None
    changed_by: uuid.UUID | None = Field(description="Null: computed by the rules")
    visibility: str | None = Field(description="Computed changes: the view; overrides: null")
    created_at: datetime


class CurrentPriorityOut(BaseModel):
    computed_level: PriorityLevel | None = Field(
        description="From your latest prioritisation (null if never prioritised in your view)"
    )
    effective_level: PriorityLevel | None
    score: float | None
    prioritised_at: datetime | None
    override: OverrideBlockOut | None


class PriorityHistoryOut(BaseModel):
    incident_id: uuid.UUID
    incident_number: str
    current: CurrentPriorityOut
    changes: list[PriorityChangeOut] = Field(description="Newest first")
    total: int
    limit: int
    offset: int
    overrides: list[PriorityOverrideOut] = Field(description="Every override, newest first")
    escalations: list[EscalationOut] = Field(description="Every escalation, newest first")


class FactorContributionOut(PriorityFactorOut):
    share_of_score: float = Field(description="Percentage of the score from this factor")


class AIPriorityExplanationOut(BaseModel):
    """The central agent's AI explanation of the evidence. Labelled; cannot change anything."""

    label: str
    status: Literal[
        "SUCCEEDED", "NOT_CONFIGURED", "NOT_REQUESTED", "UNAVAILABLE", "INVALID_RESPONSE"
    ]
    model_name: str | None
    error: str | None
    summary: str | None
    key_points: list[str]
    data_cautions: list[str]
    cached: bool


class PriorityExplanationOut(BaseModel):
    incident: IncidentSnapshotOut = Field(description="As prioritised")
    current_status: IncidentStatus
    run: PrioritisationRunSummary
    computed_level: PriorityLevel
    effective_level: PriorityLevel = Field(description="The override's level, else computed")
    override: OverrideBlockOut | None = Field(description="Active override, now")
    score: float = Field(description="Relative score 0-100; not a probability")
    score_upper: float
    score_level: PriorityLevel
    potential_level: PriorityLevel
    summary: list[str] = Field(description="Deterministic explanation, in plain language")
    contributions: list[FactorContributionOut] = Field(description="Largest first")
    rules_applied: list[SafetyRuleOut]
    escalation_assessment: EscalationAssessmentOut | None
    escalation: EscalationOut | None = Field(description="The latest escalation, now")
    data_issues: list[DataIssueOut]
    data_issue_counts: dict[DataIssueKind, int]
    confidence: RankingConfidenceOut
    rank: int
    ranking_reason: str
    ai_explanation: AIPriorityExplanationOut
    score_note: str
    notes: list[str]
