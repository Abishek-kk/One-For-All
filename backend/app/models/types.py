"""Column helpers shared by all models: UUID keys, UTC timestamps, enums and PostGIS geometry."""

import uuid
from datetime import datetime
from enum import StrEnum

from geoalchemy2 import Geometry
from sqlalchemy import DateTime, Enum, Uuid, func, text
from sqlalchemy.orm import Mapped, mapped_column

# EPSG:4326 (WGS 84 longitude/latitude): what phone GPS, GeoJSON and most open city data use.
# Distances in metres come from casting to geography (ST_Distance(a::geography, b::geography)),
# so no local projected CRS is needed for storage.
SRID = 4326

# Geometry types an infrastructure feature or affected area may have.
ALLOWED_GEOMETRY_TYPES = (
    "POINT",
    "LINESTRING",
    "POLYGON",
    "MULTIPOINT",
    "MULTILINESTRING",
    "MULTIPOLYGON",
)


def geometry_type_check(column: str) -> str:
    """SQL for a CHECK constraint limiting a generic geometry column to the allowed types."""
    allowed = ", ".join(f"'{name}'" for name in ALLOWED_GEOMETRY_TYPES)
    return f"{column} IS NULL OR GeometryType({column}) IN ({allowed})"


def point_type() -> Geometry:
    # Spatial indexes are declared explicitly in each model's __table_args__ (GiST), so
    # Alembic sees and migrates them like any other index.
    return Geometry(geometry_type="POINT", srid=SRID, spatial_index=False)


def any_geometry_type() -> Geometry:
    return Geometry(geometry_type="GEOMETRY", srid=SRID, spatial_index=False)


def enum_column[E: StrEnum](enum: type[E], name: str) -> Enum:
    """VARCHAR + CHECK constraint named ck_<table>_<name>, storing the enum's value."""
    return Enum(
        enum,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=40,
        values_callable=lambda members: [member.value for member in members],
        validate_strings=True,
    )


def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )


def utc_now_column(*, nullable: bool = False, onupdate: bool = False) -> Mapped[datetime]:
    """TIMESTAMP WITH TIME ZONE defaulting to now(). The API connects with timezone=UTC."""
    return mapped_column(
        DateTime(timezone=True),
        nullable=nullable,
        server_default=func.now(),
        onupdate=func.now() if onupdate else None,
    )


class TimestampMixin:
    """created_at / updated_at. updated_at is refreshed by the ORM on every UPDATE it issues."""

    created_at: Mapped[datetime] = utc_now_column()
    updated_at: Mapped[datetime] = utc_now_column(onupdate=True)
