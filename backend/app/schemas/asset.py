import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import Field

from app.models.enums import AssetCategory, AssetVerificationStatus, DataReliability
from app.schemas.base import InputSchema, LongText, ResponseSchema, Title
from app.schemas.geo import Geometry, GeometryFromDB, PointFromDB

AssetCode = Annotated[str, Field(min_length=1, max_length=64)]
DataSource = Annotated[str, Field(min_length=1, max_length=200)]


class InfrastructureAssetCreate(InputSchema):
    """New asset records always start UNVERIFIED; verification is recorded separately."""

    asset_code: AssetCode
    name: Title
    category: AssetCategory
    department_id: uuid.UUID
    description: LongText | None = None
    geometry: Geometry
    properties: dict[str, Any] = Field(default_factory=dict)
    data_source: DataSource
    data_reliability: DataReliability = DataReliability.UNKNOWN


class InfrastructureAssetUpdate(InputSchema):
    name: Title | None = None
    description: LongText | None = None
    geometry: Geometry | None = None
    properties: dict[str, Any] | None = None
    data_source: DataSource | None = None
    data_reliability: DataReliability | None = None


class InfrastructureAssetResponse(ResponseSchema):
    id: uuid.UUID
    asset_code: str
    name: str
    category: AssetCategory
    department_id: uuid.UUID
    description: str | None
    geometry: GeometryFromDB
    location: PointFromDB | None
    properties: dict[str, Any]
    data_source: str
    data_reliability: DataReliability
    verification_status: AssetVerificationStatus
    last_verified_at: datetime | None
    created_at: datetime
    updated_at: datetime
