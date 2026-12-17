"""Cross-department impact coordination: impact_coordinations and impact_findings.

Revision ID: 20261218_0011
Revises: 20261217_0010
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261218_0011"
down_revision: str | Sequence[str] | None = "20261217_0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COORDINATIONS = "impact_coordinations"
FINDINGS = "impact_findings"
DEPARTMENTS = ("WATER", "ROADS_TRAFFIC", "ELECTRICITY", "WASTE_MANAGEMENT")
FINDING_CLASSES = ("VERIFIED_DEPENDENCY", "SPATIAL_PROXIMITY", "POSSIBLE_IMPACT", "UNKNOWN")
UNKNOWN_REASONS = (
    "NO_LOCATION",
    "CONDITION_NOT_REPORTED",
    "DEPENDENCY_NOT_VERIFIED",
    "SIMULATED_DEPENDENCY",
    "NO_DEPENDENCY_DATA",
    "RELATIONSHIP_NOT_VISIBLE",
    "NO_MAPPED_DATA",
)
BASES = ("SPATIAL", "CONFIRMED", "ASSUMED", "SIMULATED")
DATA_BASES = ("REAL", "SIMULATED", "MIXED", "NONE")
SUPPORT_LEVELS = ("SUPPORTED", "UNVERIFIED")


def _enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=40)


def _in(column: str, values: Sequence[str]) -> str:
    quoted = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({quoted})"


def _jsonb(name: str) -> sa.Column:
    return sa.Column(name, postgresql.JSONB(astext_type=sa.Text()), nullable=False)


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


def upgrade() -> None:
    op.create_table(
        COORDINATIONS,
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("incident_id", sa.Uuid(), nullable=False),
        sa.Column("requested_by", sa.Uuid(), nullable=True),
        sa.Column("primary_department", _enum("primary_department", *DEPARTMENTS), nullable=False),
        _jsonb("relevant_departments"),
        sa.Column("verified_dependencies", sa.Integer(), nullable=False),
        sa.Column("spatial_proximities", sa.Integer(), nullable=False),
        sa.Column("possible_impacts", sa.Integer(), nullable=False),
        sa.Column("unknowns", sa.Integer(), nullable=False),
        sa.Column("location_available", sa.Boolean(), nullable=False),
        sa.Column("uses_simulated_data", sa.Boolean(), nullable=False),
        _jsonb("result"),
        sa.Column("rules_version", sa.String(length=10), nullable=False),
        sa.Column("visibility", sa.String(length=60), nullable=False),
        _created_at(),
        sa.CheckConstraint(
            "verified_dependencies >= 0 AND spatial_proximities >= 0 "
            "AND possible_impacts >= 0 AND unknowns >= 0",
            name=op.f("ck_impact_coordinations_counts_not_negative"),
        ),
        _fk(COORDINATIONS, "incident_id", "incidents"),
        _fk(COORDINATIONS, "requested_by", "users"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_impact_coordinations")),
    )
    op.create_index(
        "ix_impact_coordinations_incident_id_created_at",
        COORDINATIONS,
        ["incident_id", "created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_impact_coordinations_requested_by"),
        COORDINATIONS,
        ["requested_by"],
        unique=False,
    )

    op.create_table(
        FINDINGS,
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("coordination_id", sa.Uuid(), nullable=False),
        sa.Column("finding_code", sa.String(length=8), nullable=False),
        sa.Column("finding_class", _enum("finding_class", *FINDING_CLASSES), nullable=False),
        sa.Column("department", _enum("department", *DEPARTMENTS), nullable=True),
        _jsonb("departments"),
        sa.Column("unknown_reason", _enum("unknown_reason", *UNKNOWN_REASONS), nullable=True),
        sa.Column("support_level", sa.String(length=20), nullable=True),
        sa.Column("entity_type", sa.String(length=30), nullable=True),
        sa.Column("entity_id", sa.Uuid(), nullable=True),
        sa.Column("entity_reference", sa.String(length=100), nullable=True),
        sa.Column("related_entity_id", sa.Uuid(), nullable=True),
        sa.Column("related_reference", sa.String(length=100), nullable=True),
        sa.Column("relationship_basis", _enum("relationship_basis", *BASES), nullable=True),
        sa.Column("distance_m", sa.Float(), nullable=True),
        sa.Column("connection_established", sa.Boolean(), nullable=False),
        sa.Column("data_basis", sa.String(length=10), nullable=False),
        sa.Column("critical_facility", sa.Boolean(), nullable=False),
        sa.Column("statement", sa.Text(), nullable=False),
        _jsonb("evidence"),
        _jsonb("detail"),
        _created_at(),
        sa.CheckConstraint(
            "finding_class <> 'VERIFIED_DEPENDENCY' "
            "OR (relationship_basis = 'CONFIRMED' AND data_basis = 'REAL')",
            name=op.f("ck_impact_findings_verified_dependency_is_real"),
        ),
        sa.CheckConstraint(
            "connection_established = (finding_class = 'VERIFIED_DEPENDENCY')",
            name=op.f("ck_impact_findings_only_verified_is_connected"),
        ),
        sa.CheckConstraint(
            "finding_class <> 'SPATIAL_PROXIMITY' "
            "OR (relationship_basis = 'SPATIAL' AND distance_m IS NOT NULL)",
            name=op.f("ck_impact_findings_proximity_is_measured"),
        ),
        sa.CheckConstraint(
            "(finding_class = 'UNKNOWN') = (unknown_reason IS NOT NULL)",
            name=op.f("ck_impact_findings_unknown_has_reason"),
        ),
        sa.CheckConstraint(
            "(finding_class = 'POSSIBLE_IMPACT') = (support_level IS NOT NULL)",
            name=op.f("ck_impact_findings_support_level_for_possible_impact"),
        ),
        sa.CheckConstraint(
            f"support_level IS NULL OR {_in('support_level', SUPPORT_LEVELS)}",
            name=op.f("ck_impact_findings_support_level_values"),
        ),
        sa.CheckConstraint(
            "support_level IS DISTINCT FROM 'SUPPORTED' OR data_basis = 'REAL'",
            name=op.f("ck_impact_findings_simulated_not_supported"),
        ),
        sa.CheckConstraint(
            _in("data_basis", DATA_BASES), name=op.f("ck_impact_findings_data_basis_values")
        ),
        sa.CheckConstraint(
            "distance_m IS NULL OR distance_m >= 0",
            name=op.f("ck_impact_findings_distance_not_negative"),
        ),
        _fk(FINDINGS, "coordination_id", COORDINATIONS),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_impact_findings")),
        sa.UniqueConstraint(
            "coordination_id",
            "finding_code",
            name=op.f("uq_impact_findings_coordination_id"),
        ),
    )
    op.create_index(
        "ix_impact_findings_department_finding_class",
        FINDINGS,
        ["department", "finding_class"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_impact_findings_department_finding_class", table_name=FINDINGS)
    op.drop_table(FINDINGS)
    op.drop_index(op.f("ix_impact_coordinations_requested_by"), table_name=COORDINATIONS)
    op.drop_index("ix_impact_coordinations_incident_id_created_at", table_name=COORDINATIONS)
    op.drop_table(COORDINATIONS)
