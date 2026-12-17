import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from geoalchemy2 import WKBElement
from sqlalchemy import BigInteger, CheckConstraint, DateTime, Float, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.types import point_type, utc_now_column, uuid_pk

if TYPE_CHECKING:
    from app.models.incident import Incident
    from app.models.planned_work import PlannedWork
    from app.models.task import Task
    from app.models.user import User
    from app.models.verification import Verification


class Evidence(Base):
    """A photo or document supporting exactly one incident, planned work, task or
    verification. Only the file reference and metadata are stored here; the file lives in
    object storage (a later phase)."""

    __tablename__ = "evidence"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(incident_id, planned_work_id, task_id, verification_id) = 1",
            name="exactly_one_subject",
        ),
        CheckConstraint("file_size > 0", name="file_size_positive"),
        CheckConstraint("file_type ~ '^[a-z]+/[a-z0-9.+-]+$'", name="file_type_mime"),
        CheckConstraint(
            "location_accuracy_m IS NULL OR location_accuracy_m >= 0",
            name="location_accuracy_non_negative",
        ),
        # Evidence for one record. Partial: each row fills only one of these columns.
        Index(
            "ix_evidence_incident_id",
            "incident_id",
            postgresql_where="incident_id IS NOT NULL",
        ),
        Index(
            "ix_evidence_planned_work_id",
            "planned_work_id",
            postgresql_where="planned_work_id IS NOT NULL",
        ),
        Index("ix_evidence_task_id", "task_id", postgresql_where="task_id IS NOT NULL"),
        Index(
            "ix_evidence_verification_id",
            "verification_id",
            postgresql_where="verification_id IS NOT NULL",
        ),
        Index("ix_evidence_location", "location", postgresql_using="gist"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    uploaded_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    incident_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("incidents.id", ondelete="RESTRICT")
    )
    planned_work_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("planned_works.id", ondelete="RESTRICT")
    )
    task_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tasks.id", ondelete="RESTRICT"))
    verification_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("verifications.id", ondelete="RESTRICT")
    )
    file_url: Mapped[str] = mapped_column(String(2048))
    # MIME type, e.g. image/jpeg.
    file_type: Mapped[str] = mapped_column(String(100))
    file_size: Mapped[int] = mapped_column(BigInteger)
    description: Mapped[str | None] = mapped_column(Text)
    # When the photo was taken (from the device), as opposed to uploaded.
    captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    uploaded_at: Mapped[datetime] = utc_now_column()
    location: Mapped[WKBElement | None] = mapped_column(point_type())
    # GPS accuracy radius in metres, as reported by the device.
    location_accuracy_m: Mapped[float | None] = mapped_column(Float)

    uploader: Mapped["User"] = relationship()
    incident: Mapped["Incident | None"] = relationship(back_populates="evidence")
    planned_work: Mapped["PlannedWork | None"] = relationship(back_populates="evidence")
    task: Mapped["Task | None"] = relationship(back_populates="evidence")
    verification: Mapped["Verification | None"] = relationship(back_populates="evidence")

    def __repr__(self) -> str:
        return f"Evidence(id={self.id!s}, file_type={self.file_type!r})"
