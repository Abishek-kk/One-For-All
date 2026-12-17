"""Planned-work conflict detection: planned_work_conflicts and work_conflict_events.

Revision ID: 20261218_0012
Revises: 20261218_0011
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261218_0012"
down_revision: str | Sequence[str] | None = "20261218_0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CONFLICTS = "planned_work_conflicts"
EVENTS = "work_conflict_events"
CERTAINTIES = ("CONFIRMED", "POTENTIAL")
STATUSES = ("OPEN", "ACKNOWLEDGED", "RESOLVED", "DISMISSED", "CLEARED")
SEVERITIES = ("LOW", "MEDIUM", "HIGH", "CRITICAL")
RESOLUTIONS = ("RESCHEDULED", "COMBINED", "COORDINATED", "ACCEPTED")
EVENT_TYPES = (
    "DETECTED",
    "UPDATED",
    "ACKNOWLEDGED",
    "RESOLVED",
    "DISMISSED",
    "REOPENED",
    "CLEARED",
)
TYPES = ", ".join(
    f"'{value}'"
    for value in (
        "SCHEDULE_OVERLAP",
        "SCHEDULE_SEQUENCE",
        "LOCATION_OVERLAP",
        "SAME_ROAD",
        "SERVICE_AREA",
        "SHARED_INFRASTRUCTURE",
        "DEPENDENT_INFRASTRUCTURE",
    )
)


def _enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=40)


def _tz(name: str, *, nullable: bool) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _now(name: str) -> sa.Column:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def _fk(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column],
        [f"{target}.id"],
        name=op.f(f"fk_{table}_{column}_{target}"),
        ondelete="RESTRICT",
    )


def _check(table: str, name: str, condition: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(condition, name=op.f(f"ck_{table}_{name}"))


def upgrade() -> None:
    op.create_table(
        CONFLICTS,
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("work_a_id", sa.Uuid(), nullable=False),
        sa.Column("work_b_id", sa.Uuid(), nullable=False),
        sa.Column("certainty", _enum("conflict_certainty", *CERTAINTIES), nullable=False),
        sa.Column(
            "status",
            _enum("conflict_status", *STATUSES),
            server_default="OPEN",
            nullable=False,
        ),
        sa.Column("severity", _enum("severity", *SEVERITIES), nullable=False),
        sa.Column("conflict_types", postgresql.ARRAY(sa.String(length=40)), nullable=False),
        sa.Column(
            "confirmed_types",
            postgresql.ARRAY(sa.String(length=40)),
            server_default=sa.text("'{}'::varchar[]"),
            nullable=False,
        ),
        sa.Column("cross_department", sa.Boolean(), nullable=False),
        sa.Column("uses_simulated_data", sa.Boolean(), nullable=False),
        _tz("overlap_start", nullable=True),
        _tz("overlap_end", nullable=True),
        sa.Column("distance_m", sa.Float(), nullable=True),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("detail", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("rules_version", sa.String(length=10), nullable=False),
        _tz("first_detected_at", nullable=False),
        _tz("last_detected_at", nullable=False),
        sa.Column("detection_count", sa.Integer(), server_default=sa.text("1"), nullable=False),
        _tz("status_changed_at", nullable=True),
        sa.Column("status_changed_by", sa.Uuid(), nullable=True),
        sa.Column("status_note", sa.Text(), nullable=True),
        sa.Column("resolution", _enum("conflict_resolution", *RESOLUTIONS), nullable=True),
        sa.Column("chosen_alternative", sa.String(length=10), nullable=True),
        _now("created_at"),
        _now("updated_at"),
        _check(CONFLICTS, "ordered_pair", "work_a_id < work_b_id"),
        _check(
            CONFLICTS,
            "conflict_types_values",
            f"conflict_types <@ ARRAY[{TYPES}]::varchar[] AND cardinality(conflict_types) >= 2",
        ),
        _check(CONFLICTS, "confirmed_types_subset", "confirmed_types <@ conflict_types"),
        _check(
            CONFLICTS,
            "confirmed_needs_two_grounds",
            "(certainty = 'CONFIRMED') = ('SCHEDULE_OVERLAP' = ANY(confirmed_types) "
            "AND cardinality(confirmed_types) >= 2)",
        ),
        _check(
            CONFLICTS,
            "resolution_when_resolved",
            "(status = 'RESOLVED') = (resolution IS NOT NULL)",
        ),
        _check(
            CONFLICTS,
            "decision_has_note",
            "status NOT IN ('RESOLVED', 'DISMISSED') "
            "OR coalesce(char_length(status_note), 0) >= 10",
        ),
        _check(
            CONFLICTS,
            "alternative_when_resolved",
            "chosen_alternative IS NULL OR status = 'RESOLVED'",
        ),
        _check(
            CONFLICTS,
            "overlap_window",
            "overlap_start IS NULL OR overlap_end IS NULL OR overlap_end > overlap_start",
        ),
        _check(CONFLICTS, "distance_not_negative", "distance_m IS NULL OR distance_m >= 0"),
        _check(CONFLICTS, "detection_count_positive", "detection_count >= 1"),
        _fk(CONFLICTS, "work_a_id", "planned_works"),
        _fk(CONFLICTS, "work_b_id", "planned_works"),
        _fk(CONFLICTS, "status_changed_by", "users"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_planned_work_conflicts")),
        sa.UniqueConstraint(
            "work_a_id", "work_b_id", name=op.f("uq_planned_work_conflicts_work_a_id")
        ),
    )
    op.create_index("ix_planned_work_conflicts_work_b_id", CONFLICTS, ["work_b_id"], unique=False)
    op.create_index(
        "ix_planned_work_conflicts_status_certainty",
        CONFLICTS,
        ["status", "certainty"],
        unique=False,
    )
    op.create_index(
        op.f("ix_planned_work_conflicts_status_changed_by"),
        CONFLICTS,
        ["status_changed_by"],
        unique=False,
    )

    op.create_table(
        EVENTS,
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("conflict_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", _enum("event_type", *EVENT_TYPES), nullable=False),
        sa.Column("from_status", _enum("from_status", *STATUSES), nullable=True),
        sa.Column("to_status", _enum("to_status", *STATUSES), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("detail", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        _fk(EVENTS, "conflict_id", CONFLICTS),
        _fk(EVENTS, "actor_id", "users"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_work_conflict_events")),
    )
    op.create_index(
        "ix_work_conflict_events_conflict_id_created_at",
        EVENTS,
        ["conflict_id", "created_at"],
        unique=False,
    )
    op.create_index(op.f("ix_work_conflict_events_actor_id"), EVENTS, ["actor_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_work_conflict_events_actor_id"), table_name=EVENTS)
    op.drop_index("ix_work_conflict_events_conflict_id_created_at", table_name=EVENTS)
    op.drop_table(EVENTS)
    op.drop_index(op.f("ix_planned_work_conflicts_status_changed_by"), table_name=CONFLICTS)
    op.drop_index("ix_planned_work_conflicts_status_certainty", table_name=CONFLICTS)
    op.drop_index("ix_planned_work_conflicts_work_b_id", table_name=CONFLICTS)
    op.drop_table(CONFLICTS)
