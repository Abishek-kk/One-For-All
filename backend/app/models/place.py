import uuid
from typing import Any

from geoalchemy2 import WKBElement
from sqlalchemy import Index, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.enums import PlaceCategory
from app.models.types import TimestampMixin, enum_column, point_type, uuid_pk


class Place(TimestampMixin, Base):
    """A public place (school, hospital, park...) from a public map source such as
    OpenStreetMap. Not infrastructure, and not owned by a department: used to show what an
    incident or planned work is near. Areas are stored as a representative point."""

    __tablename__ = "places"
    __table_args__ = (
        # One row per source object (e.g. OPENSTREETMAP + way/123), so re-imports update.
        UniqueConstraint("data_source", "source_ref"),
        Index("ix_places_location", "location", postgresql_using="gist"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(200))
    category: Mapped[PlaceCategory] = mapped_column(
        enum_column(PlaceCategory, "place_category"), index=True
    )
    location: Mapped[WKBElement] = mapped_column(point_type())
    # Source tags kept as given (address, website, operator...).
    tags: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb"), default=dict
    )
    data_source: Mapped[str] = mapped_column(String(50))
    # The object's ID in its source, e.g. "node/6928752799".
    source_ref: Mapped[str] = mapped_column(String(64))

    def __repr__(self) -> str:
        return f"Place(name={self.name!r}, category={self.category!s})"
