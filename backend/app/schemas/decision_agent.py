"""Central decision agent (UrbanATCDecisionAgent) output, Phase 11.

One structured decision per run, for an incident (INCIDENT_RESPONSE) or for planned work
before approval (PLANNED_WORK_PREFLIGHT). Everything in it is a RECOMMENDATION: nothing is
executed, and `execution_status` is always NOT_EXECUTED.

Deterministic content (GIS, dependency configuration, department playbooks, conflict and
priority rules) and AI-generated content are kept apart: everything Gemini wrote is under
`ai_explanation`, or marked `"source": "AI"` in `missing_information`.
"""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.enums import (
    ApprovalDecision,
    ConfidenceLevel,
    DecisionType,
    DepartmentCode,
    ImpactStatus,
    RiskLevel,
)
from app.schemas.impact_coordination import DecisionCoordinationOut

# Who an action is addressed to: one of the four departments, or the central administrator
# (escalation, classification, cross-department conflicts, public facilities).
CENTRAL = "CENTRAL_COORDINATION"
ActionOwner = DepartmentCode | Literal["CENTRAL_COORDINATION"]
ActionPriority = Literal["IMMEDIATE", "HIGH", "MEDIUM", "LOW"]
ActionKind = Literal["ESCALATE", "VERIFY", "CONTAIN", "PROTECT", "COORDINATE", "SCHEDULE", "INFORM"]
# Priority criteria, most important first (see app.intelligence.decision_rules.PRIORITY_RULES).
Criterion = Literal[
    "LIFE_SAFETY",
    "CRITICAL_FACILITIES",
    "CRITICAL_INFRASTRUCTURE",
    "INCIDENT_CONTAINMENT",
    "PUBLIC_SERVICE_CONTINUITY",
    "SCHEDULE_CONVENIENCE",
]
DataQuality = Literal[
    "VERIFIED_DATA", "MIXED", "UNVERIFIED_DATA", "SIMULATED_DATA", "INSUFFICIENT_DATA"
]


class RecommendedAction(BaseModel):
    action_id: str = Field(description="A01, A02... unique within the decision")
    department: ActionOwner = Field(description="Department responsible for the action")
    kind: ActionKind
    action: str
    reason: str
    priority: ActionPriority
    priority_rule: Criterion = Field(description="The priority criterion the action serves")
    supporting_evidence: list[str]
    evidence_refs: list[str] = Field(description="Impact or evidence IDs the action rests on")
    verification_required: bool
    verification_requirement: str | None
    depends_on: list[str] = Field(
        default_factory=list, description="Actions to complete first (from conflict resolution)"
    )
    source: Literal["RULE"] = "RULE"
    status: Literal["RECOMMENDED"] = "RECOMMENDED"


class ActionReason(BaseModel):
    action_id: str
    reason: str


class InvolvedDepartment(BaseModel):
    department: DepartmentCode
    role: Literal["PRIMARY", "COORDINATING", "VERIFY_ONLY"] = Field(
        description="PRIMARY owns the response. COORDINATING: real data supports an impact on "
        "it. VERIFY_ONLY: only simulated, assumed or outdated data suggests one; it is asked to "
        "confirm, not to act."
    )
    strongest_impact: ImpactStatus | None
    reason: str
    impact_ids: list[str]


class DecisionImpact(BaseModel):
    impact_id: str
    status: ImpactStatus
    source: Literal["GIS", "DEPENDENCY_CONFIG", "RULE", "SCHEDULE", "REQUIREMENT"]
    department: DepartmentCode | None
    description: str
    entity_reference: str | None
    entity_name: str | None
    entity_category: str | None
    data_source: str | None
    reliability_status: str | None
    simulated: bool
    distance_meters: float | None
    evidence: list[str]


class EvidenceItem(BaseModel):
    evidence_id: str
    type: str
    source: str | None
    detail: str
    reliability_status: str | None = None
    simulated: bool = False


class DataReliabilityOut(BaseModel):
    overall: DataQuality
    subject_reliability: str | None = Field(description="Of the incident or planned work")
    records_by_reliability: dict[str, int]
    simulated_records: list[str]
    verified_records: int
    explanation: str
    notes: list[str]


class MissingItem(BaseModel):
    item: str
    kind: Literal["DATASET", "REPORT", "VERIFICATION", "ACCESS"]
    source: Literal["RULE", "AI"]


class ConflictOption(BaseModel):
    option_id: str
    description: str
    protects: list[Criterion]
    compromises: list[Criterion]


class Conflict(BaseModel):
    conflict_id: str
    rule_id: str
    departments: list[ActionOwner]
    action_ids: list[str]
    related_refs: list[str]
    description: str
    reason: str
    options: list[ConflictOption]
    recommended_option_id: str
    resolution_explanation: str
    requires_human_review: bool


class PriorityRule(BaseModel):
    rank: int
    criterion: Criterion
    description: str


class OverlappingActivity(BaseModel):
    entity_type: Literal["PLANNED_WORK", "INCIDENT"]
    entity_id: uuid.UUID
    reference: str
    title: str
    department: DepartmentCode
    status: str
    distance_meters: float
    planned_start: datetime | None
    planned_end: datetime | None
    reliability_status: str


class IncidentUnderstanding(BaseModel):
    subject_type: Literal["INCIDENT", "PLANNED_WORK"]
    reference: str
    title: str
    category: str = Field(description="Incident category, or the planned work type")
    category_source: str
    reported_department: DepartmentCode
    severity: str | None
    situation: str | None
    location_available: bool
    location_description: str | None
    planned_start: datetime | None = None
    planned_end: datetime | None = None
    coordination_requirements: list[str] = Field(default_factory=list)
    problem_statement: str = Field(description="Deterministic statement built from the record")
    ai_detected_problem: str | None = Field(
        default=None, description="Gemini's reading of the report text (AI-generated)"
    )


class AIExplanation(BaseModel):
    status: Literal["SUCCEEDED", "NOT_CONFIGURED", "UNAVAILABLE", "INVALID_RESPONSE"]
    label: str
    model_name: str | None
    error: str | None
    summary: str | None
    action_rationales: dict[str, str] = Field(
        default_factory=dict, description="Keyed by action_id; only existing actions"
    )
    considerations: list[str] = Field(default_factory=list)
    cautions: list[str] = Field(default_factory=list)


class DecisionResult(BaseModel):
    """What is stored in agent_decisions.decision_result."""

    decision_id: uuid.UUID
    decision_type: DecisionType
    agent: dict[str, str]
    incident_id: uuid.UUID | None
    planned_work_id: uuid.UUID | None
    source_analysis_id: uuid.UUID | None = Field(
        description="The incident analysis (Phase 09-10) this decision is built on"
    )
    summary: str = Field(description="Deterministic overall decision summary")
    primary_department: DepartmentCode
    involved_departments: list[InvolvedDepartment]
    incident_understanding: IncidentUnderstanding
    identified_impacts: list[DecisionImpact]
    confirmed_impacts: list[DecisionImpact]
    potential_impacts: list[DecisionImpact]
    unverified_impacts: list[DecisionImpact]
    unknown_impacts: list[DecisionImpact]
    overlapping_activities: list[OverlappingActivity]
    recommended_actions: list[RecommendedAction]
    action_reasons: list[ActionReason]
    supporting_evidence: list[EvidenceItem]
    data_reliability: DataReliabilityOut
    conflicts: list[Conflict]
    priority_rules: list[PriorityRule]
    risk_level: RiskLevel
    risk_explanation: str
    confidence_level: ConfidenceLevel
    confidence_explanation: str
    missing_information: list[MissingItem]
    human_review_required: Literal[True] = Field(
        description="Always true: every decision is a recommendation for human review"
    )
    immediate_review_required: bool = Field(description="Emergency: review it now")
    human_review_reasons: list[str]
    execution_status: Literal["NOT_EXECUTED"] = "NOT_EXECUTED"
    ai_explanation: AIExplanation
    cross_department: DecisionCoordinationOut | None = Field(
        default=None,
        description="Incident decisions: the stored cross-department impact analysis the "
        "decision cites (verified dependencies, unknowns, departments). None for planned work "
        "and for decisions made before it existed.",
    )
    result_sources: dict[str, list[str]]
    sources_used: dict[str, Any]
    generated_at: datetime


class DecisionReviewOut(BaseModel):
    status: ApprovalDecision = Field(
        description="PENDING until the approval workflow (next phase) records a decision"
    )


class DecisionResponse(DecisionResult):
    requested_by: uuid.UUID | None
    model_name: str
    review: DecisionReviewOut


class DecisionSummary(BaseModel):
    decision_id: uuid.UUID
    decision_type: DecisionType
    incident_id: uuid.UUID | None
    planned_work_id: uuid.UUID | None
    summary: str
    primary_department: DepartmentCode
    involved_departments: list[DepartmentCode]
    risk_level: RiskLevel
    confidence_level: ConfidenceLevel
    actions: int
    conflicts: int
    immediate_review_required: bool
    ai_status: str
    review: DecisionReviewOut
    generated_at: datetime


class DecisionHistory(BaseModel):
    items: list[DecisionSummary]
    total: int
    limit: int
    offset: int
