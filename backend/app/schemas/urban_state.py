"""Responses of the shared urban state, dependency graph and potential-impact APIs (Phase 07-08).

Every record carries `data_source`, `verification_status` and a `reliability` block, so a client
can always tell verified, unverified, simulated, outdated and unknown information apart.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.core.security import AccessScope
from app.models.enums import (
    DataReliability,
    EntityType,
    RelationshipBasis,
    RelationshipType,
    ReliabilityStatus,
)
from app.schemas.gis import DepartmentTag, LatLon


class ReliabilityInfo(BaseModel):
    status: ReliabilityStatus
    simulated: bool = Field(description="True for synthetic sample data: not real")
    reasons: list[str]
    data_source: str | None
    source_timestamp: datetime | None = Field(description="When the record was last updated")
    verified_at: datetime | None = Field(description="Time of the supporting verification")


class UrbanEntity(BaseModel):
    entity_id: uuid.UUID
    entity_type: EntityType
    reference: str = Field(description="Asset code, INC-... or PW-... number")
    name: str
    category: str
    department: DepartmentTag
    status: str | None = Field(
        description="Incident / planned-work status. Null for assets: the register holds none"
    )
    is_active: bool
    location: LatLon | None = Field(description="Null when no GPS location is recorded")
    data_source: str
    verification_status: str
    last_updated: datetime
    reliability: ReliabilityInfo
    source_reliability: DataReliability | None = Field(
        default=None, description="Assets only: the trust level recorded for the source"
    )
    severity: str | None = None
    planned_start: datetime | None = None
    planned_end: datetime | None = None


class UrbanEntityPage(BaseModel):
    items: list[UrbanEntity]
    total: int
    limit: int
    offset: int


class Counts(BaseModel):
    total: int
    active: int


class StatusCounts(Counts):
    by_status: dict[str, int]


class InfrastructureCounts(BaseModel):
    total: int
    by_category: dict[str, int]
    by_data_source: dict[str, int]
    simulated: int


class DepartmentSummary(BaseModel):
    department: DepartmentTag
    incidents: Counts
    planned_work: Counts
    infrastructure_assets: int
    reliability: dict[ReliabilityStatus, int]


class ReliabilitySummary(BaseModel):
    overall: dict[ReliabilityStatus, int]
    by_entity_type: dict[EntityType, dict[ReliabilityStatus, int]]


class UrbanStateOverview(BaseModel):
    generated_at: datetime
    scope: AccessScope = Field(description="What the counts cover: CITY, DEPARTMENT or OWN")
    incidents: StatusCounts
    planned_work: StatusCounts
    infrastructure: InfrastructureCounts
    departments: list[DepartmentSummary]
    reliability: ReliabilitySummary
    notes: list[str]


# ------------------------------------------------------------------------- dependency graph


class GraphNode(UrbanEntity):
    is_center: bool


class GraphEdge(BaseModel):
    source: uuid.UUID
    target: uuid.UUID
    relationship_type: RelationshipType
    basis: RelationshipBasis
    distance_m: float | None = Field(description="Only for spatial relationships")
    dependency_type: str | None = Field(description="Only for DEPENDS_ON, e.g. POWER_SUPPLY")
    evidence: str | None = Field(description="Only for CONFIRMED dependencies")
    explanation: str


class GraphSummary(BaseModel):
    nodes: int
    edges: int
    by_relationship_type: dict[str, int]
    by_basis: dict[str, int]


class DependencyGraphResponse(BaseModel):
    entity_id: uuid.UUID
    entity_type: EntityType
    radius_m: float
    location_available: bool
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    summary: GraphSummary
    omitted_relationships: int = Field(
        description="Declared dependencies left out: outside your access or not in the database"
    )
    notes: list[str]


# ---------------------------------------------------------------------- potential impacts


class PotentialImpact(BaseModel):
    incident_id: uuid.UUID
    entity_id: uuid.UUID
    entity_type: str = Field(description="INFRASTRUCTURE_ASSET or PLACE")
    reference: str
    name: str
    category: str
    department: DepartmentTag | None = Field(description="Null for public places")
    relationship_type: RelationshipType
    relationship_basis: RelationshipBasis
    distance_meters: float | None = Field(description="When spatially calculated")
    via_entity_id: uuid.UUID | None = Field(
        description="For DEPENDS_ON_NEARBY_ASSET: the nearby asset depended on"
    )
    verification_status: str
    data_source: str
    reliability: ReliabilityInfo
    explanation: str


class DependencyLink(BaseModel):
    dependent_entity_id: uuid.UUID
    dependent_reference: str
    depends_on_entity_id: uuid.UUID
    depends_on_reference: str
    dependency_type: str
    basis: RelationshipBasis
    evidence: str | None
    explanation: str


class ImpactSearch(BaseModel):
    asset_radius_m: float
    place_radius_m: float


class ImpactSummary(BaseModel):
    potentially_affected: int
    nearby_infrastructure: int
    nearby_important_places: int
    dependents: int
    by_department: dict[str, int]
    by_reliability: dict[str, int]


class PotentialImpactsResponse(BaseModel):
    incident_id: uuid.UUID
    incident_number: str
    incident: UrbanEntity
    location_available: bool
    search: ImpactSearch
    nearby_infrastructure: list[PotentialImpact]
    nearby_important_places: list[PotentialImpact]
    confirmed_dependencies: list[DependencyLink]
    unconfirmed_dependencies: list[DependencyLink] = Field(
        description="ASSUMED or SIMULATED dependencies"
    )
    potentially_affected: list[PotentialImpact] = Field(
        description="All of the above in one list. Candidates for assessment, not confirmed "
        "damage or disruption."
    )
    summary: ImpactSummary
    omitted_relationships: int
    attribution: str | None
    notes: list[str]
