import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import AnalysisReviewStatus, AnalysisStatus, IncidentCategory
from app.models.types import enum_column, utc_now_column, uuid_pk

if TYPE_CHECKING:
    from app.models.incident import Incident
    from app.models.user import User


class IncidentAnalysis(Base):
    """One run of the incident intelligence analysis (Phase 09-10). Every run is a new row:
    history is kept, never overwritten. The result is advisory and starts PENDING_REVIEW;
    only an administrator's review accepts, corrects or rejects its classification."""

    __tablename__ = "incident_analyses"
    __table_args__ = (
        CheckConstraint(
            "(review_status = 'PENDING_REVIEW') = (reviewed_at IS NULL)",
            name="review_has_timestamp",
        ),
        CheckConstraint(
            "review_status = 'PENDING_REVIEW' OR reviewed_by IS NOT NULL",
            name="review_has_reviewer",
        ),
        CheckConstraint(
            "review_status <> 'CORRECTED' OR reviewed_category IS NOT NULL",
            name="correction_has_category",
        ),
        # An incident's analyses, newest first.
        Index("ix_incident_analyses_incident_id_created_at", "incident_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    incident_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("incidents.id", ondelete="RESTRICT"))
    requested_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    # The full structured result returned by the API.
    analysis_result: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # Gemini model used, or RULE_BASED_ONLY when no AI interpretation is included.
    model_name: Mapped[str] = mapped_column(String(64))
    analysis_status: Mapped[AnalysisStatus] = mapped_column(
        enum_column(AnalysisStatus, "analysis_status")
    )
    # Hash of the report fields sent to Gemini: a later run with the same report and model
    # reuses the stored interpretation instead of calling Gemini again.
    input_fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    # Whose data the result was built from: CITY or DEPARTMENT:<uuid>. Readers only see
    # analyses built within their own visibility (results list infrastructure).
    visibility: Mapped[str] = mapped_column(String(60))
    review_status: Mapped[AnalysisReviewStatus] = mapped_column(
        enum_column(AnalysisReviewStatus, "analysis_review_status"),
        server_default=AnalysisReviewStatus.PENDING_REVIEW.value,
        default=AnalysisReviewStatus.PENDING_REVIEW,
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_category: Mapped[IncidentCategory | None] = mapped_column(
        enum_column(IncidentCategory, "incident_category")
    )
    review_notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = utc_now_column()

    incident: Mapped["Incident"] = relationship()
    requester: Mapped["User | None"] = relationship(foreign_keys=[requested_by])
    reviewer: Mapped["User | None"] = relationship(foreign_keys=[reviewed_by])

    def __repr__(self) -> str:
        return f"IncidentAnalysis(id={self.id!s}, status={self.analysis_status!s})"
