"""Model structure checks that need no database."""

import pytest
from geoalchemy2 import Geometry
from sqlalchemy import BigInteger, CheckConstraint, DateTime, Enum, Table, Uuid
from sqlalchemy.orm import configure_mappers

import app.models as models
from app.db.base import Base
from app.models.types import SRID

EXPECTED_TABLES = {
    "departments",
    "roles",
    "users",
    "infrastructure_assets",
    "incidents",
    "planned_works",
    "verifications",
    "action_plans",
    "action_plan_versions",
    "approvals",
    "tasks",
    "task_progress_updates",
    "evidence",
    "audit_logs",
    "notifications",
    "places",
    "incident_analyses",
    "agent_decisions",
    "priority_runs",
    "incident_priorities",
    "escalation_events",
    "priority_overrides",
    "priority_changes",
    "impact_coordinations",
    "impact_findings",
    "planned_work_conflicts",
    "work_conflict_events",
}

# Foreign keys deliberately left without an index, with the reason.
UNINDEXED_FOREIGN_KEYS = {
    # Rarely queried ("plans approved by X"); users are deactivated, never deleted.
    ("action_plans", "approved_by"),
}

TABLES = sorted(Base.metadata.tables.values(), key=lambda table: table.name)


def test_all_models_are_registered() -> None:
    assert set(Base.metadata.tables) == EXPECTED_TABLES
    assert set(models.__all__) >= {
        "Department",
        "Role",
        "User",
        "InfrastructureAsset",
        "Incident",
        "PlannedWork",
        "Verification",
        "ActionPlan",
        "Approval",
        "Task",
        "TaskProgressUpdate",
        "Evidence",
        "AuditLog",
        "Notification",
    }


def test_relationships_configure_without_ambiguity() -> None:
    configure_mappers()


@pytest.mark.parametrize("table", TABLES, ids=lambda table: table.name)
def test_primary_keys(table: Table) -> None:
    (column,) = table.primary_key.columns
    if table.name == "audit_logs":
        assert isinstance(column.type, BigInteger)
        assert column.identity is not None
    else:
        assert isinstance(column.type, Uuid)
        assert column.server_default is not None


@pytest.mark.parametrize("table", TABLES, ids=lambda table: table.name)
def test_timestamps_are_timezone_aware(table: Table) -> None:
    for column in table.columns:
        if isinstance(column.type, DateTime):
            assert column.type.timezone, f"{table.name}.{column.name} is not timestamptz"


@pytest.mark.parametrize("table", TABLES, ids=lambda table: table.name)
def test_geometry_columns_use_wgs84_and_have_gist_indexes(table: Table) -> None:
    gist_columns = {
        index.columns[0].name
        for index in table.indexes
        if index.dialect_options["postgresql"]["using"] == "gist"
    }
    for column in table.columns:
        if isinstance(column.type, Geometry):
            assert column.type.srid == SRID
            assert column.name in gist_columns, f"{table.name}.{column.name} has no GiST index"


@pytest.mark.parametrize("table", TABLES, ids=lambda table: table.name)
def test_foreign_keys_are_indexed(table: Table) -> None:
    leading = {index.columns[0].name for index in table.indexes}
    leading |= {c.columns[0].name for c in table.constraints if c.name and c.name.startswith("uq_")}
    for fk in table.foreign_keys:
        key = (table.name, fk.parent.name)
        if key not in UNINDEXED_FOREIGN_KEYS:
            assert fk.parent.name in leading, f"{table.name}.{fk.parent.name} is not indexed"


@pytest.mark.parametrize("table", TABLES, ids=lambda table: table.name)
def test_foreign_keys_restrict_deletes(table: Table) -> None:
    for fk in table.foreign_keys:
        assert fk.ondelete == "RESTRICT", f"{table.name}.{fk.parent.name}"


@pytest.mark.parametrize("table", TABLES, ids=lambda table: table.name)
def test_enum_columns_have_check_constraints(table: Table) -> None:
    for column in table.columns:
        if isinstance(column.type, Enum):
            assert not column.type.native_enum
            assert column.type.create_constraint, f"{table.name}.{column.name}"


def _check_names(table: str) -> set[str]:
    return {
        str(constraint.name)
        for constraint in Base.metadata.tables[table].constraints
        if isinstance(constraint, CheckConstraint)
    }


def test_key_business_rules_are_database_constraints() -> None:
    assert "ck_planned_works_planned_end_after_start" in _check_names("planned_works")
    assert "ck_action_plans_approved_by_a_person" in _check_names("action_plans")
    assert "ck_action_plans_exactly_one_subject" in _check_names("action_plans")
    assert "ck_verifications_decision_has_verifier" in _check_names("verifications")
    assert "ck_evidence_exactly_one_subject" in _check_names("evidence")
    assert "ck_approvals_negative_decision_has_comments" in _check_names("approvals")
    assert "ck_infrastructure_assets_geometry_type" in _check_names("infrastructure_assets")


@pytest.mark.parametrize(
    ("table", "columns"),
    [
        ("departments", {"code", "name"}),
        ("roles", {"code", "name"}),
        ("users", {"email", "employee_id"}),
        ("infrastructure_assets", {"asset_code"}),
        ("incidents", {"incident_number"}),
        ("planned_works", {"work_number"}),
        ("action_plans", {"plan_number"}),
    ],
)
def test_unique_columns(table: str, columns: set[str]) -> None:
    unique = {column.name for column in Base.metadata.tables[table].columns if column.unique}
    assert columns <= unique


@pytest.mark.parametrize(
    ("table", "column", "default"),
    [
        ("incidents", "status", "REPORTED"),
        ("planned_works", "status", "PENDING"),
        ("verifications", "verification_status", "PENDING"),
        ("action_plans", "status", "PENDING_APPROVAL"),
        ("approvals", "decision", "PENDING"),
        ("tasks", "status", "ASSIGNED"),
        ("infrastructure_assets", "verification_status", "UNVERIFIED"),
        ("infrastructure_assets", "data_reliability", "UNKNOWN"),
    ],
)
def test_nothing_starts_verified_or_approved(table: str, column: str, default: str) -> None:
    server_default = Base.metadata.tables[table].columns[column].server_default
    assert server_default is not None
    assert server_default.arg == default  # type: ignore[attr-defined]


def test_users_store_only_a_password_hash() -> None:
    columns = set(Base.metadata.tables["users"].columns.keys())
    assert {name for name in columns if "password" in name or "secret" in name} == {"password_hash"}
