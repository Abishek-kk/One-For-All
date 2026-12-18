"""Tasks remember which plan action they carry out: tasks.plan_action_id.

Revision ID: 20261218_0016
Revises: 20261218_0015
Create Date: 2026-12-18

One live (not cancelled) task per plan action, so the same approved action is not assigned
twice by mistake. Reassigning changes the assignee of that task instead.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261218_0016"
down_revision: str | Sequence[str] | None = "20261218_0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("tasks", sa.Column("plan_action_id", sa.String(length=20), nullable=True))
    op.create_index(
        "uq_tasks_live_plan_action",
        "tasks",
        ["action_plan_id", "plan_action_id"],
        unique=True,
        postgresql_where=sa.text("plan_action_id IS NOT NULL AND status <> 'CANCELLED'"),
    )


def downgrade() -> None:
    op.drop_index("uq_tasks_live_plan_action", table_name="tasks")
    op.drop_column("tasks", "plan_action_id")
