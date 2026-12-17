"""Create the Urban ATC database schema.

Revision ID: 20261217_0002
Revises: 20261217_0001
Create Date: 2026-12-17

Tables, constraints and indexes were rendered by Alembic's autogenerate from app.models against
an empty database, then reviewed. Added by hand, because autogenerate cannot produce them:
  - the sequences behind INC-/PW-/AP- reference numbers (created before the tables using them)
  - the trigger that makes audit_logs append-only
Reference data (departments and roles) is seeded by the next migration.
"""

from collections.abc import Sequence

import geoalchemy2
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261217_0002"
down_revision: str | Sequence[str] | None = "20261217_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NUMBER_SEQUENCES = ("incident_number_seq", "planned_work_number_seq", "action_plan_number_seq")

AUDIT_GUARD_FUNCTION = """
CREATE FUNCTION audit_logs_reject_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit_logs is append-only: % is not allowed', TG_OP
        USING ERRCODE = 'restrict_violation';
END;
$$
"""


def upgrade() -> None:
    for name in NUMBER_SEQUENCES:
        op.execute(sa.schema.CreateSequence(sa.Sequence(name)))

    op.create_table(
        "departments",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "code",
            sa.Enum(
                "WATER",
                "ROADS_TRAFFIC",
                "ELECTRICITY",
                "WASTE_MANAGEMENT",
                name="department_code",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_departments")),
        sa.UniqueConstraint("code", name=op.f("uq_departments_code")),
        sa.UniqueConstraint("name", name=op.f("uq_departments_name")),
    )
    op.create_table(
        "roles",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "code",
            sa.Enum(
                "FIELD_WORKER",
                "DEPARTMENT_ADMIN",
                "CENTRAL_ADMIN",
                name="role_code",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_roles")),
        sa.UniqueConstraint("code", name=op.f("uq_roles_code")),
        sa.UniqueConstraint("name", name=op.f("uq_roles_name")),
    )
    op.create_table(
        "infrastructure_assets",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("asset_code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column(
            "category",
            sa.Enum(
                "WATER_PIPELINE",
                "ROAD",
                "ELECTRICITY_LINE",
                "ELECTRICITY_ASSET",
                "WASTE_ROUTE",
                "WASTE_FACILITY",
                "DRAINAGE",
                name="asset_category",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("department_id", sa.Uuid(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "geometry",
            geoalchemy2.types.Geometry(
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
                nullable=False,
            ),
            nullable=False,
        ),
        sa.Column(
            "location",
            geoalchemy2.types.Geometry(
                geometry_type="POINT",
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
            ),
            sa.Computed("ST_PointOnSurface(geometry)", persisted=True),
            nullable=True,
        ),
        sa.Column(
            "properties",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("data_source", sa.String(length=200), nullable=False),
        sa.Column(
            "data_reliability",
            sa.Enum(
                "HIGH",
                "MEDIUM",
                "LOW",
                "UNKNOWN",
                name="data_reliability",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            server_default="UNKNOWN",
            nullable=False,
        ),
        sa.Column(
            "verification_status",
            sa.Enum(
                "UNVERIFIED",
                "VERIFIED",
                "DISPUTED",
                "OUTDATED",
                name="asset_verification_status",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            server_default="UNVERIFIED",
            nullable=False,
        ),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "geometry IS NULL OR GeometryType(geometry) IN ('POINT', 'LINESTRING', 'POLYGON', 'MULTIPOINT', 'MULTILINESTRING', 'MULTIPOLYGON')",
            name=op.f("ck_infrastructure_assets_geometry_type"),
        ),
        sa.CheckConstraint(
            "verification_status <> 'VERIFIED' OR last_verified_at IS NOT NULL",
            name=op.f("ck_infrastructure_assets_verified_has_timestamp"),
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name=op.f("fk_infrastructure_assets_department_id_departments"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_infrastructure_assets")),
        sa.UniqueConstraint("asset_code", name=op.f("uq_infrastructure_assets_asset_code")),
    )
    op.create_index(
        op.f("ix_infrastructure_assets_category"),
        "infrastructure_assets",
        ["category"],
        unique=False,
    )
    op.create_index(
        op.f("ix_infrastructure_assets_department_id"),
        "infrastructure_assets",
        ["department_id"],
        unique=False,
    )
    op.create_index(
        "ix_infrastructure_assets_geometry",
        "infrastructure_assets",
        ["geometry"],
        unique=False,
        postgresql_using="gist",
    )
    op.create_index(
        "ix_infrastructure_assets_location",
        "infrastructure_assets",
        ["location"],
        unique=False,
        postgresql_using="gist",
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("employee_id", sa.String(length=20), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("phone_number", sa.String(length=20), nullable=True),
        sa.Column("department_id", sa.Uuid(), nullable=True),
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "email ~ '^[^@[:space:]]+@[^@[:space:]]+[.][^@[:space:]]+$'",
            name=op.f("ck_users_email_format"),
        ),
        sa.CheckConstraint("email = lower(email)", name=op.f("ck_users_email_lowercase")),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name=op.f("fk_users_department_id_departments"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"], ["roles.id"], name=op.f("fk_users_role_id_roles"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
        sa.UniqueConstraint("employee_id", name=op.f("uq_users_employee_id")),
    )
    op.create_index(op.f("ix_users_department_id"), "users", ["department_id"], unique=False)
    op.create_index(op.f("ix_users_role_id"), "users", ["role_id"], unique=False)
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column(
            "entity_type",
            sa.Enum(
                "DEPARTMENT",
                "ROLE",
                "USER",
                "INFRASTRUCTURE_ASSET",
                "INCIDENT",
                "PLANNED_WORK",
                "VERIFICATION",
                "ACTION_PLAN",
                "APPROVAL",
                "TASK",
                "TASK_PROGRESS_UPDATE",
                "EVIDENCE",
                "NOTIFICATION",
                name="entity_type",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("entity_id", sa.Uuid(), nullable=True),
        sa.Column("old_values", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("new_values", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "action ~ '^[A-Z][A-Z0-9_]*$'", name=op.f("ck_audit_logs_action_format")
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_audit_logs_actor_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
    )
    op.create_index(op.f("ix_audit_logs_actor_id"), "audit_logs", ["actor_id"], unique=False)
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"], unique=False)
    op.create_index(
        "ix_audit_logs_entity",
        "audit_logs",
        ["entity_type", "entity_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "incidents",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "incident_number",
            sa.String(length=20),
            server_default=sa.text("'INC-' || lpad(nextval('incident_number_seq')::text, 6, '0')"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("incident_type", sa.String(length=64), nullable=False),
        sa.Column("department_id", sa.Uuid(), nullable=False),
        sa.Column("reported_by", sa.Uuid(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "REPORTED",
                "UNDER_REVIEW",
                "VERIFIED",
                "ANALYZING",
                "PLAN_PENDING",
                "APPROVED",
                "IN_PROGRESS",
                "RESOLVED",
                "REJECTED",
                "CLOSED",
                name="incident_status",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            server_default="REPORTED",
            nullable=False,
        ),
        sa.Column(
            "severity",
            sa.Enum(
                "LOW",
                "MEDIUM",
                "HIGH",
                "CRITICAL",
                name="severity",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column(
            "priority",
            sa.Enum(
                "LOW",
                "MEDIUM",
                "HIGH",
                "URGENT",
                name="priority",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            server_default="MEDIUM",
            nullable=False,
        ),
        sa.Column(
            "situation",
            sa.Enum(
                "ESCALATING",
                "ONGOING",
                "CONTAINED",
                "RESOLVED",
                name="incident_situation",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=True,
        ),
        sa.Column(
            "location",
            geoalchemy2.types.Geometry(
                geometry_type="POINT",
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
                nullable=False,
            ),
            nullable=False,
        ),
        sa.Column("location_description", sa.String(length=255), nullable=True),
        sa.Column(
            "geometry",
            geoalchemy2.types.Geometry(
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
            ),
            nullable=True,
        ),
        sa.Column(
            "reported_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "geometry IS NULL OR GeometryType(geometry) IN ('POINT', 'LINESTRING', 'POLYGON', 'MULTIPOINT', 'MULTILINESTRING', 'MULTIPOLYGON')",
            name=op.f("ck_incidents_geometry_type"),
        ),
        sa.CheckConstraint(
            "incident_number ~ '^INC-[0-9]{6,}$'", name=op.f("ck_incidents_incident_number_format")
        ),
        sa.CheckConstraint(
            "status NOT IN ('RESOLVED', 'CLOSED') OR resolved_at IS NOT NULL",
            name=op.f("ck_incidents_resolved_has_timestamp"),
        ),
        sa.CheckConstraint(
            "resolved_at IS NULL OR resolved_at >= reported_at",
            name=op.f("ck_incidents_resolved_after_reported"),
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name=op.f("fk_incidents_department_id_departments"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reported_by"],
            ["users.id"],
            name=op.f("fk_incidents_reported_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_incidents")),
        sa.UniqueConstraint("incident_number", name=op.f("uq_incidents_incident_number")),
    )
    op.create_index(
        op.f("ix_incidents_department_id"), "incidents", ["department_id"], unique=False
    )
    op.create_index(
        "ix_incidents_geometry", "incidents", ["geometry"], unique=False, postgresql_using="gist"
    )
    op.create_index(
        "ix_incidents_location", "incidents", ["location"], unique=False, postgresql_using="gist"
    )
    op.create_index("ix_incidents_reported_at", "incidents", ["reported_at"], unique=False)
    op.create_index(op.f("ix_incidents_reported_by"), "incidents", ["reported_by"], unique=False)
    op.create_index(
        "ix_incidents_status_reported_at", "incidents", ["status", "reported_at"], unique=False
    )
    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("recipient_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column(
            "notification_type",
            sa.Enum(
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
                name="notification_type",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column(
            "related_entity_type",
            sa.Enum(
                "DEPARTMENT",
                "ROLE",
                "USER",
                "INFRASTRUCTURE_ASSET",
                "INCIDENT",
                "PLANNED_WORK",
                "VERIFICATION",
                "ACTION_PLAN",
                "APPROVAL",
                "TASK",
                "TASK_PROGRESS_UPDATE",
                "EVIDENCE",
                "NOTIFICATION",
                name="related_entity_type",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=True,
        ),
        sa.Column("related_entity_id", sa.Uuid(), nullable=True),
        sa.Column("is_read", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(related_entity_type IS NULL) = (related_entity_id IS NULL)",
            name=op.f("ck_notifications_related_entity_complete"),
        ),
        sa.CheckConstraint(
            "is_read = (read_at IS NOT NULL)", name=op.f("ck_notifications_read_has_timestamp")
        ),
        sa.CheckConstraint(
            "read_at IS NULL OR read_at >= created_at",
            name=op.f("ck_notifications_read_after_created"),
        ),
        sa.ForeignKeyConstraint(
            ["recipient_id"],
            ["users.id"],
            name=op.f("fk_notifications_recipient_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
    )
    op.create_index(
        "ix_notifications_recipient_id_created_at",
        "notifications",
        ["recipient_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_notifications_recipient_id_unread",
        "notifications",
        ["recipient_id"],
        unique=False,
        postgresql_where="NOT is_read",
    )
    op.create_table(
        "planned_works",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "work_number",
            sa.String(length=20),
            server_default=sa.text(
                "'PW-' || lpad(nextval('planned_work_number_seq')::text, 6, '0')"
            ),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("department_id", sa.Uuid(), nullable=False),
        sa.Column("submitted_by", sa.Uuid(), nullable=False),
        sa.Column("work_type", sa.String(length=64), nullable=False),
        sa.Column(
            "location",
            geoalchemy2.types.Geometry(
                geometry_type="POINT",
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
            ),
            nullable=True,
        ),
        sa.Column("location_description", sa.String(length=255), nullable=False),
        sa.Column(
            "geometry",
            geoalchemy2.types.Geometry(
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
            ),
            nullable=True,
        ),
        sa.Column("planned_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("planned_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "coordination_requirements",
            postgresql.ARRAY(sa.String(length=40)),
            server_default=sa.text("'{}'::varchar[]"),
            nullable=False,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "SUBMITTED",
                "UNDER_REVIEW",
                "MODIFICATION_REQUESTED",
                "APPROVED",
                "REJECTED",
                "IN_PROGRESS",
                "COMPLETED",
                "CANCELLED",
                name="planned_work_status",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            server_default="SUBMITTED",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "coordination_requirements <@ ARRAY['ROAD_CLOSURE', 'TRAFFIC_DIVERSION', 'POWER_SHUTDOWN', 'WATER_INTERRUPTION', 'WASTE_COLLECTION_CHANGE', 'HEAVY_MACHINERY']::varchar[]",
            name=op.f("ck_planned_works_coordination_requirements_values"),
        ),
        sa.CheckConstraint(
            "geometry IS NULL OR GeometryType(geometry) IN ('POINT', 'LINESTRING', 'POLYGON', 'MULTIPOINT', 'MULTILINESTRING', 'MULTIPOLYGON')",
            name=op.f("ck_planned_works_geometry_type"),
        ),
        sa.CheckConstraint(
            "work_number ~ '^PW-[0-9]{6,}$'", name=op.f("ck_planned_works_work_number_format")
        ),
        sa.CheckConstraint(
            "planned_end > planned_start", name=op.f("ck_planned_works_planned_end_after_start")
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name=op.f("fk_planned_works_department_id_departments"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["submitted_by"],
            ["users.id"],
            name=op.f("fk_planned_works_submitted_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_planned_works")),
        sa.UniqueConstraint("work_number", name=op.f("uq_planned_works_work_number")),
    )
    op.create_index(
        op.f("ix_planned_works_department_id"), "planned_works", ["department_id"], unique=False
    )
    op.create_index(
        "ix_planned_works_geometry",
        "planned_works",
        ["geometry"],
        unique=False,
        postgresql_using="gist",
    )
    op.create_index(
        "ix_planned_works_location",
        "planned_works",
        ["location"],
        unique=False,
        postgresql_using="gist",
    )
    op.create_index(
        "ix_planned_works_planned_start", "planned_works", ["planned_start"], unique=False
    )
    op.create_index("ix_planned_works_status", "planned_works", ["status"], unique=False)
    op.create_index(
        op.f("ix_planned_works_submitted_by"), "planned_works", ["submitted_by"], unique=False
    )
    op.create_table(
        "verifications",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "reference_type",
            sa.Enum(
                "INCIDENT",
                "PLANNED_WORK",
                "INFRASTRUCTURE_ASSET",
                "TASK",
                name="verification_reference_type",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("reference_id", sa.Uuid(), nullable=False),
        sa.Column("department_id", sa.Uuid(), nullable=False),
        sa.Column("requested_by", sa.Uuid(), nullable=True),
        sa.Column("verified_by", sa.Uuid(), nullable=True),
        sa.Column(
            "verification_status",
            sa.Enum(
                "PENDING",
                "VERIFIED",
                "REJECTED",
                "NEEDS_MORE_INFORMATION",
                name="verification_status",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            server_default="PENDING",
            nullable=False,
        ),
        sa.Column("request_notes", sa.Text(), nullable=True),
        sa.Column("verification_notes", sa.Text(), nullable=True),
        sa.Column(
            "evidence_metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "requested_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(verification_status = 'PENDING') = (verified_at IS NULL)",
            name=op.f("ck_verifications_decision_has_timestamp"),
        ),
        sa.CheckConstraint(
            "verification_status = 'PENDING' OR verified_by IS NOT NULL",
            name=op.f("ck_verifications_decision_has_verifier"),
        ),
        sa.CheckConstraint(
            "verified_at IS NULL OR verified_at >= requested_at",
            name=op.f("ck_verifications_verified_after_requested"),
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name=op.f("fk_verifications_department_id_departments"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["requested_by"],
            ["users.id"],
            name=op.f("fk_verifications_requested_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["verified_by"],
            ["users.id"],
            name=op.f("fk_verifications_verified_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_verifications")),
    )
    op.create_index(
        "ix_verifications_department_id_status",
        "verifications",
        ["department_id", "verification_status"],
        unique=False,
    )
    op.create_index(
        "ix_verifications_reference",
        "verifications",
        ["reference_type", "reference_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_verifications_requested_by"), "verifications", ["requested_by"], unique=False
    )
    op.create_index(
        op.f("ix_verifications_verified_by"), "verifications", ["verified_by"], unique=False
    )
    op.create_table(
        "action_plans",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "plan_number",
            sa.String(length=20),
            server_default=sa.text(
                "'AP-' || lpad(nextval('action_plan_number_seq')::text, 6, '0')"
            ),
            nullable=False,
        ),
        sa.Column("incident_id", sa.Uuid(), nullable=True),
        sa.Column("planned_work_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "PENDING_APPROVAL",
                "APPROVED",
                "REJECTED",
                "MODIFICATION_REQUESTED",
                "UNDER_EXECUTION",
                "COMPLETED",
                "SUPERSEDED",
                "CANCELLED",
                name="action_plan_status",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            server_default="PENDING_APPROVAL",
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("approved_by", sa.Uuid(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "generated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "plan_number ~ '^AP-[0-9]{6,}$'", name=op.f("ck_action_plans_plan_number_format")
        ),
        sa.CheckConstraint(
            "status NOT IN ('APPROVED', 'UNDER_EXECUTION', 'COMPLETED') OR (approved_by IS NOT NULL AND approved_at IS NOT NULL)",
            name=op.f("ck_action_plans_approved_by_a_person"),
        ),
        sa.CheckConstraint(
            "num_nonnulls(incident_id, planned_work_id) = 1",
            name=op.f("ck_action_plans_exactly_one_subject"),
        ),
        sa.CheckConstraint("version >= 1", name=op.f("ck_action_plans_version_positive")),
        sa.ForeignKeyConstraint(
            ["approved_by"],
            ["users.id"],
            name=op.f("fk_action_plans_approved_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["incident_id"],
            ["incidents.id"],
            name=op.f("fk_action_plans_incident_id_incidents"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["planned_work_id"],
            ["planned_works.id"],
            name=op.f("fk_action_plans_planned_work_id_planned_works"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_action_plans")),
        sa.UniqueConstraint("plan_number", name=op.f("uq_action_plans_plan_number")),
    )
    op.create_index(
        op.f("ix_action_plans_incident_id"), "action_plans", ["incident_id"], unique=False
    )
    op.create_index(
        op.f("ix_action_plans_planned_work_id"), "action_plans", ["planned_work_id"], unique=False
    )
    op.create_index(op.f("ix_action_plans_status"), "action_plans", ["status"], unique=False)
    op.create_table(
        "approvals",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("action_plan_id", sa.Uuid(), nullable=False),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column(
            "decision",
            sa.Enum(
                "PENDING",
                "APPROVED",
                "REJECTED",
                "MODIFICATION_REQUESTED",
                name="approval_decision",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            server_default="PENDING",
            nullable=False,
        ),
        sa.Column("comments", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(decision = 'PENDING') = (reviewed_at IS NULL)",
            name=op.f("ck_approvals_decision_has_timestamp"),
        ),
        sa.CheckConstraint(
            "decision = 'PENDING' OR reviewed_by IS NOT NULL",
            name=op.f("ck_approvals_decision_has_reviewer"),
        ),
        sa.CheckConstraint(
            "decision NOT IN ('REJECTED', 'MODIFICATION_REQUESTED') OR length(trim(coalesce(comments, ''))) > 0",
            name=op.f("ck_approvals_negative_decision_has_comments"),
        ),
        sa.CheckConstraint(
            "reviewed_at IS NULL OR reviewed_at >= created_at",
            name=op.f("ck_approvals_reviewed_after_requested"),
        ),
        sa.ForeignKeyConstraint(
            ["action_plan_id"],
            ["action_plans.id"],
            name=op.f("fk_approvals_action_plan_id_action_plans"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"],
            ["users.id"],
            name=op.f("fk_approvals_reviewed_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_approvals")),
    )
    op.create_index(
        op.f("ix_approvals_action_plan_id"), "approvals", ["action_plan_id"], unique=False
    )
    op.create_index(op.f("ix_approvals_reviewed_by"), "approvals", ["reviewed_by"], unique=False)
    op.create_table(
        "tasks",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("action_plan_id", sa.Uuid(), nullable=True),
        sa.Column("assigned_to", sa.Uuid(), nullable=False),
        sa.Column("department_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "location",
            geoalchemy2.types.Geometry(
                geometry_type="POINT",
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
            ),
            nullable=True,
        ),
        sa.Column("location_description", sa.String(length=255), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "ASSIGNED",
                "ACCEPTED",
                "IN_PROGRESS",
                "BLOCKED",
                "COMPLETED",
                "CANCELLED",
                name="task_status",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            server_default="ASSIGNED",
            nullable=False,
        ),
        sa.Column(
            "priority",
            sa.Enum(
                "LOW",
                "MEDIUM",
                "HIGH",
                "URGENT",
                name="priority",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            server_default="MEDIUM",
            nullable=False,
        ),
        sa.Column("progress", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "assigned_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(status = 'COMPLETED') = (completed_at IS NOT NULL)",
            name=op.f("ck_tasks_completed_has_timestamp"),
        ),
        sa.CheckConstraint(
            "status NOT IN ('IN_PROGRESS', 'BLOCKED') OR started_at IS NOT NULL",
            name=op.f("ck_tasks_started_has_timestamp"),
        ),
        sa.CheckConstraint(
            "completed_at IS NULL OR completed_at >= assigned_at",
            name=op.f("ck_tasks_completed_after_assigned"),
        ),
        sa.CheckConstraint("progress BETWEEN 0 AND 100", name=op.f("ck_tasks_progress_range")),
        sa.CheckConstraint(
            "started_at IS NULL OR started_at >= assigned_at",
            name=op.f("ck_tasks_started_after_assigned"),
        ),
        sa.ForeignKeyConstraint(
            ["action_plan_id"],
            ["action_plans.id"],
            name=op.f("fk_tasks_action_plan_id_action_plans"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["assigned_to"],
            ["users.id"],
            name=op.f("fk_tasks_assigned_to_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name=op.f("fk_tasks_department_id_departments"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tasks")),
    )
    op.create_index(op.f("ix_tasks_action_plan_id"), "tasks", ["action_plan_id"], unique=False)
    op.create_index("ix_tasks_assigned_to_status", "tasks", ["assigned_to", "status"], unique=False)
    op.create_index(op.f("ix_tasks_department_id"), "tasks", ["department_id"], unique=False)
    op.create_index(
        "ix_tasks_location", "tasks", ["location"], unique=False, postgresql_using="gist"
    )
    op.create_index("ix_tasks_status", "tasks", ["status"], unique=False)
    op.create_table(
        "evidence",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("uploaded_by", sa.Uuid(), nullable=False),
        sa.Column("incident_id", sa.Uuid(), nullable=True),
        sa.Column("planned_work_id", sa.Uuid(), nullable=True),
        sa.Column("task_id", sa.Uuid(), nullable=True),
        sa.Column("verification_id", sa.Uuid(), nullable=True),
        sa.Column("file_url", sa.String(length=2048), nullable=False),
        sa.Column("file_type", sa.String(length=100), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "uploaded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "location",
            geoalchemy2.types.Geometry(
                geometry_type="POINT",
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
            ),
            nullable=True,
        ),
        sa.Column("location_accuracy_m", sa.Float(), nullable=True),
        sa.CheckConstraint(
            "file_type ~ '^[a-z]+/[a-z0-9.+-]+$'", name=op.f("ck_evidence_file_type_mime")
        ),
        sa.CheckConstraint("file_size > 0", name=op.f("ck_evidence_file_size_positive")),
        sa.CheckConstraint(
            "location_accuracy_m IS NULL OR location_accuracy_m >= 0",
            name=op.f("ck_evidence_location_accuracy_non_negative"),
        ),
        sa.CheckConstraint(
            "num_nonnulls(incident_id, planned_work_id, task_id, verification_id) = 1",
            name=op.f("ck_evidence_exactly_one_subject"),
        ),
        sa.ForeignKeyConstraint(
            ["incident_id"],
            ["incidents.id"],
            name=op.f("fk_evidence_incident_id_incidents"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["planned_work_id"],
            ["planned_works.id"],
            name=op.f("fk_evidence_planned_work_id_planned_works"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["task_id"], ["tasks.id"], name=op.f("fk_evidence_task_id_tasks"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"],
            ["users.id"],
            name=op.f("fk_evidence_uploaded_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["verification_id"],
            ["verifications.id"],
            name=op.f("fk_evidence_verification_id_verifications"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evidence")),
    )
    op.create_index(
        "ix_evidence_incident_id",
        "evidence",
        ["incident_id"],
        unique=False,
        postgresql_where="incident_id IS NOT NULL",
    )
    op.create_index(
        "ix_evidence_location", "evidence", ["location"], unique=False, postgresql_using="gist"
    )
    op.create_index(
        "ix_evidence_planned_work_id",
        "evidence",
        ["planned_work_id"],
        unique=False,
        postgresql_where="planned_work_id IS NOT NULL",
    )
    op.create_index(
        "ix_evidence_task_id",
        "evidence",
        ["task_id"],
        unique=False,
        postgresql_where="task_id IS NOT NULL",
    )
    op.create_index(op.f("ix_evidence_uploaded_by"), "evidence", ["uploaded_by"], unique=False)
    op.create_index(
        "ix_evidence_verification_id",
        "evidence",
        ["verification_id"],
        unique=False,
        postgresql_where="verification_id IS NOT NULL",
    )
    op.create_table(
        "task_progress_updates",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("author_id", sa.Uuid(), nullable=False),
        sa.Column(
            "update_type",
            sa.Enum(
                "PROGRESS",
                "OBSTACLE",
                "ASSISTANCE_REQUEST",
                "STATUS_CHANGE",
                "NOTE",
                name="task_update_type",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("progress", sa.SmallInteger(), nullable=True),
        sa.Column("detail", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "update_type <> 'PROGRESS' OR progress IS NOT NULL",
            name=op.f("ck_task_progress_updates_progress_given"),
        ),
        sa.CheckConstraint(
            "progress IS NULL OR progress BETWEEN 0 AND 100",
            name=op.f("ck_task_progress_updates_progress_range"),
        ),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["users.id"],
            name=op.f("fk_task_progress_updates_author_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["tasks.id"],
            name=op.f("fk_task_progress_updates_task_id_tasks"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_task_progress_updates")),
    )
    op.create_index(
        op.f("ix_task_progress_updates_author_id"),
        "task_progress_updates",
        ["author_id"],
        unique=False,
    )
    op.create_index(
        "ix_task_progress_updates_task_id_created_at",
        "task_progress_updates",
        ["task_id", "created_at"],
        unique=False,
    )

    # Audit history cannot be rewritten: block UPDATE and DELETE per row, and TRUNCATE.
    op.execute(AUDIT_GUARD_FUNCTION)
    op.execute(
        "CREATE TRIGGER audit_logs_append_only BEFORE UPDATE OR DELETE ON audit_logs "
        "FOR EACH ROW EXECUTE FUNCTION audit_logs_reject_change()"
    )
    op.execute(
        "CREATE TRIGGER audit_logs_no_truncate BEFORE TRUNCATE ON audit_logs "
        "FOR EACH STATEMENT EXECUTE FUNCTION audit_logs_reject_change()"
    )


def downgrade() -> None:
    # Dropping audit_logs removes its triggers; the function goes afterwards.
    op.drop_index(op.f("ix_task_progress_updates_author_id"), table_name="task_progress_updates")
    op.drop_index("ix_task_progress_updates_task_id_created_at", table_name="task_progress_updates")
    op.drop_table("task_progress_updates")
    op.drop_index(
        "ix_evidence_incident_id", table_name="evidence", postgresql_where="incident_id IS NOT NULL"
    )
    op.drop_index("ix_evidence_location", table_name="evidence", postgresql_using="gist")
    op.drop_index(
        "ix_evidence_planned_work_id",
        table_name="evidence",
        postgresql_where="planned_work_id IS NOT NULL",
    )
    op.drop_index(
        "ix_evidence_task_id", table_name="evidence", postgresql_where="task_id IS NOT NULL"
    )
    op.drop_index(op.f("ix_evidence_uploaded_by"), table_name="evidence")
    op.drop_index(
        "ix_evidence_verification_id",
        table_name="evidence",
        postgresql_where="verification_id IS NOT NULL",
    )
    op.drop_table("evidence")
    op.drop_index(op.f("ix_tasks_action_plan_id"), table_name="tasks")
    op.drop_index("ix_tasks_assigned_to_status", table_name="tasks")
    op.drop_index(op.f("ix_tasks_department_id"), table_name="tasks")
    op.drop_index("ix_tasks_location", table_name="tasks", postgresql_using="gist")
    op.drop_index("ix_tasks_status", table_name="tasks")
    op.drop_table("tasks")
    op.drop_index(op.f("ix_approvals_action_plan_id"), table_name="approvals")
    op.drop_index(op.f("ix_approvals_reviewed_by"), table_name="approvals")
    op.drop_table("approvals")
    op.drop_index(op.f("ix_action_plans_incident_id"), table_name="action_plans")
    op.drop_index(op.f("ix_action_plans_planned_work_id"), table_name="action_plans")
    op.drop_index(op.f("ix_action_plans_status"), table_name="action_plans")
    op.drop_table("action_plans")
    op.drop_index("ix_verifications_department_id_status", table_name="verifications")
    op.drop_index("ix_verifications_reference", table_name="verifications")
    op.drop_index(op.f("ix_verifications_requested_by"), table_name="verifications")
    op.drop_index(op.f("ix_verifications_verified_by"), table_name="verifications")
    op.drop_table("verifications")
    op.drop_index(op.f("ix_planned_works_department_id"), table_name="planned_works")
    op.drop_index("ix_planned_works_geometry", table_name="planned_works", postgresql_using="gist")
    op.drop_index("ix_planned_works_location", table_name="planned_works", postgresql_using="gist")
    op.drop_index("ix_planned_works_planned_start", table_name="planned_works")
    op.drop_index("ix_planned_works_status", table_name="planned_works")
    op.drop_index(op.f("ix_planned_works_submitted_by"), table_name="planned_works")
    op.drop_table("planned_works")
    op.drop_index("ix_notifications_recipient_id_created_at", table_name="notifications")
    op.drop_index(
        "ix_notifications_recipient_id_unread",
        table_name="notifications",
        postgresql_where="NOT is_read",
    )
    op.drop_table("notifications")
    op.drop_index(op.f("ix_incidents_department_id"), table_name="incidents")
    op.drop_index("ix_incidents_geometry", table_name="incidents", postgresql_using="gist")
    op.drop_index("ix_incidents_location", table_name="incidents", postgresql_using="gist")
    op.drop_index("ix_incidents_reported_at", table_name="incidents")
    op.drop_index(op.f("ix_incidents_reported_by"), table_name="incidents")
    op.drop_index("ix_incidents_status_reported_at", table_name="incidents")
    op.drop_table("incidents")
    op.drop_index(op.f("ix_audit_logs_actor_id"), table_name="audit_logs")
    op.drop_index("ix_audit_logs_created_at", table_name="audit_logs")
    op.drop_index("ix_audit_logs_entity", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_index(op.f("ix_users_department_id"), table_name="users")
    op.drop_index(op.f("ix_users_role_id"), table_name="users")
    op.drop_table("users")
    op.drop_index(op.f("ix_infrastructure_assets_category"), table_name="infrastructure_assets")
    op.drop_index(
        op.f("ix_infrastructure_assets_department_id"), table_name="infrastructure_assets"
    )
    op.drop_index(
        "ix_infrastructure_assets_geometry",
        table_name="infrastructure_assets",
        postgresql_using="gist",
    )
    op.drop_index(
        "ix_infrastructure_assets_location",
        table_name="infrastructure_assets",
        postgresql_using="gist",
    )
    op.drop_table("infrastructure_assets")
    op.drop_table("roles")
    op.drop_table("departments")

    op.execute("DROP FUNCTION IF EXISTS audit_logs_reject_change()")
    for name in reversed(NUMBER_SEQUENCES):
        op.execute(sa.schema.DropSequence(sa.Sequence(name)))
