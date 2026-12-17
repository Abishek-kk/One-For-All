import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from geoalchemy2 import WKBElement
from sqlalchemy import CheckConstraint, Computed, DateTime, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import AssetCategory, AssetVerificationStatus, DataReliability
from app.models.types import (
    TimestampMixin,
    any_geometry_type,
    enum_column,
    geometry_type_check,
    point_type,
    uuid_pk,
)

if TYPE_CHECKING:
    from app.models.department import Department


class InfrastructureAsset(TimestampMixin, Base):
    """A mapped piece of city infrastructure: a pipe (line), a substation (point), a landfill
    (polygon) and so on. Every record carries its source, how reliable that source is, and
    whether it has been verified on site; imported data starts UNVERIFIED."""

    __tablename__ = "infrastructure_assets"
    __table_args__ = (
        CheckConstraint(geometry_type_check("geometry"), name="geometry_type"),
        CheckConstraint(
            "verification_status <> 'VERIFIED' OR last_verified_at IS NOT NULL",
            name="verified_has_timestamp",
        ),
        Index("ix_infrastructure_assets_geometry", "geometry", postgresql_using="gist"),
        Index("ix_infrastructure_assets_location", "location", postgresql_using="gist"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    # Identifier in the owning department's register or source dataset.
    asset_code: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    category: Mapped[AssetCategory] = mapped_column(
        enum_column(AssetCategory, "asset_category"), index=True
    )
    department_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"), index=True
    )
    description: Mapped[str | None] = mapped_column(Text)
    # The full shape: LineString for pipes and roads, Polygon for facilities, Point for
    # poles or valves (or their Multi* forms).
    geometry: Mapped[WKBElement] = mapped_column(any_geometry_type())
    # A representative point inside the shape, for map markers and nearest-asset search.
    # Computed by PostgreSQL from `geometry`; never written directly.
    location: Mapped[WKBElement | None] = mapped_column(
        point_type(), Computed("ST_PointOnSurface(geometry)", persisted=True)
    )
    # Category-specific attributes (diameter, material, voltage, capacity...).
    properties: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb"), default=dict
    )
    data_source: Mapped[str] = mapped_column(String(200))
    data_reliability: Mapped[DataReliability] = mapped_column(
        enum_column(DataReliability, "data_reliability"),
        server_default=DataReliability.UNKNOWN.value,
        default=DataReliability.UNKNOWN,
    )
    verification_status: Mapped[AssetVerificationStatus] = mapped_column(
        enum_column(AssetVerificationStatus, "asset_verification_status"),
        server_default=AssetVerificationStatus.UNVERIFIED.value,
        default=AssetVerificationStatus.UNVERIFIED,
    )
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    department: Mapped["Department"] = relationship(back_populates="assets")

    def __repr__(self) -> str:
        return f"InfrastructureAsset(asset_code={self.asset_code!r})"
