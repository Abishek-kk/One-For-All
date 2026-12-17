import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Sequence,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import ActionPlanStatus, ApprovalDecision, PlanChangeType, PriorityLevel
from app.models.types import enum_column, utc_now_column, uuid_pk

if TYPE_CHECKING:
    from app.models.agent_decision import AgentDecision
    from app.models.incident import Incident
    from app.models.planned_work import PlannedWork
    from app.models.task import Task
    from app.models.user import User

plan_number_seq = Sequence("action_plan_number_seq", metadata=Base.metadata)

# Statuses that mean a human has approved the plan for execution.
_APPROVED_STATUSES = "('APPROVED', 'UNDER_EXECUTION', 'COMPLETED')"


class ActionPlan(Base):
    """A coordinated response to one incident or one piece of planned work.

    Generating a plan does not approve it: it starts PENDING_APPROVAL, and the database refuses
    any approved status unless approved_by and approved_at record who approved it and when."""

    __tablename__ = "action_plans"
    __table_args__ = (
        CheckConstraint("plan_number ~ '^AP-[0-9]{6,}$'", name="plan_number_format"),
        CheckConstraint(
            "num_nonnulls(incident_id, planned_work_id) = 1", name="exactly_one_subject"
        ),
        CheckConstraint(
            f"status NOT IN {_APPROVED_STATUSES} "
            "OR (approved_by IS NOT NULL AND approved_at IS NOT NULL)",
            name="approved_by_a_person",
        ),
        CheckConstraint("version >= 1", name="version_positive"),
        # Plans a department takes part in.
        Index(
            "ix_action_plans_participating_departments",
            "participating_departments",
            postgresql_using="gin",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    plan_number: Mapped[str] = mapped_column(
        String(20),
        unique=True,
        server_default=text("'AP-' || lpad(nextval('action_plan_number_seq')::text, 6, '0')"),
    )
    incident_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("incidents.id", ondelete="RESTRICT"), index=True
    )
    planned_work_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("planned_works.id", ondelete="RESTRICT"), index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[ActionPlanStatus] = mapped_column(
        enum_column(ActionPlanStatus, "action_plan_status"),
        server_default=ActionPlanStatus.PENDING_APPROVAL.value,
        default=ActionPlanStatus.PENDING_APPROVAL,
        index=True,
    )
    # Increases each time the plan is revised (adaptive replanning).
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"), default=1)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The central agent decision the plan was built from (latest version).
    source_decision_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("agent_decisions.id", ondelete="RESTRICT"), index=True
    )
    # Who asked the central agent for the plan; null when Urban ATC generated it itself.
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    # Recommended priority of the current version (see plan_content.recommended_priority).
    priority_level: Mapped[PriorityLevel | None] = mapped_column(
        enum_column(PriorityLevel, "plan_priority_level")
    )
    # Department codes with a part in the current version; drives department visibility.
    participating_departments: Mapped[list[str]] = mapped_column(
        ARRAY(String(40)), server_default=text("'{}'"), default=list
    )
    # The current validated plan (schemas.action_plan.PlanDocument). Every version, including
    # the original AI-generated one, is kept in action_plan_versions.
    plan_content: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb"), default=dict
    )
    # Whose data the plan was built from: CITY or DEPARTMENT:<uuid> (as agent decisions).
    visibility: Mapped[str] = mapped_column(String(60), server_default=text("'CITY'"))
    generated_at: Mapped[datetime] = utc_now_column()
    updated_at: Mapped[datetime] = utc_now_column(onupdate=True)

    incident: Mapped["Incident | None"] = relationship(back_populates="action_plans")
    planned_work: Mapped["PlannedWork | None"] = relationship(back_populates="action_plans")
    approver: Mapped["User | None"] = relationship(foreign_keys=[approved_by])
    creator: Mapped["User | None"] = relationship(foreign_keys=[created_by])
    source_decision: Mapped["AgentDecision | None"] = relationship()
    versions: Mapped[list["ActionPlanVersion"]] = relationship(
        back_populates="action_plan", passive_deletes="all", order_by="ActionPlanVersion.version"
    )
    approvals: Mapped[list["Approval"]] = relationship(
        back_populates="action_plan", passive_deletes="all", order_by="Approval.created_at"
    )
    tasks: Mapped[list["Task"]] = relationship(back_populates="action_plan", passive_deletes="all")

    def __repr__(self) -> str:
        return f"ActionPlan(plan_number={self.plan_number!r}, status={self.status!s})"


class Approval(Base):
    """One review of an action plan. Created PENDING when a review is requested; the decision,
    reviewer and time are filled in together. Rejections and change requests need comments."""

    __tablename__ = "approvals"
    __table_args__ = (
        CheckConstraint(
            "(decision = 'PENDING') = (reviewed_at IS NULL)", name="decision_has_timestamp"
        ),
        CheckConstraint(
            "decision = 'PENDING' OR reviewed_by IS NOT NULL", name="decision_has_reviewer"
        ),
        CheckConstraint(
            "decision NOT IN ('REJECTED', 'MODIFICATION_REQUESTED') "
            "OR length(trim(coalesce(comments, ''))) > 0",
            name="negative_decision_has_comments",
        ),
        CheckConstraint(
            "reviewed_at IS NULL OR reviewed_at >= created_at", name="reviewed_after_requested"
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    action_plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("action_plans.id", ondelete="RESTRICT"), index=True
    )
    # The assigned reviewer while PENDING (may be unassigned), the decision maker afterwards.
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    decision: Mapped[ApprovalDecision] = mapped_column(
        enum_column(ApprovalDecision, "approval_decision"),
        server_default=ApprovalDecision.PENDING.value,
        default=ApprovalDecision.PENDING,
    )
    comments: Mapped[str | None] = mapped_column(Text)
    # When the review was requested.
    created_at: Mapped[datetime] = utc_now_column()
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    action_plan: Mapped["ActionPlan"] = relationship(back_populates="approvals")
    reviewer: Mapped["User | None"] = relationship()

    def __repr__(self) -> str:
        return f"Approval(action_plan_id={self.action_plan_id!s}, decision={self.decision!s})"


class ActionPlanVersion(Base):
    """One version of an action plan, kept forever: the original AI-generated plan, every
    regeneration, every administrator modification and every adaptive revision. Rows are
    added, never edited."""

    __tablename__ = "action_plan_versions"
    __table_args__ = (
        UniqueConstraint(
            "action_plan_id", "version", name="uq_action_plan_versions_action_plan_id_version"
        ),
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint(
            "change_type IN ('GENERATED', 'REGENERATED') OR length(trim(coalesce(reason, ''))) > 0",
            name="human_change_has_reason",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    action_plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("action_plans.id", ondelete="RESTRICT")
    )
    version: Mapped[int] = mapped_column(Integer)
    change_type: Mapped[PlanChangeType] = mapped_column(
        enum_column(PlanChangeType, "plan_change_type")
    )
    # The full validated plan of this version.
    content: Mapped[dict[str, Any]] = mapped_column(JSONB)
    source_decision_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("agent_decisions.id", ondelete="RESTRICT"), index=True
    )
    # Null when Urban ATC made the version itself.
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = utc_now_column()

    action_plan: Mapped["ActionPlan"] = relationship(back_populates="versions")
    author: Mapped["User | None"] = relationship()

    def __repr__(self) -> str:
        return f"ActionPlanVersion(plan={self.action_plan_id!s}, version={self.version})"
