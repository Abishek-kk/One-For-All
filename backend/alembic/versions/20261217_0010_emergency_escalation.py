"""Emergency escalation and priority explanation: escalation_events, priority_overrides,
priority_changes; incident_priorities.effective_level and .ai_explanation; the
EMERGENCY_ESCALATION notification type.

Revision ID: 20261217_0010
Revises: 20261217_0009
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261217_0010"
down_revision: str | Sequence[str] | None = "20261217_0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ESCALATIONS = "escalation_events"
OVERRIDES = "priority_overrides"
CHANGES = "priority_changes"
ITEMS = "incident_priorities"
LEVELS = ("CRITICAL", "HIGH", "MEDIUM", "LOW")
MIN_REASON = 10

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
)
EFFECTIVE_CHECK = "ck_incident_priorities_effective_level"


def _enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=40)


def _in(column: str, values: Sequence[str]) -> str:
    quoted = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({quoted})"


def _created_at() -> sa.Column:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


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
    _set_notification_types((*NOTIFICATION_TYPES, "EMERGENCY_ESCALATION"))

    # Existing entries were ranked on their computed level: that is their effective level.
    op.add_column(ITEMS, sa.Column("effective_level", sa.String(length=40), nullable=True))
    op.execute(sa.text("UPDATE incident_priorities SET effective_level = priority_level"))
    op.alter_column(ITEMS, "effective_level", nullable=False)
    op.create_check_constraint(op.f(EFFECTIVE_CHECK), ITEMS, _in("effective_level", LEVELS))
    op.add_column(
        ITEMS,
        sa.Column("ai_explanation", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )

    op.create_table(
        ESCALATIONS,
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("incident_id", sa.Uuid(), nullable=False),
        sa.Column("level", _enum("escalation_level", "EMERGENCY", "URGENT"), nullable=False),
        sa.Column(
            "status",
            _enum("escalation_status", "OPEN", "ACKNOWLEDGED", "SUPERSEDED"),
            server_default="OPEN",
            nullable=False,
        ),
        sa.Column(
            "trigger",
            _enum("escalation_trigger", "PRIORITISATION", "ANALYSIS", "SUBMISSION"),
            nullable=False,
        ),
        sa.Column("rules", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("priority_level", _enum("priority_level", *LEVELS), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("incident_priority_id", sa.Uuid(), nullable=True),
        sa.Column("visibility", sa.String(length=60), nullable=False),
        sa.Column("detail", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("previous_escalation_id", sa.Uuid(), nullable=True),
        _created_at(),
        sa.Column("acknowledged_by", sa.Uuid(), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledgement_note", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "(status = 'ACKNOWLEDGED') = (acknowledged_at IS NOT NULL)",
            name=op.f("ck_escalation_events_acknowledged_has_timestamp"),
        ),
        sa.CheckConstraint(
            "(acknowledged_at IS NULL) = (acknowledged_by IS NULL)",
            name=op.f("ck_escalation_events_acknowledged_by_a_person"),
        ),
        sa.CheckConstraint(
            "acknowledged_at IS NULL OR acknowledged_at >= created_at",
            name=op.f("ck_escalation_events_acknowledged_after_created"),
        ),
        _fk(ESCALATIONS, "incident_id", "incidents"),
        _fk(ESCALATIONS, "incident_priority_id", "incident_priorities"),
        _fk(ESCALATIONS, "previous_escalation_id", "escalation_events"),
        _fk(ESCALATIONS, "acknowledged_by", "users"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_escalation_events")),
    )
    op.create_index(
        "ix_escalation_events_incident_id_created_at",
        ESCALATIONS,
        ["incident_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "uq_escalation_events_incident_id_open",
        ESCALATIONS,
        ["incident_id"],
        unique=True,
        postgresql_where=sa.text("status = 'OPEN'"),
    )
    op.create_index(
        "ix_escalation_events_status_level", ESCALATIONS, ["status", "level"], unique=False
    )
    for column in ("incident_priority_id", "previous_escalation_id", "acknowledged_by"):
        op.create_index(op.f(f"ix_{ESCALATIONS}_{column}"), ESCALATIONS, [column], unique=False)

    op.create_table(
        OVERRIDES,
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("incident_id", sa.Uuid(), nullable=False),
        sa.Column("priority_level", _enum("priority_level", *LEVELS), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("overridden_by", sa.Uuid(), nullable=False),
        sa.Column(
            "overridden_by_role",
            _enum("role_code", "FIELD_WORKER", "DEPARTMENT_ADMIN", "CENTRAL_ADMIN"),
            nullable=False,
        ),
        sa.Column("computed_level", _enum("computed_level", *LEVELS), nullable=True),
        sa.Column("incident_priority_id", sa.Uuid(), nullable=True),
        _created_at(),
        sa.Column("cleared_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cleared_by", sa.Uuid(), nullable=True),
        sa.Column("clear_reason", sa.Text(), nullable=True),
        sa.CheckConstraint(
            f"char_length(btrim(reason)) >= {MIN_REASON}",
            name=op.f("ck_priority_overrides_reason_given"),
        ),
        sa.CheckConstraint(
            "(cleared_at IS NULL) = (cleared_by IS NULL) "
            "AND (cleared_at IS NULL) = (clear_reason IS NULL)",
            name=op.f("ck_priority_overrides_cleared_complete"),
        ),
        sa.CheckConstraint(
            f"clear_reason IS NULL OR char_length(btrim(clear_reason)) >= {MIN_REASON}",
            name=op.f("ck_priority_overrides_clear_reason_given"),
        ),
        sa.CheckConstraint(
            "cleared_at IS NULL OR cleared_at >= created_at",
            name=op.f("ck_priority_overrides_cleared_after"),
        ),
        _fk(OVERRIDES, "incident_id", "incidents"),
        _fk(OVERRIDES, "overridden_by", "users"),
        _fk(OVERRIDES, "incident_priority_id", "incident_priorities"),
        _fk(OVERRIDES, "cleared_by", "users"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_priority_overrides")),
    )
    op.create_index(
        "ix_priority_overrides_incident_id_created_at",
        OVERRIDES,
        ["incident_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "uq_priority_overrides_incident_id_active",
        OVERRIDES,
        ["incident_id"],
        unique=True,
        postgresql_where=sa.text("cleared_at IS NULL"),
    )
    for column in ("overridden_by", "incident_priority_id", "cleared_by"):
        op.create_index(op.f(f"ix_{OVERRIDES}_{column}"), OVERRIDES, [column], unique=False)

    op.create_table(
        CHANGES,
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("incident_id", sa.Uuid(), nullable=False),
        sa.Column(
            "change_type",
            _enum("priority_change_type", "COMPUTED", "OVERRIDE_SET", "OVERRIDE_CLEARED"),
            nullable=False,
        ),
        sa.Column("from_level", _enum("from_level", *LEVELS), nullable=True),
        sa.Column("to_level", _enum("to_level", *LEVELS), nullable=True),
        sa.Column("previous_score", sa.Float(), nullable=True),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("incident_priority_id", sa.Uuid(), nullable=True),
        sa.Column("override_id", sa.Uuid(), nullable=True),
        sa.Column("changed_by", sa.Uuid(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("detail", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("visibility", sa.String(length=60), nullable=True),
        _created_at(),
        sa.CheckConstraint(
            "change_type <> 'COMPUTED' "
            "OR (incident_priority_id IS NOT NULL AND override_id IS NULL "
            "AND visibility IS NOT NULL AND to_level IS NOT NULL)",
            name=op.f("ck_priority_changes_computed_has_entry"),
        ),
        sa.CheckConstraint(
            "change_type = 'COMPUTED' OR (override_id IS NOT NULL AND changed_by IS NOT NULL)",
            name=op.f("ck_priority_changes_override_has_record"),
        ),
        _fk(CHANGES, "incident_id", "incidents"),
        _fk(CHANGES, "incident_priority_id", "incident_priorities"),
        _fk(CHANGES, "override_id", "priority_overrides"),
        _fk(CHANGES, "changed_by", "users"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_priority_changes")),
    )
    op.create_index(
        "ix_priority_changes_incident_id_created_at",
        CHANGES,
        ["incident_id", "created_at"],
        unique=False,
    )
    for column in ("incident_priority_id", "override_id", "changed_by"):
        op.create_index(op.f(f"ix_{CHANGES}_{column}"), CHANGES, [column], unique=False)


def downgrade() -> None:
    for column in ("changed_by", "override_id", "incident_priority_id"):
        op.drop_index(op.f(f"ix_{CHANGES}_{column}"), table_name=CHANGES)
    op.drop_index("ix_priority_changes_incident_id_created_at", table_name=CHANGES)
    op.drop_table(CHANGES)

    for column in ("cleared_by", "incident_priority_id", "overridden_by"):
        op.drop_index(op.f(f"ix_{OVERRIDES}_{column}"), table_name=OVERRIDES)
    op.drop_index("uq_priority_overrides_incident_id_active", table_name=OVERRIDES)
    op.drop_index("ix_priority_overrides_incident_id_created_at", table_name=OVERRIDES)
    op.drop_table(OVERRIDES)

    for column in ("acknowledged_by", "previous_escalation_id", "incident_priority_id"):
        op.drop_index(op.f(f"ix_{ESCALATIONS}_{column}"), table_name=ESCALATIONS)
    op.drop_index("ix_escalation_events_status_level", table_name=ESCALATIONS)
    op.drop_index("uq_escalation_events_incident_id_open", table_name=ESCALATIONS)
    op.drop_index("ix_escalation_events_incident_id_created_at", table_name=ESCALATIONS)
    op.drop_table(ESCALATIONS)

    op.drop_column(ITEMS, "ai_explanation")
    op.drop_constraint(op.f(EFFECTIVE_CHECK), ITEMS, type_="check")
    op.drop_column(ITEMS, "effective_level")

    # Notifications of the removed type become GENERAL, so the narrower constraint holds.
    op.execute(
        sa.text(
            "UPDATE notifications SET notification_type = 'GENERAL' "
            "WHERE notification_type = 'EMERGENCY_ESCALATION'"
        )
    )
    _set_notification_types(NOTIFICATION_TYPES)
