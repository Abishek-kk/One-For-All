"""Multi-incident prioritisation: priority_runs and incident_priorities.

Revision ID: 20261217_0009
Revises: 20261217_0008
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261217_0009"
down_revision: str | Sequence[str] | None = "20261217_0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RUNS = "priority_runs"
ITEMS = "incident_priorities"


def _enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=40)


def _created_at() -> sa.Column:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def upgrade() -> None:
    op.create_table(
        RUNS,
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("requested_by", sa.Uuid(), nullable=True),
        sa.Column("visibility", sa.String(length=60), nullable=False),
        sa.Column("filters", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("filtered", sa.Boolean(), nullable=False),
        sa.Column("config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("config_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("engine_version", sa.String(length=20), nullable=False),
        sa.Column("incident_count", sa.Integer(), nullable=False),
        sa.Column("level_counts", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        _created_at(),
        sa.CheckConstraint(
            "incident_count >= 0", name=op.f("ck_priority_runs_incident_count_not_negative")
        ),
        sa.ForeignKeyConstraint(
            ["requested_by"],
            ["users.id"],
            name=op.f("fk_priority_runs_requested_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_priority_runs")),
    )
    op.create_index(op.f("ix_priority_runs_requested_by"), RUNS, ["requested_by"], unique=False)
    op.create_index(
        "ix_priority_runs_visibility_created_at", RUNS, ["visibility", "created_at"], unique=False
    )

    op.create_table(
        ITEMS,
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("incident_id", sa.Uuid(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column(
            "priority_level",
            _enum("priority_level", "CRITICAL", "HIGH", "MEDIUM", "LOW"),
            nullable=False,
        ),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("score_upper", sa.Float(), nullable=False),
        sa.Column(
            "confidence_level",
            _enum("confidence_level", "HIGH", "MEDIUM", "LOW", "INSUFFICIENT_DATA"),
            nullable=False,
        ),
        sa.Column("needs_assessment", sa.Boolean(), nullable=False),
        sa.Column("source_analysis_id", sa.Uuid(), nullable=True),
        sa.Column("source_decision_id", sa.Uuid(), nullable=True),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        _created_at(),
        sa.CheckConstraint("rank >= 1", name=op.f("ck_incident_priorities_rank_positive")),
        sa.CheckConstraint(
            "score >= 0 AND score <= score_upper AND score_upper <= 100",
            name=op.f("ck_incident_priorities_score_range"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["priority_runs.id"],
            name=op.f("fk_incident_priorities_run_id_priority_runs"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["incident_id"],
            ["incidents.id"],
            name=op.f("fk_incident_priorities_incident_id_incidents"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_analysis_id"],
            ["incident_analyses.id"],
            name=op.f("fk_incident_priorities_source_analysis_id_incident_analyses"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_decision_id"],
            ["agent_decisions.id"],
            name=op.f("fk_incident_priorities_source_decision_id_agent_decisions"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_incident_priorities")),
        sa.UniqueConstraint(
            "run_id", "incident_id", name=op.f("uq_incident_priorities_run_id_incident_id")
        ),
        sa.UniqueConstraint("run_id", "rank", name=op.f("uq_incident_priorities_run_id_rank")),
    )
    op.create_index(
        "ix_incident_priorities_incident_id_created_at",
        ITEMS,
        ["incident_id", "created_at"],
        unique=False,
    )
    for column in ("source_analysis_id", "source_decision_id"):
        op.create_index(op.f(f"ix_incident_priorities_{column}"), ITEMS, [column], unique=False)


def downgrade() -> None:
    for column in ("source_decision_id", "source_analysis_id"):
        op.drop_index(op.f(f"ix_incident_priorities_{column}"), table_name=ITEMS)
    op.drop_index("ix_incident_priorities_incident_id_created_at", table_name=ITEMS)
    op.drop_table(ITEMS)
    op.drop_index("ix_priority_runs_visibility_created_at", table_name=RUNS)
    op.drop_index(op.f("ix_priority_runs_requested_by"), table_name=RUNS)
    op.drop_table(RUNS)
