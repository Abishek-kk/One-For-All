import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from geoalchemy2 import WKBElement
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Sequence, String, Text, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import CoordinationRequirement, PlannedWorkStatus
from app.models.types import (
    TimestampMixin,
    any_geometry_type,
    enum_column,
    geometry_type_check,
    point_type,
    uuid_pk,
)

if TYPE_CHECKING:
    from app.models.action_plan import ActionPlan
    from app.models.department import Department
    from app.models.evidence import Evidence
    from app.models.user import User

work_number_seq = Sequence("planned_work_number_seq", metadata=Base.metadata)

_REQUIREMENTS = ", ".join(f"'{item.value}'" for item in CoordinationRequirement)


class PlannedWork(TimestampMixin, Base):
    """Maintenance or construction a department intends to carry out. Submitted for review so
    it can be coordinated with other departments before approval."""

    __tablename__ = "planned_works"
    __table_args__ = (
        CheckConstraint("work_number ~ '^PW-[0-9]{6,}$'", name="work_number_format"),
        CheckConstraint("planned_end > planned_start", name="planned_end_after_start"),
        CheckConstraint(geometry_type_check("geometry"), name="geometry_type"),
        CheckConstraint(
            f"coordination_requirements <@ ARRAY[{_REQUIREMENTS}]::varchar[]",
            name="coordination_requirements_values",
        ),
        Index("ix_planned_works_status", "status"),
        # Works starting in a time window (scheduling and conflict checks).
        Index("ix_planned_works_planned_start", "planned_start"),
        Index("ix_planned_works_location", "location", postgresql_using="gist"),
        Index("ix_planned_works_geometry", "geometry", postgresql_using="gist"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    work_number: Mapped[str] = mapped_column(
        String(20),
        unique=True,
        server_default=text("'PW-' || lpad(nextval('planned_work_number_seq')::text, 6, '0')"),
    )
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    department_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"), index=True
    )
    submitted_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    # Department-specific category code, e.g. VALVE_REPLACEMENT or RESURFACING.
    work_type: Mapped[str] = mapped_column(String(64))
    # GPS point, only when the submitter was on site. The text description is always given.
    location: Mapped[WKBElement | None] = mapped_column(point_type())
    location_description: Mapped[str] = mapped_column(String(255))
    # Work zone, when drawn or known.
    geometry: Mapped[WKBElement | None] = mapped_column(any_geometry_type())
    planned_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    planned_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    coordination_requirements: Mapped[list[str]] = mapped_column(
        ARRAY(String(40)), server_default=text("'{}'::varchar[]"), default=list
    )
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[PlannedWorkStatus] = mapped_column(
        enum_column(PlannedWorkStatus, "planned_work_status"),
        server_default=PlannedWorkStatus.SUBMITTED.value,
        default=PlannedWorkStatus.SUBMITTED,
    )

    department: Mapped["Department"] = relationship()
    submitter: Mapped["User"] = relationship()
    evidence: Mapped[list["Evidence"]] = relationship(
        back_populates="planned_work", passive_deletes="all"
    )
    action_plans: Mapped[list["ActionPlan"]] = relationship(
        back_populates="planned_work", passive_deletes="all"
    )

    def __repr__(self) -> str:
        return f"PlannedWork(work_number={self.work_number!r})"
