"""Cross-department impact coordination (app.intelligence.cross_department): stored result and
API responses."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import (
    DepartmentCode,
    ImpactFindingClass,
    ImpactUnknownReason,
    RelationshipBasis,
)

DataBasis = Literal["REAL", "SIMULATED", "MIXED", "NONE"]
SupportLevel = Literal["SUPPORTED", "UNVERIFIED"]
Relevance = Literal[
    "PRIMARY",
    "POTENTIALLY_AFFECTED",
    "LINKED_BY_DEPENDENCY",
    "NEARBY_ONLY",
    "UNDETERMINED",
    "NOT_INDICATED",
]
StrongestEvidence = Literal[
    "VERIFIED_DEPENDENCY", "POSSIBLE_IMPACT", "SPATIAL_PROXIMITY", "UNKNOWN", "NONE"
]
EvidenceKind = Literal[
    "GIS_MEASUREMENT",
    "DEPENDENCY_CONFIG",
    "RULE",
    "REPORT_TEXT",
    "DATA_RELIABILITY",
    "DATASET_COVERAGE",
    "ACCESS",
    "INCIDENT_RECORD",
]


class EntityRefOut(BaseModel):
    entity_type: Literal["INFRASTRUCTURE_ASSET", "PLACE"]
    entity_id: uuid.UUID
    reference: str
    name: str
    category: str
    department: DepartmentCode | None
    data_source: str
    reliability_status: str
    simulated: bool = Field(description="SIMULATED sample data: not real infrastructure")
    verification_status: str


class RelationshipOut(BaseModel):
    type: str = Field(
        description="SPATIAL_PROXIMITY, WITHIN_AFFECTED_AREA, NEAR_IMPORTANT_PLACE, DEPENDS_ON, "
        "DEPENDS_ON_NEARBY_ASSET or CROSS_DEPARTMENT_RULE"
    )
    basis: RelationshipBasis = Field(
        description="SPATIAL: measured location only. CONFIRMED / ASSUMED / SIMULATED: a "
        "declared dependency"
    )
    distance_meters: float | None = None
    path: list[str] = Field(default_factory=list)
    dependency_type: str | None = None
    declared_basis: RelationshipBasis | None = None
    rule_id: str | None = None
    depth: int | None = None


class EvidenceOut(BaseModel):
    kind: EvidenceKind
    detail: str
    source: str | None = None


class FindingOut(BaseModel):
    finding_id: str
    finding_class: ImpactFindingClass
    department: DepartmentCode | None = Field(description="The department concerned first")
    departments: list[DepartmentCode]
    cross_department: bool = Field(description="Concerns a department other than the primary")
    statement: str
    subject: EntityRefOut | None
    related: EntityRefOut | None = Field(
        description="The supplier of a dependency, or the nearby asset a dependent relies on"
    )
    relationship: RelationshipOut | None
    connection_established: bool = Field(
        description="True only for VERIFIED_DEPENDENCY. Proximity never establishes one."
    )
    support_level: SupportLevel | None = Field(
        description="POSSIBLE_IMPACT only: SUPPORTED by real data (and verified dependencies), "
        "or UNVERIFIED"
    )
    unknown_reason: ImpactUnknownReason | None
    data_basis: DataBasis
    critical_facility: bool
    sensitive_facility: bool
    evidence: list[EvidenceOut]
    supporting_finding_ids: list[str]
    verification_action: str | None


class ClassCounts(BaseModel):
    VERIFIED_DEPENDENCY: int
    POSSIBLE_IMPACT: int
    SPATIAL_PROXIMITY: int
    UNKNOWN: int


class DataCoverageOut(BaseModel):
    visible_assets: int
    real_assets: int
    simulated_assets: int


class DepartmentAssessmentOut(BaseModel):
    department: DepartmentCode
    name: str
    is_primary: bool
    relevance: Relevance
    potentially_relevant: bool
    strongest_evidence: StrongestEvidence
    reason: str
    reasons: list[str]
    counts: ClassCounts
    supported_possible_impacts: int
    finding_ids: list[str]
    data_coverage: DataCoverageOut


class RelevantDepartmentOut(BaseModel):
    department: DepartmentCode
    name: str
    relevance: Relevance
    strongest_evidence: StrongestEvidence
    reason: str


class CriticalFacilityOut(BaseModel):
    finding_id: str
    name: str
    category: str
    distance_meters: float | None
    critical: bool = Field(description="Hospital")
    sensitive: bool = Field(description="School, college or public facility")
    data_source: str
    simulated: bool


class CoordinationIncidentOut(BaseModel):
    incident_id: uuid.UUID
    reference: str
    title: str
    category: str
    department: DepartmentCode
    reliability_status: str
    location_available: bool


class DataBasisOut(BaseModel):
    real_records: int
    simulated_records: int
    by_data_source: dict[str, int]


class SearchOut(BaseModel):
    asset_radius_m: float | None
    place_radius_m: float | None
    max_dependency_depth: int | None
    dependency_config_entries: int
    rules_evaluated: list[str]


class CoordinationResult(BaseModel):
    """What app.intelligence.cross_department.build returns (validated before storage)."""

    version: str
    incident: CoordinationIncidentOut
    primary_department: DepartmentCode
    relevant_departments: list[RelevantDepartmentOut] = Field(
        description="Other departments the evidence makes potentially relevant, strongest first"
    )
    departments: list[DepartmentAssessmentOut] = Field(description="All four departments")
    findings: list[FindingOut]
    critical_facilities: list[CriticalFacilityOut]
    counts: ClassCounts
    data_basis: DataBasisOut
    search: SearchOut
    summary: str = Field(description="Deterministic summary")
    attribution: str | None
    notes: list[str]


class CoordinationOut(CoordinationResult):
    coordination_id: uuid.UUID
    incident_id: uuid.UUID
    requested_by: uuid.UUID | None
    agent: dict[str, str]
    execution_status: Literal["NOT_EXECUTED"] = Field(
        default="NOT_EXECUTED", description="Information only: nothing is executed"
    )
    findings_filtered: bool = Field(
        default=False, description="True when finding_class or department filters were applied"
    )
    created_at: datetime


class CoordinationSummaryOut(BaseModel):
    coordination_id: uuid.UUID
    incident_id: uuid.UUID
    incident_reference: str
    primary_department: DepartmentCode
    relevant_departments: list[DepartmentCode]
    counts: ClassCounts
    location_available: bool
    uses_simulated_data: bool
    summary: str
    created_at: datetime


class CoordinationList(BaseModel):
    items: list[CoordinationSummaryOut]
    total: int
    limit: int
    offset: int


class DecisionCoordinationOut(BaseModel):
    """The cross-department block of an incident decision by the central agent."""

    coordination_id: uuid.UUID
    summary: str
    relevant_departments: list[RelevantDepartmentOut]
    counts: ClassCounts
    verified_dependencies: list[str] = Field(description="Statements, real data only")
    critical_facilities: list[str]
    unknowns: list[str]
