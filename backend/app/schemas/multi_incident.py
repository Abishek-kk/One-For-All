"""Multi-incident list for the central decision agent (GET /decision-agent/incidents).

The incident itself is the existing IncidentOut (the same shape as GET /incidents); the rest
says where its AI analysis stands and how ready it is for coordinated decision-making.
"""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import (
    AnalysisReviewStatus,
    AnalysisStatus,
    ApprovalDecision,
    ConfidenceLevel,
    DepartmentCode,
    IncidentLifecycle,
    IncidentStatus,
    RiskLevel,
    Severity,
)
from app.schemas.reports import IncidentOut

ListAnalysisState = Literal[
    "COMPLETED", "INCOMPLETE", "PENDING", "FAILED", "NOT_ANALYSED", "RESTRICTED"
]


class AnalysisSnapshot(BaseModel):
    """The latest analysis visible to the reader. Fields are null when the stored analysis
    lacks them or holds an unknown value (listed in `analysis_issues`)."""

    analysis_id: uuid.UUID
    analysis_status: AnalysisStatus | None
    created_at: datetime | None
    detected_category: str | None
    primary_department: DepartmentCode | None
    affected_departments: list[DepartmentCode] = Field(
        description="Departments with a confirmed, potential or unverified impact"
    )
    risk_level: RiskLevel | None
    confidence_level: ConfidenceLevel | None
    requires_immediate_human_review: bool | None
    ai_status: str | None
    review_status: AnalysisReviewStatus | None
    stale: bool = Field(description="The incident changed after this analysis was made")


class DecisionSnapshot(BaseModel):
    decision_id: uuid.UUID
    generated_at: datetime | None
    risk_level: RiskLevel
    immediate_review_required: bool
    review_status: ApprovalDecision
    actions: int


class PossibleDuplicate(BaseModel):
    incident_id: uuid.UUID
    incident_number: str
    title: str
    status: IncidentStatus
    reported_at: datetime
    distance_m: float


class MultiIncidentItem(BaseModel):
    incident: IncidentOut
    lifecycle: IncidentLifecycle = Field(description="PENDING, ACTIVE or CLOSED")
    distance_m: float | None = Field(description="From the location filter's point, when given")
    analysis_state: ListAnalysisState = Field(
        description="COMPLETED: `analysis` is complete. INCOMPLETE: an analysis exists but "
        "lacks fields or holds unknown values (`analysis_issues`). PENDING: the automatic "
        "analysis is running. FAILED: it did not complete. NOT_ANALYSED: none run. "
        "RESTRICTED: one exists but was built from records outside your access."
    )
    analysis_message: str
    analysis: AnalysisSnapshot | None
    analysis_issues: list[str]
    latest_decision: DecisionSnapshot | None = Field(
        description="The central agent's latest decision visible to you, if any"
    )
    possible_duplicates: list[PossibleDuplicate] = Field(
        description="Other unresolved incidents that may report the same problem (flag only)"
    )
    ready_for_decision: bool = Field(
        description="A complete, current analysis exists. When false, the central agent can "
        "still decide: it runs a new analysis first."
    )
    readiness_notes: list[str]


class NearFilter(BaseModel):
    latitude: float
    longitude: float
    radius_m: float


class AppliedFilters(BaseModel):
    lifecycle: IncidentLifecycle
    statuses: list[IncidentStatus] = Field(description="Statuses actually included")
    department_ids: list[uuid.UUID]
    departments: list[DepartmentCode]
    severities: list[Severity]
    reported_from: datetime | None
    reported_to: datetime | None
    bbox: list[float] | None
    near: NearFilter | None


class MultiIncidentSummary(BaseModel):
    """Counts over every incident matching the filters (not only this page)."""

    by_status: dict[str, int]
    by_department: dict[str, int]
    by_lifecycle: dict[str, int]


class MultiIncidentList(BaseModel):
    items: list[MultiIncidentItem]
    total: int
    limit: int
    offset: int
    sort: Literal["newest", "oldest", "severity", "distance"]
    filters: AppliedFilters
    summary: MultiIncidentSummary
    generated_at: datetime
    notes: list[str]
