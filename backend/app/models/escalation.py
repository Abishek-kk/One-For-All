"""Emergency escalations, administrator priority overrides and the history of priority changes.

Escalations come from deterministic rules (app.intelligence.escalation_rules), never from AI.
Overrides are human decisions with a mandatory reason. Both are kept for audit: rows are
superseded, acknowledged or cleared, never deleted.
"""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import (
    EscalationLevel,
    EscalationStatus,
    EscalationTrigger,
    PriorityChangeType,
    PriorityLevel,
    RoleCode,
)
from app.models.types import enum_column, utc_now_column, uuid_pk

if TYPE_CHECKING:
    from app.models.incident import Incident
    from app.models.prioritisation import IncidentPriority
    from app.models.user import User

MIN_REASON = 10


class EscalationEvent(Base):
    """An incident that met an escalation rule and needs immediate administrator attention.

    At most one OPEN escalation per incident. A later check that finds a higher level or a rule
    not already escalated creates a new row and marks the open one SUPERSEDED; the same
    findings again create nothing. It stays OPEN until an administrator acknowledges it, even
    if later evidence lowers the priority: acknowledging is the record that a person looked.
    """

    __tablename__ = "escalation_events"
    __table_args__ = (
        CheckConstraint(
            "(status = 'ACKNOWLEDGED') = (acknowledged_at IS NOT NULL)",
            name="acknowledged_has_timestamp",
        ),
        CheckConstraint(
            "(acknowledged_at IS NULL) = (acknowledged_by IS NULL)",
            name="acknowledged_by_a_person",
        ),
        CheckConstraint(
            "acknowledged_at IS NULL OR acknowledged_at >= created_at",
            name="acknowledged_after_created",
        ),
        # An incident's escalations, newest first.
        Index("ix_escalation_events_incident_id_created_at", "incident_id", "created_at"),
        Index(
            "uq_escalation_events_incident_id_open",
            "incident_id",
            unique=True,
            postgresql_where=text("status = 'OPEN'"),
        ),
        # The open escalations, for the emergency list.
        Index("ix_escalation_events_status_level", "status", "level"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    incident_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("incidents.id", ondelete="RESTRICT"))
    level: Mapped[EscalationLevel] = mapped_column(enum_column(EscalationLevel, "escalation_level"))
    status: Mapped[EscalationStatus] = mapped_column(
        enum_column(EscalationStatus, "escalation_status"),
        server_default=EscalationStatus.OPEN.value,
        default=EscalationStatus.OPEN,
    )
    trigger: Mapped[EscalationTrigger] = mapped_column(
        enum_column(EscalationTrigger, "escalation_trigger")
    )
    # The rules met: rule_id, level, reason, basis and evidence (see escalation_rules).
    rules: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    # The computed priority when escalated (not the incident's coordinator-set priority).
    priority_level: Mapped[PriorityLevel] = mapped_column(
        enum_column(PriorityLevel, "priority_level")
    )
    score: Mapped[float] = mapped_column(Float)
    # The prioritisation entry it came from (null when checked after analysis or submission).
    incident_priority_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("incident_priorities.id", ondelete="RESTRICT"), index=True
    )
    # Whose data the rules were evaluated on: CITY or DEPARTMENT:<uuid>.
    visibility: Mapped[str] = mapped_column(String(60))
    # Caveats, data issues, source analysis and decision, notified recipients.
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB)
    previous_escalation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("escalation_events.id", ondelete="RESTRICT"), index=True
    )
    created_at: Mapped[datetime] = utc_now_column()
    acknowledged_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    acknowledgement_note: Mapped[str | None] = mapped_column(Text)

    incident: Mapped["Incident"] = relationship()
    incident_priority: Mapped["IncidentPriority | None"] = relationship()
    acknowledger: Mapped["User | None"] = relationship()

    def __repr__(self) -> str:
        return f"EscalationEvent(id={self.id!s}, level={self.level!s}, status={self.status!s})"


class PriorityOverride(Base):
    """An administrator's override of an incident's computed priority level, with the
    mandatory reason. At most one active (not cleared) override per incident; replacing one
    clears it. It changes the ranking of later prioritisations, never the engine's computed
    level, the incident itself or any escalation."""

    __tablename__ = "priority_overrides"
    __table_args__ = (
        CheckConstraint(f"char_length(btrim(reason)) >= {MIN_REASON}", name="reason_given"),
        CheckConstraint(
            "(cleared_at IS NULL) = (cleared_by IS NULL) "
            "AND (cleared_at IS NULL) = (clear_reason IS NULL)",
            name="cleared_complete",
        ),
        CheckConstraint(
            f"clear_reason IS NULL OR char_length(btrim(clear_reason)) >= {MIN_REASON}",
            name="clear_reason_given",
        ),
        CheckConstraint("cleared_at IS NULL OR cleared_at >= created_at", name="cleared_after"),
        Index("ix_priority_overrides_incident_id_created_at", "incident_id", "created_at"),
        Index(
            "uq_priority_overrides_incident_id_active",
            "incident_id",
            unique=True,
            postgresql_where=text("cleared_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    incident_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("incidents.id", ondelete="RESTRICT"))
    priority_level: Mapped[PriorityLevel] = mapped_column(
        enum_column(PriorityLevel, "priority_level")
    )
    reason: Mapped[str] = mapped_column(Text)
    overridden_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    # A department administrator cannot replace or clear a central administrator's override.
    overridden_by_role: Mapped[RoleCode] = mapped_column(enum_column(RoleCode, "role_code"))
    # The engine's level the administrator saw (their latest prioritisation), if any.
    computed_level: Mapped[PriorityLevel | None] = mapped_column(
        enum_column(PriorityLevel, "computed_level")
    )
    incident_priority_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("incident_priorities.id", ondelete="RESTRICT"), index=True
    )
    created_at: Mapped[datetime] = utc_now_column()
    cleared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cleared_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    clear_reason: Mapped[str | None] = mapped_column(Text)

    incident: Mapped["Incident"] = relationship()
    overrider: Mapped["User"] = relationship(foreign_keys=[overridden_by])
    clearer: Mapped["User | None"] = relationship(foreign_keys=[cleared_by])
    incident_priority: Mapped["IncidentPriority | None"] = relationship()

    def __repr__(self) -> str:
        return f"PriorityOverride(id={self.id!s}, level={self.priority_level!s})"


class PriorityChange(Base):
    """One change of an incident's priority: a prioritisation computing a new level (per
    visibility, since what is visible can differ), or an override set or cleared."""

    __tablename__ = "priority_changes"
    __table_args__ = (
        CheckConstraint(
            "change_type <> 'COMPUTED' "
            "OR (incident_priority_id IS NOT NULL AND override_id IS NULL "
            "AND visibility IS NOT NULL AND to_level IS NOT NULL)",
            name="computed_has_entry",
        ),
        CheckConstraint(
            "change_type = 'COMPUTED' OR (override_id IS NOT NULL AND changed_by IS NOT NULL)",
            name="override_has_record",
        ),
        Index("ix_priority_changes_incident_id_created_at", "incident_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    incident_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("incidents.id", ondelete="RESTRICT"))
    change_type: Mapped[PriorityChangeType] = mapped_column(
        enum_column(PriorityChangeType, "priority_change_type")
    )
    # Null from_level: the first prioritisation. Null to_level: an override cleared before any
    # prioritisation in the administrator's view.
    from_level: Mapped[PriorityLevel | None] = mapped_column(
        enum_column(PriorityLevel, "from_level")
    )
    to_level: Mapped[PriorityLevel | None] = mapped_column(enum_column(PriorityLevel, "to_level"))
    previous_score: Mapped[float | None] = mapped_column(Float)
    score: Mapped[float | None] = mapped_column(Float)
    incident_priority_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("incident_priorities.id", ondelete="RESTRICT"), index=True
    )
    override_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("priority_overrides.id", ondelete="RESTRICT"), index=True
    )
    changed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    reason: Mapped[str] = mapped_column(Text)
    # Computed: the run, factor point changes, rules added or removed.
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # Computed changes: the visibility of the run. Overrides apply everywhere: null.
    visibility: Mapped[str | None] = mapped_column(String(60))
    created_at: Mapped[datetime] = utc_now_column()

    incident_priority: Mapped["IncidentPriority | None"] = relationship()
    override: Mapped["PriorityOverride | None"] = relationship()

    def __repr__(self) -> str:
        return f"PriorityChange(type={self.change_type!s}, {self.from_level}->{self.to_level})"
