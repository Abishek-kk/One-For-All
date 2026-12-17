import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import ApprovalDecision, DecisionType, RiskLevel
from app.models.types import enum_column, utc_now_column, uuid_pk

if TYPE_CHECKING:
    from app.models.incident import Incident
    from app.models.incident_analysis import IncidentAnalysis
    from app.models.planned_work import PlannedWork
    from app.models.user import User


class AgentDecision(Base):
    """One run of the central decision agent (UrbanATCDecisionAgent, Phase 11): a coordinated,
    cross-department recommendation for an incident, or a preflight coordination check of
    planned work. Every run is a new row (history). Nothing in it is executed: it waits for an
    administrator's review, which the approval workflow (next phase) records in
    review_status."""

    __tablename__ = "agent_decisions"
    __table_args__ = (
        CheckConstraint(
            "(decision_type = 'INCIDENT_RESPONSE' AND incident_id IS NOT NULL "
            "AND planned_work_id IS NULL) OR (decision_type = 'PLANNED_WORK_PREFLIGHT' "
            "AND planned_work_id IS NOT NULL AND incident_id IS NULL)",
            name="subject_matches_type",
        ),
        # A subject's decisions, newest first.
        Index("ix_agent_decisions_incident_id_created_at", "incident_id", "created_at"),
        Index("ix_agent_decisions_planned_work_id_created_at", "planned_work_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    decision_type: Mapped[DecisionType] = mapped_column(enum_column(DecisionType, "decision_type"))
    incident_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("incidents.id", ondelete="RESTRICT")
    )
    planned_work_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("planned_works.id", ondelete="RESTRICT")
    )
    # The incident analysis the decision was built on (incident decisions only).
    source_analysis_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("incident_analyses.id", ondelete="RESTRICT"), index=True
    )
    # Null when Urban ATC ran it without a request.
    requested_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    # The full structured decision returned by the API (schemas.decision_agent.DecisionResult).
    decision_result: Mapped[dict[str, Any]] = mapped_column(JSONB)
    risk_level: Mapped[RiskLevel] = mapped_column(enum_column(RiskLevel, "risk_level"))
    immediate_review_required: Mapped[bool] = mapped_column(Boolean)
    # Gemini model that wrote the explanation, or RULE_BASED_ONLY.
    model_name: Mapped[str] = mapped_column(String(64))
    ai_status: Mapped[str] = mapped_column(String(40))
    # Whose data the decision was built from: CITY or DEPARTMENT:<uuid> (as incident analyses).
    visibility: Mapped[str] = mapped_column(String(60))
    review_status: Mapped[ApprovalDecision] = mapped_column(
        enum_column(ApprovalDecision, "review_status"),
        server_default=ApprovalDecision.PENDING.value,
        default=ApprovalDecision.PENDING,
    )
    created_at: Mapped[datetime] = utc_now_column()

    incident: Mapped["Incident | None"] = relationship()
    planned_work: Mapped["PlannedWork | None"] = relationship()
    source_analysis: Mapped["IncidentAnalysis | None"] = relationship()
    requester: Mapped["User | None"] = relationship()

    def __repr__(self) -> str:
        return f"AgentDecision(id={self.id!s}, type={self.decision_type!s})"
