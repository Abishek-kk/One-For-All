"""Incident intelligence API bodies (Phase 09-10).

Deterministic results (GIS, dependency configuration, rules) and the AI-generated
interpretation are kept apart: everything produced by Gemini is under `ai_interpretation`, or
marked `"source": "AI"` in `missing_information` / `recommended_verification_actions`.
"""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models.enums import (
    AnalysisReviewStatus,
    AnalysisStatus,
    ConfidenceLevel,
    DepartmentCode,
    ImpactStatus,
    IncidentCategory,
    IncidentStatus,
    RelationshipBasis,
    RelationshipType,
    ReliabilityStatus,
    RiskLevel,
)
from app.schemas.base import InputSchema
from app.schemas.decision_agent import DecisionResponse
from app.schemas.reports import IncidentOut

Source = Literal["RULE", "AI"]


class ClassificationOut(BaseModel):
    category: IncidentCategory | Literal["UNKNOWN"]
    department: DepartmentCode | None
    source: Literal["INCIDENT_TYPE", "KEYWORDS", "NONE"]
    matched_keywords: list[str]
    explanation: str
    notes: list[str]


class ImpactEntity(BaseModel):
    entity_id: uuid.UUID
    entity_type: str = Field(description="INFRASTRUCTURE_ASSET or PLACE")
    reference: str
    name: str
    category: str
    data_source: str
    verification_status: str
    reliability_status: ReliabilityStatus
    simulated: bool


class CascadeImpact(BaseModel):
    impact_id: str
    order: int = Field(description="1 = direct (near the incident), 2+ = second-order")
    status: ImpactStatus
    confidence_level: ConfidenceLevel
    source: Literal["GIS", "DEPENDENCY_CONFIG", "RULE"]
    rule_id: str | None
    department: str | None = Field(description="Department that would be affected")
    entity: ImpactEntity | None
    relationship: RelationshipType | None
    basis: RelationshipBasis
    distance_meters: float | None
    path: list[str] = Field(description="References from the incident to the affected entity")
    evidence: list[str]
    explanation: str
    verification_action: str | None


class AffectedDepartment(BaseModel):
    department: str
    status: ImpactStatus = Field(description="Strongest status among its impacts")
    impact_ids: list[str]
    sources: list[str]


class RiskPoint(BaseModel):
    rule: str
    points: int
    detail: str


class RiskOut(BaseModel):
    level: RiskLevel
    points: int
    breakdown: list[RiskPoint]
    floors_applied: list[str]
    emergency_indicators: list[str]
    provisional: bool
    requires_immediate_human_review: bool
    explanation: str
    note: str


class ConfidenceFactor(BaseModel):
    value: float
    weight: float


class ConfidenceOut(BaseModel):
    level: ConfidenceLevel
    heuristic_score: float
    score_label: str
    factors: dict[str, ConfidenceFactor]
    reasons: list[str]


class EvidenceItem(BaseModel):
    type: str
    source: str | None
    detail: str


class MissingItem(BaseModel):
    item: str
    source: Source


class VerificationAction(BaseModel):
    action: str
    source: Source
    impact_id: str | None
    # Why it is recommended and what supports it (absent in analyses stored before these
    # fields were added).
    reason: str | None = None
    evidence: list[str] = Field(default_factory=list)


class AIInterpretationOut(BaseModel):
    status: Literal["SUCCEEDED", "REUSED", "NOT_CONFIGURED", "UNAVAILABLE", "INVALID_RESPONSE"]
    label: str
    model_name: str | None
    reused_from_analysis_id: uuid.UUID | None
    error: str | None
    result: dict[str, Any] | None = Field(
        description="Validated Gemini output; null unless status is SUCCEEDED or REUSED"
    )
    notes: list[str]


class AnalysisResult(BaseModel):
    """What is stored in incident_analyses.analysis_result."""

    analysis_id: uuid.UUID
    incident_id: uuid.UUID
    incident_number: str
    analyzed_at: datetime
    detected_category: IncidentCategory | Literal["UNKNOWN"]
    category_source: Literal["INCIDENT_TYPE", "KEYWORDS", "AI", "NONE"]
    classification: ClassificationOut
    primary_department: DepartmentCode
    affected_departments: list[AffectedDepartment]
    confirmed_impacts: list[CascadeImpact]
    potential_impacts: list[CascadeImpact]
    unverified_impacts: list[CascadeImpact]
    unknown_impacts: list[CascadeImpact]
    risk_level: RiskLevel
    risk: RiskOut
    confidence_level: ConfidenceLevel
    heuristic_confidence_score: float = Field(
        ge=0, le=1, description="Prototype heuristic score, not a calibrated probability"
    )
    confidence: ConfidenceOut
    requires_immediate_human_review: bool
    evidence: list[EvidenceItem]
    missing_information: list[MissingItem]
    recommended_verification_actions: list[VerificationAction]
    explanation: str
    ai_interpretation: AIInterpretationOut
    result_sources: dict[str, list[str]]
    sources_used: dict[str, Any]


class ReviewOut(BaseModel):
    status: AnalysisReviewStatus
    reviewed_by: uuid.UUID | None
    reviewed_at: datetime | None
    reviewed_category: IncidentCategory | None
    notes: str | None


class AnalysisResponse(AnalysisResult):
    analysis_status: AnalysisStatus
    model_name: str
    requested_by: uuid.UUID | None
    created_at: datetime
    review: ReviewOut


class AnalysisSummary(BaseModel):
    analysis_id: uuid.UUID
    incident_id: uuid.UUID
    analysis_status: AnalysisStatus
    model_name: str
    ai_status: str
    detected_category: str
    risk_level: RiskLevel
    confidence_level: ConfidenceLevel
    requires_immediate_human_review: bool
    review: ReviewOut
    created_at: datetime


class AnalysisHistory(BaseModel):
    items: list[AnalysisSummary]
    total: int
    limit: int
    offset: int


class AnalysisReviewRequest(InputSchema):
    decision: Literal["ACCEPTED", "CORRECTED", "REJECTED"]
    corrected_category: IncidentCategory | None = Field(
        default=None, description="Required when decision is CORRECTED"
    )
    notes: str | None = Field(default=None, max_length=2000)


AnalysisState = Literal["COMPLETED", "PENDING", "FAILED", "NOT_ANALYSED", "RESTRICTED"]


class IncidentAnalysisStatus(BaseModel):
    """GET /intelligence/incidents/{id}/analysis: the incident and its latest analysis visible
    to the reader, or why there is none yet."""

    incident: IncidentOut
    state: AnalysisState = Field(
        description="COMPLETED: `analysis` is set. PENDING: the automatic analysis is running; "
        "poll again. FAILED: it did not complete. NOT_ANALYSED: none run. RESTRICTED: one "
        "exists but was built from records outside the reader's access."
    )
    message: str
    analysis: AnalysisResponse | None
    last_event_at: datetime | None = Field(
        description="When the analysis was last scheduled, completed or failed"
    )
    can_request_analysis: bool = Field(
        description="Whether the reader may run a new analysis (department or central admins)"
    )
    poll_after_seconds: int | None = Field(description="Set while PENDING")
    decision: DecisionResponse | None = Field(
        default=None,
        description="The latest coordinated decision of the central agent visible to the "
        "reader, if one has been run (recommendations only, nothing executed)",
    )


class RecentAnalysisItem(BaseModel):
    incident_id: uuid.UUID
    incident_number: str
    title: str
    department: DepartmentCode
    incident_status: IncidentStatus
    state: Literal["COMPLETED", "PENDING"]
    analysis_id: uuid.UUID | None
    analysis_status: AnalysisStatus | None
    ai_status: str | None
    review_status: AnalysisReviewStatus | None
    risk_level: RiskLevel | None
    confidence_level: ConfidenceLevel | None
    requires_immediate_human_review: bool | None
    affected_departments: list[str] = Field(
        description="Primary department first, then departments with a confirmed, potential or "
        "unverified impact (UNKNOWN impacts are not counted)"
    )
    updated_at: datetime


class RecentAnalyses(BaseModel):
    items: list[RecentAnalysisItem]
