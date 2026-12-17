"""Phase 11 central decision agent: the agent_decisions history table.

Revision ID: 20261217_0008
Revises: 20261217_0007
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261217_0008"
down_revision: str | Sequence[str] | None = "20261217_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "agent_decisions"


def _enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=40)


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "decision_type",
            _enum("decision_type", "INCIDENT_RESPONSE", "PLANNED_WORK_PREFLIGHT"),
            nullable=False,
        ),
        sa.Column("incident_id", sa.Uuid(), nullable=True),
        sa.Column("planned_work_id", sa.Uuid(), nullable=True),
        sa.Column("source_analysis_id", sa.Uuid(), nullable=True),
        sa.Column("requested_by", sa.Uuid(), nullable=True),
        sa.Column("decision_result", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "risk_level", _enum("risk_level", "LOW", "MEDIUM", "HIGH", "CRITICAL"), nullable=False
        ),
        sa.Column("immediate_review_required", sa.Boolean(), nullable=False),
        sa.Column("model_name", sa.String(length=64), nullable=False),
        sa.Column("ai_status", sa.String(length=40), nullable=False),
        sa.Column("visibility", sa.String(length=60), nullable=False),
        sa.Column(
            "review_status",
            _enum("review_status", "PENDING", "APPROVED", "REJECTED", "MODIFICATION_REQUESTED"),
            server_default="PENDING",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(decision_type = 'INCIDENT_RESPONSE' AND incident_id IS NOT NULL AND planned_work_id IS NULL) OR (decision_type = 'PLANNED_WORK_PREFLIGHT' AND planned_work_id IS NOT NULL AND incident_id IS NULL)",
            name=op.f("ck_agent_decisions_subject_matches_type"),
        ),
        sa.ForeignKeyConstraint(
            ["incident_id"],
            ["incidents.id"],
            name=op.f("fk_agent_decisions_incident_id_incidents"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["planned_work_id"],
            ["planned_works.id"],
            name=op.f("fk_agent_decisions_planned_work_id_planned_works"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_analysis_id"],
            ["incident_analyses.id"],
            name=op.f("fk_agent_decisions_source_analysis_id_incident_analyses"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["requested_by"],
            ["users.id"],
            name=op.f("fk_agent_decisions_requested_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_decisions")),
    )
    for subject in ("incident_id", "planned_work_id"):
        op.create_index(
            f"ix_agent_decisions_{subject}_created_at", TABLE, [subject, "created_at"], unique=False
        )
    for column in ("source_analysis_id", "requested_by"):
        op.create_index(op.f(f"ix_agent_decisions_{column}"), TABLE, [column], unique=False)


def downgrade() -> None:
    for column in ("requested_by", "source_analysis_id"):
        op.drop_index(op.f(f"ix_agent_decisions_{column}"), table_name=TABLE)
    for subject in ("planned_work_id", "incident_id"):
        op.drop_index(f"ix_agent_decisions_{subject}_created_at", table_name=TABLE)
    op.drop_table(TABLE)
