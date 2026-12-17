"""Planned-work conflicts: two scheduled or ongoing works that clash in time and in place, on a
road, in a service area or through infrastructure (app.intelligence.conflict_rules).

One row per pair of works (work_a_id < work_b_id), kept up to date by every detection run and
managed by administrators; every change is in work_conflict_events. The database itself refuses
a CONFIRMED conflict without a confirmed schedule overlap and a second confirmed ground, a
resolution on a conflict that is not RESOLVED, and a decision without a reason.
"""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import (
    ConflictCertainty,
    ConflictEventType,
    ConflictResolution,
    ConflictStatus,
    ConflictType,
    Severity,
)
from app.models.types import TimestampMixin, enum_column, uuid_pk

if TYPE_CHECKING:
    from app.models.planned_work import PlannedWork
    from app.models.user import User

MIN_NOTE = 10
_TYPES = ", ".join(f"'{item.value}'" for item in ConflictType)


class PlannedWorkConflict(TimestampMixin, Base):
    """A detected conflict between two planned works, with its grounds and status."""

    __tablename__ = "planned_work_conflicts"
    __table_args__ = (
        UniqueConstraint("work_a_id", "work_b_id"),
        CheckConstraint("work_a_id < work_b_id", name="ordered_pair"),
        CheckConstraint(
            f"conflict_types <@ ARRAY[{_TYPES}]::varchar[] AND cardinality(conflict_types) >= 2",
            name="conflict_types_values",
        ),
        CheckConstraint("confirmed_types <@ conflict_types", name="confirmed_types_subset"),
        # CONFIRMED needs a confirmed schedule overlap plus at least one other confirmed ground.
        CheckConstraint(
            "(certainty = 'CONFIRMED') = ('SCHEDULE_OVERLAP' = ANY(confirmed_types) "
            "AND cardinality(confirmed_types) >= 2)",
            name="confirmed_needs_two_grounds",
        ),
        CheckConstraint(
            "(status = 'RESOLVED') = (resolution IS NOT NULL)", name="resolution_when_resolved"
        ),
        CheckConstraint(
            f"status NOT IN ('RESOLVED', 'DISMISSED') "
            f"OR coalesce(char_length(status_note), 0) >= {MIN_NOTE}",
            name="decision_has_note",
        ),
        CheckConstraint(
            "chosen_alternative IS NULL OR status = 'RESOLVED'", name="alternative_when_resolved"
        ),
        CheckConstraint(
            "overlap_start IS NULL OR overlap_end IS NULL OR overlap_end > overlap_start",
            name="overlap_window",
        ),
        CheckConstraint("distance_m IS NULL OR distance_m >= 0", name="distance_not_negative"),
        CheckConstraint("detection_count >= 1", name="detection_count_positive"),
        Index("ix_planned_work_conflicts_work_b_id", "work_b_id"),
        # The conflicts list: by status and certainty.
        Index("ix_planned_work_conflicts_status_certainty", "status", "certainty"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    work_a_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("planned_works.id", ondelete="RESTRICT")
    )
    work_b_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("planned_works.id", ondelete="RESTRICT")
    )
    certainty: Mapped[ConflictCertainty] = mapped_column(
        enum_column(ConflictCertainty, "conflict_certainty")
    )
    status: Mapped[ConflictStatus] = mapped_column(
        enum_column(ConflictStatus, "conflict_status"),
        server_default=ConflictStatus.OPEN.value,
        default=ConflictStatus.OPEN,
    )
    severity: Mapped[Severity] = mapped_column(enum_column(Severity, "severity"))
    # Every ground found (ConflictType values), and those established from recorded data.
    conflict_types: Mapped[list[str]] = mapped_column(ARRAY(String(40)))
    confirmed_types: Mapped[list[str]] = mapped_column(
        ARRAY(String(40)), server_default=text("'{}'::varchar[]"), default=list
    )
    cross_department: Mapped[bool] = mapped_column(Boolean)
    uses_simulated_data: Mapped[bool] = mapped_column(Boolean)
    # When both works would be under way. overlap_end is null when an end date is unknown;
    # both are null for a sequence (the works do not overlap).
    overlap_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    overlap_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Between the work zones (or GPS points); null when either has no location.
    distance_m: Mapped[float | None] = mapped_column(Float)
    # Hash of the material facts; a change reopens an acknowledged, resolved or dismissed one.
    fingerprint: Mapped[str] = mapped_column(String(64))
    # Works, time relation, grounds with evidence, severity points, alternatives, notes.
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB)
    rules_version: Mapped[str] = mapped_column(String(10))
    first_detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    detection_count: Mapped[int] = mapped_column(Integer, server_default=text("1"), default=1)
    status_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Null when detection changed the status (cleared or reopened automatically).
    status_changed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    status_note: Mapped[str | None] = mapped_column(Text)
    resolution: Mapped[ConflictResolution | None] = mapped_column(
        enum_column(ConflictResolution, "conflict_resolution")
    )
    # The recommended alternative the departments chose, if any (e.g. ALT1).
    chosen_alternative: Mapped[str | None] = mapped_column(String(10))

    work_a: Mapped["PlannedWork"] = relationship(foreign_keys=[work_a_id])
    work_b: Mapped["PlannedWork"] = relationship(foreign_keys=[work_b_id])
    changer: Mapped["User | None"] = relationship()
    events: Mapped[list["WorkConflictEvent"]] = relationship(
        back_populates="conflict", order_by="WorkConflictEvent.created_at"
    )

    def __repr__(self) -> str:
        return f"PlannedWorkConflict(id={self.id!s}, status={self.status!s})"


class WorkConflictEvent(Base):
    """One change of a conflict: detected, updated, acknowledged, resolved, dismissed,
    reopened or cleared. Never updated or deleted."""

    __tablename__ = "work_conflict_events"
    __table_args__ = (
        Index("ix_work_conflict_events_conflict_id_created_at", "conflict_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    conflict_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("planned_work_conflicts.id", ondelete="RESTRICT")
    )
    event_type: Mapped[ConflictEventType] = mapped_column(
        enum_column(ConflictEventType, "event_type")
    )
    from_status: Mapped[ConflictStatus | None] = mapped_column(
        enum_column(ConflictStatus, "from_status")
    )
    to_status: Mapped[ConflictStatus] = mapped_column(enum_column(ConflictStatus, "to_status"))
    # The administrator, or whoever ran the detection; null for automatic changes.
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    note: Mapped[str | None] = mapped_column(Text)
    # certainty, types, resolution, chosen alternative, why it changed.
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # clock_timestamp(), not now(): events written in one transaction (a detection run) keep
    # their order.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("clock_timestamp()")
    )

    conflict: Mapped[PlannedWorkConflict] = relationship(back_populates="events")

    def __repr__(self) -> str:
        return f"WorkConflictEvent(type={self.event_type!s}, to={self.to_status!s})"
