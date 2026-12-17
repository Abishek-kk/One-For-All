"""Action-plan generation: plan content, source decision, priority and visibility on
action_plans; append-only action_plan_versions; PLAN_APPROVAL_REQUIRED notification type.

Revision ID: 20261218_0013
Revises: 20261218_0012
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261218_0013"
down_revision: str | Sequence[str] | None = "20261218_0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PLANS = "action_plans"
VERSIONS = "action_plan_versions"
LEVELS = ("CRITICAL", "HIGH", "MEDIUM", "LOW")
CHANGE_TYPES = ("GENERATED", "REGENERATED", "MODIFIED", "REVISED")

NOTIFICATION_CHECK = "ck_notifications_notification_type"
NOTIFICATION_TYPES = (
    "TASK_ASSIGNED",
    "TASK_UPDATED",
    "PLAN_APPROVED",
    "PLAN_REJECTED",
    "INSTRUCTIONS_MODIFIED",
    "REPORT_REJECTED",
    "VERIFICATION_REQUEST",
    "SCHEDULE_CHANGED",
    "REPLANNING_ALERT",
    "GENERAL",
    "EMERGENCY_ESCALATION",
)


def _in(column: str, values: Sequence[str]) -> str:
    quoted = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({quoted})"


def _enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=40)


def _fk(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column],
        [f"{target}.id"],
        name=op.f(f"fk_{table}_{column}_{target}"),
        ondelete="RESTRICT",
    )


def _set_notification_types(values: Sequence[str]) -> None:
    op.drop_constraint(op.f(NOTIFICATION_CHECK), "notifications", type_="check")
    op.create_check_constraint(
        op.f(NOTIFICATION_CHECK), "notifications", _in("notification_type", values)
    )


def upgrade() -> None:
    _set_notification_types((*NOTIFICATION_TYPES, "PLAN_APPROVAL_REQUIRED"))

    # Columns are added nullable or with defaults: existing rows (if any) stay valid.
    op.add_column(PLANS, sa.Column("source_decision_id", sa.Uuid(), nullable=True))
    op.add_column(PLANS, sa.Column("created_by", sa.Uuid(), nullable=True))
    op.add_column(PLANS, sa.Column("priority_level", sa.String(length=40), nullable=True))
    op.add_column(
        PLANS,
        sa.Column(
            "participating_departments",
            postgresql.ARRAY(sa.String(length=40)),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
    )
    op.add_column(
        PLANS,
        sa.Column(
            "plan_content",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )
    op.add_column(
        PLANS,
        sa.Column(
            "visibility", sa.String(length=60), server_default=sa.text("'CITY'"), nullable=False
        ),
    )
    op.create_check_constraint(
        op.f("ck_action_plans_plan_priority_level"),
        PLANS,
        "priority_level IS NULL OR " + _in("priority_level", LEVELS),
    )
    op.create_foreign_key(
        op.f("fk_action_plans_source_decision_id_agent_decisions"),
        PLANS,
        "agent_decisions",
        ["source_decision_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        op.f("fk_action_plans_created_by_users"),
        PLANS,
        "users",
        ["created_by"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        op.f("ix_action_plans_source_decision_id"), PLANS, ["source_decision_id"], unique=False
    )
    op.create_index(op.f("ix_action_plans_created_by"), PLANS, ["created_by"], unique=False)
    op.create_index(
        "ix_action_plans_participating_departments",
        PLANS,
        ["participating_departments"],
        unique=False,
        postgresql_using="gin",
    )

    op.create_table(
        VERSIONS,
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("action_plan_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("change_type", _enum("plan_change_type", *CHANGE_TYPES), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("source_decision_id", sa.Uuid(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_action_plan_versions_version_positive")),
        sa.CheckConstraint(
            "change_type IN ('GENERATED', 'REGENERATED') OR length(trim(coalesce(reason, ''))) > 0",
            name=op.f("ck_action_plan_versions_human_change_has_reason"),
        ),
        _fk(VERSIONS, "action_plan_id", PLANS),
        _fk(VERSIONS, "source_decision_id", "agent_decisions"),
        _fk(VERSIONS, "created_by", "users"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_action_plan_versions")),
        sa.UniqueConstraint(
            "action_plan_id",
            "version",
            name=op.f("uq_action_plan_versions_action_plan_id_version"),
        ),
    )
    op.create_index(
        op.f("ix_action_plan_versions_source_decision_id"),
        VERSIONS,
        ["source_decision_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_action_plan_versions_created_by"), VERSIONS, ["created_by"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_action_plan_versions_created_by"), table_name=VERSIONS)
    op.drop_index(op.f("ix_action_plan_versions_source_decision_id"), table_name=VERSIONS)
    op.drop_table(VERSIONS)

    op.drop_index("ix_action_plans_participating_departments", table_name=PLANS)
    op.drop_index(op.f("ix_action_plans_created_by"), table_name=PLANS)
    op.drop_index(op.f("ix_action_plans_source_decision_id"), table_name=PLANS)
    op.drop_constraint(op.f("fk_action_plans_created_by_users"), PLANS, type_="foreignkey")
    op.drop_constraint(
        op.f("fk_action_plans_source_decision_id_agent_decisions"), PLANS, type_="foreignkey"
    )
    op.drop_constraint(op.f("ck_action_plans_plan_priority_level"), PLANS, type_="check")
    for column in (
        "visibility",
        "plan_content",
        "participating_departments",
        "priority_level",
        "created_by",
        "source_decision_id",
    ):
        op.drop_column(PLANS, column)

    # Notifications of the removed type become GENERAL, so the narrower constraint holds.
    op.execute(
        sa.text(
            "UPDATE notifications SET notification_type = 'GENERAL' "
            "WHERE notification_type = 'PLAN_APPROVAL_REQUIRED'"
        )
    )
    _set_notification_types(NOTIFICATION_TYPES)
