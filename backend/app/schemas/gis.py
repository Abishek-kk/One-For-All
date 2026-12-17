"""GIS responses, shaped for react-native-maps.

* Infrastructure and nearby assets: GeoJSON FeatureCollections (any geometry). Pass them to
  `<Geojson geojson={...} />`, or use `properties.latitude/longitude` for a `<Marker>`.
* Places and incidents: flat marker lists with `latitude` / `longitude`.
"""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.gis.sources import normalize_source
from app.models.enums import (
    AssetCategory,
    AssetVerificationStatus,
    DataReliability,
    DepartmentCode,
    IncidentStatus,
    PlaceCategory,
    Severity,
)
from app.schemas.base import InputSchema
from app.schemas.geo import Geometry


class LatLon(BaseModel):
    latitude: float
    longitude: float


class AssetProperties(BaseModel):
    id: uuid.UUID
    asset_code: str
    name: str
    category: AssetCategory
    department_code: DepartmentCode
    description: str | None
    data_source: str = Field(description="OPENSTREETMAP, SIMULATED, or an official source")
    simulated: bool = Field(description="True for synthetic sample data: not real")
    data_reliability: DataReliability
    verification_status: AssetVerificationStatus
    latitude: float | None = Field(description="Marker position (nearest point when searching)")
    longitude: float | None
    distance_m: float | None = Field(description="Only in nearby searches")
    attributes: dict[str, Any]


class AssetFeature(BaseModel):
    type: Literal["Feature"] = "Feature"
    id: uuid.UUID
    geometry: Geometry
    properties: AssetProperties


class AssetFeatureCollection(BaseModel):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[AssetFeature]
    total: int
    limit: int
    offset: int
    attribution: str | None = None


class NearbyAssetsResponse(BaseModel):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    center: LatLon
    radius_m: float
    features: list[AssetFeature]
    attribution: str | None = None


class PlaceMarker(BaseModel):
    id: uuid.UUID
    name: str
    category: PlaceCategory
    latitude: float
    longitude: float
    distance_m: float
    address: str | None
    data_source: str
    source_ref: str


class NearbyPlacesResponse(BaseModel):
    center: LatLon
    radius_m: float
    items: list[PlaceMarker]
    attribution: str | None = None


class DepartmentTag(BaseModel):
    id: uuid.UUID
    code: DepartmentCode
    name: str


class IncidentMarker(BaseModel):
    id: uuid.UUID
    incident_number: str
    title: str
    department: DepartmentTag
    severity: Severity
    status: IncidentStatus
    latitude: float
    longitude: float
    reported_at: datetime


class IncidentMapResponse(BaseModel):
    items: list[IncidentMarker]
    total: int
    limit: int
    offset: int


class GeoJSONImportRequest(InputSchema):
    data_source: str = Field(
        examples=["SIMULATED", "OPENSTREETMAP", "OFFICIAL:CMWSSB"],
        description="Where the data comes from. SIMULATED marks synthetic sample data.",
    )
    geojson: dict[str, Any] = Field(description="A GeoJSON FeatureCollection (EPSG:4326).")

    @field_validator("data_source")
    @classmethod
    def _source(cls, value: str) -> str:
        return normalize_source(value)


class ImportProblem(BaseModel):
    index: int
    ref: str | None
    reason: str


class ImportReportResponse(BaseModel):
    data_source: str
    total: int
    imported: int
    updated: int
    duplicates: int
    rejected: int
    errors: list[ImportProblem] = Field(description="First 100 rejected features and why")
