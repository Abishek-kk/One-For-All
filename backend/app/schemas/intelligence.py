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
    RelationshipBasis,
    RelationshipType,
    ReliabilityStatus,
    RiskLevel,
)
from app.schemas.base import InputSchema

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
