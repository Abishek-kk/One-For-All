import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import ConfidenceLevel, PriorityLevel
from app.models.types import enum_column, utc_now_column, uuid_pk

if TYPE_CHECKING:
    from app.models.agent_decision import AgentDecision
    from app.models.incident import Incident
    from app.models.incident_analysis import IncidentAnalysis
    from app.models.user import User


class PriorityRun(Base):
    """One prioritisation by the central decision agent: every open incident in the caller's
    scope (optionally filtered) evaluated together and ranked. A snapshot: incidents changing
    later do not change it; a new run is a new row (history). Advisory only: the incidents'
    own `priority` (set by coordinators) is never changed."""

    __tablename__ = "priority_runs"
    __table_args__ = (
        CheckConstraint("incident_count >= 0", name="incident_count_not_negative"),
        # The latest run within a visibility.
        Index("ix_priority_runs_visibility_created_at", "visibility", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    requested_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    # Whose data the ranking was built from: CITY or DEPARTMENT:<uuid> (as for analyses).
    visibility: Mapped[str] = mapped_column(String(60))
    # The incident filters applied, and whether they narrowed the default (all unresolved).
    filters: Mapped[dict[str, Any]] = mapped_column(JSONB)
    filtered: Mapped[bool] = mapped_column(Boolean)
    # Weights, thresholds and confidence weights used, and their fingerprint.
    config: Mapped[dict[str, Any]] = mapped_column(JSONB)
    config_fingerprint: Mapped[str] = mapped_column(String(64))
    engine_version: Mapped[str] = mapped_column(String(20))
    incident_count: Mapped[int] = mapped_column(Integer)
    level_counts: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = utc_now_column()

    requester: Mapped["User | None"] = relationship()
    items: Mapped[list["IncidentPriority"]] = relationship(
        back_populates="run", order_by="IncidentPriority.rank", passive_deletes="all"
    )

    def __repr__(self) -> str:
        return f"PriorityRun(id={self.id!s}, incidents={self.incident_count})"


class IncidentPriority(Base):
    """One incident's place in a prioritisation run: level, score, every factor with its
    evidence or the reason it is unknown, the safety rules applied and the reasoning."""

    __tablename__ = "incident_priorities"
    __table_args__ = (
        UniqueConstraint("run_id", "incident_id", name="uq_incident_priorities_run_id_incident_id"),
        UniqueConstraint("run_id", "rank", name="uq_incident_priorities_run_id_rank"),
        CheckConstraint("rank >= 1", name="rank_positive"),
        CheckConstraint(
            "score >= 0 AND score <= score_upper AND score_upper <= 100", name="score_range"
        ),
        # An incident's priorities, newest first.
        Index("ix_incident_priorities_incident_id_created_at", "incident_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("priority_runs.id", ondelete="RESTRICT"))
    incident_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("incidents.id", ondelete="RESTRICT"))
    rank: Mapped[int] = mapped_column(Integer)
    # Computed by the engine (after its safety rules).
    priority_level: Mapped[PriorityLevel] = mapped_column(
        enum_column(PriorityLevel, "priority_level")
    )
    # What the ranking used: an administrator's active override, else priority_level.
    effective_level: Mapped[PriorityLevel] = mapped_column(
        enum_column(PriorityLevel, "effective_level")
    )
    # Relative score from 0 to 100 (not a probability), and its value if every unknown
    # factor were at its maximum.
    score: Mapped[float] = mapped_column(Float)
    score_upper: Mapped[float] = mapped_column(Float)
    confidence_level: Mapped[ConfidenceLevel] = mapped_column(
        enum_column(ConfidenceLevel, "confidence_level")
    )
    needs_assessment: Mapped[bool] = mapped_column(Boolean)
    source_analysis_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("incident_analyses.id", ondelete="RESTRICT"), index=True
    )
    source_decision_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("agent_decisions.id", ondelete="RESTRICT"), index=True
    )
    # The full validated entry (factors, rules, confidence, reasoning).
    result: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # The central agent's AI explanation of this entry, kept once it succeeded (the entry
    # never changes, so neither does what it explains). Null until first requested.
    ai_explanation: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = utc_now_column()

    run: Mapped[PriorityRun] = relationship(back_populates="items")
    incident: Mapped["Incident"] = relationship()
    source_analysis: Mapped["IncidentAnalysis | None"] = relationship()
    source_decision: Mapped["AgentDecision | None"] = relationship()

    def __repr__(self) -> str:
        return f"IncidentPriority(rank={self.rank}, level={self.priority_level!s})"
