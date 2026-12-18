import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from geoalchemy2 import WKBElement
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import Priority, TaskStatus, TaskUpdateType
from app.models.types import TimestampMixin, enum_column, point_type, utc_now_column, uuid_pk

if TYPE_CHECKING:
    from app.models.action_plan import ActionPlan
    from app.models.department import Department
    from app.models.evidence import Evidence
    from app.models.user import User


class Task(TimestampMixin, Base):
    """Work assigned to one field worker, usually as one department's part of an approved
    action plan."""

    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint("progress BETWEEN 0 AND 100", name="progress_range"),
        CheckConstraint(
            "started_at IS NULL OR started_at >= assigned_at", name="started_after_assigned"
        ),
        CheckConstraint(
            "completed_at IS NULL OR completed_at >= assigned_at", name="completed_after_assigned"
        ),
        CheckConstraint(
            "status NOT IN ('IN_PROGRESS', 'BLOCKED') OR started_at IS NOT NULL",
            name="started_has_timestamp",
        ),
        CheckConstraint(
            "(status = 'COMPLETED') = (completed_at IS NOT NULL)", name="completed_has_timestamp"
        ),
        # "My Tasks": a worker's tasks, filtered by status.
        Index("ix_tasks_assigned_to_status", "assigned_to", "status"),
        # Control room views across workers, e.g. every BLOCKED task.
        Index("ix_tasks_status", "status"),
        Index("ix_tasks_location", "location", postgresql_using="gist"),
        # One live task per approved plan action.
        Index(
            "uq_tasks_live_plan_action",
            "action_plan_id",
            "plan_action_id",
            unique=True,
            postgresql_where=text("plan_action_id IS NOT NULL AND status <> 'CANCELLED'"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    # Null for tasks created directly from approved planned work rather than a plan.
    action_plan_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("action_plans.id", ondelete="RESTRICT"), index=True
    )
    # The plan action (e.g. "A01") this task carries out.
    plan_action_id: Mapped[str | None] = mapped_column(String(20))
    assigned_to: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    department_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"), index=True
    )
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    location: Mapped[WKBElement | None] = mapped_column(point_type())
    location_description: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[TaskStatus] = mapped_column(
        enum_column(TaskStatus, "task_status"),
        server_default=TaskStatus.ASSIGNED.value,
        default=TaskStatus.ASSIGNED,
    )
    priority: Mapped[Priority] = mapped_column(
        enum_column(Priority, "priority"),
        server_default=Priority.MEDIUM.value,
        default=Priority.MEDIUM,
    )
    progress: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"), default=0)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assigned_at: Mapped[datetime] = utc_now_column()
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    action_plan: Mapped["ActionPlan | None"] = relationship(back_populates="tasks")
    assignee: Mapped["User"] = relationship(back_populates="assigned_tasks")
    department: Mapped["Department"] = relationship()
    progress_updates: Mapped[list["TaskProgressUpdate"]] = relationship(
        back_populates="task", passive_deletes="all", order_by="TaskProgressUpdate.created_at"
    )
    evidence: Mapped[list["Evidence"]] = relationship(back_populates="task", passive_deletes="all")

    def __repr__(self) -> str:
        return f"Task(id={self.id!s}, status={self.status!s})"


class TaskProgressUpdate(Base):
    """An entry in a task's timeline: progress, an obstacle, a request for help. Entries are
    added, not edited, so the timeline shows what was reported and when."""

    __tablename__ = "task_progress_updates"
    __table_args__ = (
        CheckConstraint("progress IS NULL OR progress BETWEEN 0 AND 100", name="progress_range"),
        CheckConstraint("update_type <> 'PROGRESS' OR progress IS NOT NULL", name="progress_given"),
        # A task's timeline in order.
        Index("ix_task_progress_updates_task_id_created_at", "task_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tasks.id", ondelete="RESTRICT"))
    author_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    update_type: Mapped[TaskUpdateType] = mapped_column(
        enum_column(TaskUpdateType, "task_update_type")
    )
    note: Mapped[str] = mapped_column(Text)
    progress: Mapped[int | None] = mapped_column(SmallInteger)
    # Obstacle or assistance category chosen in the app, e.g. ACCESS_BLOCKED or EXTRA_CREW.
    detail: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = utc_now_column()

    task: Mapped["Task"] = relationship(back_populates="progress_updates")
    author: Mapped["User"] = relationship()

    def __repr__(self) -> str:
        return f"TaskProgressUpdate(task_id={self.task_id!s}, type={self.update_type!s})"
