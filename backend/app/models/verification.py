import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import VerificationReferenceType, VerificationStatus
from app.models.types import enum_column, utc_now_column, uuid_pk

if TYPE_CHECKING:
    from app.models.department import Department
    from app.models.evidence import Evidence
    from app.models.user import User


class Verification(Base):
    """A request to confirm something on site (a field report, an incident, an asset record)
    and its outcome. Everything starts PENDING: nothing counts as verified until a named
    person records a decision.

    The checked record is identified by (reference_type, reference_id). PostgreSQL cannot
    enforce a foreign key on that pair, so services must check the record exists."""

    __tablename__ = "verifications"
    __table_args__ = (
        # PENDING exactly when no decision has been recorded.
        CheckConstraint(
            "(verification_status = 'PENDING') = (verified_at IS NULL)",
            name="decision_has_timestamp",
        ),
        CheckConstraint(
            "verification_status = 'PENDING' OR verified_by IS NOT NULL",
            name="decision_has_verifier",
        ),
        CheckConstraint(
            "verified_at IS NULL OR verified_at >= requested_at", name="verified_after_requested"
        ),
        # All verifications of one record, e.g. before trusting an asset's location.
        Index("ix_verifications_reference", "reference_type", "reference_id"),
        # A department's open requests (the mobile app's verification list).
        Index("ix_verifications_department_id_status", "department_id", "verification_status"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    reference_type: Mapped[VerificationReferenceType] = mapped_column(
        enum_column(VerificationReferenceType, "verification_reference_type")
    )
    reference_id: Mapped[uuid.UUID]
    # Department asked to check the site.
    department_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT")
    )
    # Null when Urban ATC itself raised the request.
    requested_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    verification_status: Mapped[VerificationStatus] = mapped_column(
        enum_column(VerificationStatus, "verification_status"),
        server_default=VerificationStatus.PENDING.value,
        default=VerificationStatus.PENDING,
    )
    # What to check and why (set with the request).
    request_notes: Mapped[str | None] = mapped_column(Text)
    # What the verifier found (set with the decision).
    verification_notes: Mapped[str | None] = mapped_column(Text)
    # Structured facts about the evidence: GPS accuracy, observed values, photo count...
    # The files themselves are Evidence rows linked to this verification.
    evidence_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb"), default=dict
    )
    requested_at: Mapped[datetime] = utc_now_column()
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    department: Mapped["Department"] = relationship()
    requester: Mapped["User | None"] = relationship(foreign_keys=[requested_by])
    verifier: Mapped["User | None"] = relationship(foreign_keys=[verified_by])
    evidence: Mapped[list["Evidence"]] = relationship(
        back_populates="verification", passive_deletes="all"
    )

    def __repr__(self) -> str:
        return f"Verification(id={self.id!s}, status={self.verification_status!s})"
