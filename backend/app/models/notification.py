import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import EntityType, NotificationType
from app.models.types import enum_column, utc_now_column, uuid_pk

if TYPE_CHECKING:
    from app.models.user import User


class Notification(Base):
    """A message to one user, optionally linking to the record it is about."""

    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint("is_read = (read_at IS NOT NULL)", name="read_has_timestamp"),
        CheckConstraint(
            "(related_entity_type IS NULL) = (related_entity_id IS NULL)",
            name="related_entity_complete",
        ),
        CheckConstraint("read_at IS NULL OR read_at >= created_at", name="read_after_created"),
        # A user's notifications, newest first.
        Index("ix_notifications_recipient_id_created_at", "recipient_id", "created_at"),
        # Unread counts for the app's badge; small because most notifications get read.
        Index(
            "ix_notifications_recipient_id_unread",
            "recipient_id",
            postgresql_where="NOT is_read",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    recipient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    title: Mapped[str] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(Text)
    notification_type: Mapped[NotificationType] = mapped_column(
        enum_column(NotificationType, "notification_type")
    )
    related_entity_type: Mapped[EntityType | None] = mapped_column(
        enum_column(EntityType, "related_entity_type")
    )
    related_entity_id: Mapped[uuid.UUID | None]
    is_read: Mapped[bool] = mapped_column(Boolean, server_default=text("false"), default=False)
    created_at: Mapped[datetime] = utc_now_column()
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    recipient: Mapped["User"] = relationship(back_populates="notifications")

    def __repr__(self) -> str:
        return f"Notification(id={self.id!s}, type={self.notification_type!s})"
