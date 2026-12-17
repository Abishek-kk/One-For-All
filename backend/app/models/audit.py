import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Identity, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import EntityType
from app.models.types import enum_column, utc_now_column

if TYPE_CHECKING:
    from app.models.user import User


class AuditLog(Base):
    """Append-only record of operational changes: submissions, verification decisions,
    approvals, rejections, task status changes.

    A database trigger (see the schema migration) rejects UPDATE, DELETE and TRUNCATE on this
    table, so history cannot be rewritten through the application. The key is a sequential
    BIGINT rather than a UUID, so rows also sort in the order they were written."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        CheckConstraint("action ~ '^[A-Z][A-Z0-9_]*$'", name="action_format"),
        # The history of one record.
        Index("ix_audit_logs_entity", "entity_type", "entity_id", "created_at"),
        # Everything in a time window.
        Index("ix_audit_logs_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    # Null for changes made by Urban ATC itself (scheduled jobs, automated analysis).
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    # What happened, e.g. INCIDENT_SUBMITTED, PLAN_APPROVED, TASK_STATUS_CHANGED.
    action: Mapped[str] = mapped_column(String(64))
    entity_type: Mapped[EntityType] = mapped_column(enum_column(EntityType, "entity_type"))
    entity_id: Mapped[uuid.UUID | None]
    old_values: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    new_values: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = utc_now_column()

    actor: Mapped["User | None"] = relationship()

    def __repr__(self) -> str:
        return f"AuditLog(id={self.id}, action={self.action!r})"
