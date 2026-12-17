"""Phase 09-10 incident intelligence: the incident_analyses history table.

Revision ID: 20261217_0007
Revises: 20261217_0006
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261217_0007"
down_revision: str | Sequence[str] | None = "20261217_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CATEGORIES = (
    "PIPELINE_LEAKAGE",
    "WATER_SUPPLY_DISRUPTION",
    "DRAINAGE_BLOCKAGE",
    "WATER_QUALITY_ISSUE",
    "ROAD_DAMAGE",
    "ROAD_EXCAVATION",
    "TRAFFIC_DISRUPTION",
    "TRAFFIC_SIGNAL_FAULT",
    "POWER_DISRUPTION",
    "ELECTRICAL_INFRASTRUCTURE_DAMAGE",
    "ELECTRICAL_MAINTENANCE",
    "STREETLIGHT_FAULT",
    "WASTE_OVERFLOW",
    "COLLECTION_DISRUPTION",
    "WASTE_FACILITY_ISSUE",
)


def _enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=40)


def upgrade() -> None:
    op.create_table(
        "incident_analyses",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("incident_id", sa.Uuid(), nullable=False),
        sa.Column("requested_by", sa.Uuid(), nullable=True),
        sa.Column("analysis_result", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("model_name", sa.String(length=64), nullable=False),
        sa.Column(
            "analysis_status",
            _enum("analysis_status", "COMPLETED", "COMPLETED_WITHOUT_AI"),
            nullable=False,
        ),
        sa.Column("input_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("visibility", sa.String(length=60), nullable=False),
        sa.Column(
            "review_status",
            _enum("analysis_review_status", "PENDING_REVIEW", "ACCEPTED", "CORRECTED", "REJECTED"),
            server_default="PENDING_REVIEW",
            nullable=False,
        ),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_category", _enum("incident_category", *_CATEGORIES), nullable=True),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(review_status = 'PENDING_REVIEW') = (reviewed_at IS NULL)",
            name=op.f("ck_incident_analyses_review_has_timestamp"),
        ),
        sa.CheckConstraint(
            "review_status = 'PENDING_REVIEW' OR reviewed_by IS NOT NULL",
            name=op.f("ck_incident_analyses_review_has_reviewer"),
        ),
        sa.CheckConstraint(
            "review_status <> 'CORRECTED' OR reviewed_category IS NOT NULL",
            name=op.f("ck_incident_analyses_correction_has_category"),
        ),
        sa.ForeignKeyConstraint(
            ["incident_id"],
            ["incidents.id"],
            name=op.f("fk_incident_analyses_incident_id_incidents"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["requested_by"],
            ["users.id"],
            name=op.f("fk_incident_analyses_requested_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"],
            ["users.id"],
            name=op.f("fk_incident_analyses_reviewed_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_incident_analyses")),
    )
    op.create_index(
        "ix_incident_analyses_incident_id_created_at",
        "incident_analyses",
        ["incident_id", "created_at"],
        unique=False,
    )
    for column in ("requested_by", "reviewed_by"):
        op.create_index(
            op.f(f"ix_incident_analyses_{column}"), "incident_analyses", [column], unique=False
        )
    op.create_index(
        op.f("ix_incident_analyses_input_fingerprint"),
        "incident_analyses",
        ["input_fingerprint"],
        unique=False,
    )


def downgrade() -> None:
    for column in ("reviewed_by", "requested_by"):
        op.drop_index(op.f(f"ix_incident_analyses_{column}"), table_name="incident_analyses")
    op.drop_index(op.f("ix_incident_analyses_input_fingerprint"), table_name="incident_analyses")
    op.drop_index("ix_incident_analyses_incident_id_created_at", table_name="incident_analyses")
    op.drop_table("incident_analyses")
