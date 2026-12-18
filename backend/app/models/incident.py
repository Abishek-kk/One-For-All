import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from geoalchemy2 import WKBElement
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Sequence, String, Text, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import IncidentSituation, IncidentStatus, Priority, Severity
from app.models.types import (
    any_geometry_type,
    enum_column,
    geometry_type_check,
    point_type,
    utc_now_column,
    uuid_pk,
)

if TYPE_CHECKING:
    from app.models.action_plan import ActionPlan
    from app.models.department import Department
    from app.models.evidence import Evidence
    from app.models.user import User

# Numbers come from a sequence, so concurrent reports never get the same INC-000123.
incident_number_seq = Sequence("incident_number_seq", metadata=Base.metadata)


class Incident(Base):
    """An unexpected problem reported from the field or by a monitoring source."""

    __tablename__ = "incidents"
    __table_args__ = (
        CheckConstraint("incident_number ~ '^INC-[0-9]{6,}$'", name="incident_number_format"),
        CheckConstraint(geometry_type_check("geometry"), name="geometry_type"),
        CheckConstraint(
            "resolved_at IS NULL OR resolved_at >= reported_at", name="resolved_after_reported"
        ),
        CheckConstraint(
            "status NOT IN ('RESOLVED', 'CLOSED') OR resolved_at IS NOT NULL",
            name="resolved_has_timestamp",
        ),
        # Open incidents by status, newest first (control room and dashboards).
        Index("ix_incidents_status_reported_at", "status", "reported_at"),
        # Incidents in a time window regardless of status (history, analytics).
        Index("ix_incidents_reported_at", "reported_at"),
        Index("ix_incidents_location", "location", postgresql_using="gist"),
        Index("ix_incidents_geometry", "geometry", postgresql_using="gist"),
        CheckConstraint(
            "location_source IS NULL OR location_source IN ('CITY_BLUEPRINT', 'GPS')",
            name="location_source_values",
        ),
        # Incidents associated with a City Blueprint feature (e.g. all reports on WP-0100).
        Index("ix_incidents_city_feature_ids", "city_feature_ids", postgresql_using="gin"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    incident_number: Mapped[str] = mapped_column(
        String(20),
        unique=True,
        server_default=text("'INC-' || lpad(nextval('incident_number_seq')::text, 6, '0')"),
    )
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    # Department-specific category code, e.g. PIPE_BURST or SIGNAL_FAILURE.
    incident_type: Mapped[str] = mapped_column(String(64))
    department_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"), index=True
    )
    # Null for incidents raised by an automated source rather than a person.
    reported_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[IncidentStatus] = mapped_column(
        enum_column(IncidentStatus, "incident_status"),
        server_default=IncidentStatus.REPORTED.value,
        default=IncidentStatus.REPORTED,
    )
    severity: Mapped[Severity] = mapped_column(enum_column(Severity, "severity"))
    priority: Mapped[Priority] = mapped_column(
        enum_column(Priority, "priority"),
        server_default=Priority.MEDIUM.value,
        default=Priority.MEDIUM,
    )
    situation: Mapped[IncidentSituation | None] = mapped_column(
        enum_column(IncidentSituation, "incident_situation")
    )
    # Where it was reported (GPS fix confirmed by the reporter).
    location: Mapped[WKBElement] = mapped_column(point_type())
    location_description: Mapped[str | None] = mapped_column(String(255))
    # Affected area, when known (for example a flooded street as a polygon).
    geometry: Mapped[WKBElement | None] = mapped_column(any_geometry_type())
    # How the location was chosen: CITY_BLUEPRINT (picked and checked on the simulated city
    # map) or GPS (older reports, or a server without the blueprint). Null on older rows.
    location_source: Mapped[str | None] = mapped_column(String(32))
    # City Blueprint references, set by the server when the point is inside the city:
    # the district (e.g. DIST-CBD) and the associated feature IDs (e.g. RD-0122, WP-0100).
    city_district_id: Mapped[str | None] = mapped_column(String(32), index=True)
    city_feature_ids: Mapped[list[str]] = mapped_column(
        ARRAY(String(64)), server_default=text("'{}'"), default=list
    )
    # Snapshot of the association (dataset version, district, features with relation and
    # distance), so the record still explains itself after the blueprint changes.
    city_reference: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    reported_at: Mapped[datetime] = utc_now_column()
    updated_at: Mapped[datetime] = utc_now_column(onupdate=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    department: Mapped["Department"] = relationship()
    reporter: Mapped["User | None"] = relationship(back_populates="reported_incidents")
    evidence: Mapped[list["Evidence"]] = relationship(
        back_populates="incident", passive_deletes="all"
    )
    action_plans: Mapped[list["ActionPlan"]] = relationship(
        back_populates="incident", passive_deletes="all"
    )

    def __repr__(self) -> str:
        return f"Incident(incident_number={self.incident_number!r})"
