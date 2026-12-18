"""Migration checks without a database: render the SQL offline (alembic --sql) and compare it
with the models. The same migrations are executed against PostgreSQL in tests/integration."""

import io
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from geoalchemy2 import Geometry

from alembic import command
from app.db.base import Base

BACKEND_DIR = Path(__file__).resolve().parents[1]
OFFLINE_URL = "postgresql+psycopg://offline:offline@localhost:5432/urban_atc"


def _config(buffer: io.StringIO) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"), output_buffer=buffer)
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    config.attributes["database_url"] = OFFLINE_URL
    config.attributes["configure_logger"] = False
    return config


@pytest.fixture(scope="module")
def upgrade_sql() -> str:
    buffer = io.StringIO()
    command.upgrade(_config(buffer), "head", sql=True)
    return buffer.getvalue()


@pytest.fixture(scope="module")
def downgrade_sql() -> str:
    buffer = io.StringIO()
    head = ScriptDirectory.from_config(_config(buffer)).get_current_head()
    command.downgrade(_config(buffer), f"{head}:base", sql=True)
    return buffer.getvalue()


def test_single_linear_history() -> None:
    script = ScriptDirectory.from_config(_config(io.StringIO()))
    assert len(script.get_heads()) == 1
    revisions = [rev.revision for rev in script.walk_revisions()]
    assert revisions == [
        "20261218_0016",
        "20261218_0015",
        "20261218_0014",
        "20261218_0013",
        "20261218_0012",
        "20261218_0011",
        "20261217_0010",
        "20261217_0009",
        "20261217_0008",
        "20261217_0007",
        "20261217_0006",
        "20261217_0005",
        "20261217_0004",
        "20261217_0003",
        "20261217_0002",
        "20261217_0001",
    ]


def test_upgrade_creates_every_table(upgrade_sql: str) -> None:
    for table in Base.metadata.tables:
        assert f"CREATE TABLE {table} (" in upgrade_sql, table


def test_upgrade_creates_every_index(upgrade_sql: str) -> None:
    for table in Base.metadata.tables.values():
        for index in table.indexes:
            kind = "UNIQUE INDEX" if index.unique else "INDEX"
            assert f"CREATE {kind} {index.name} " in upgrade_sql, index.name


def test_upgrade_creates_every_named_constraint(upgrade_sql: str) -> None:
    for table in Base.metadata.tables.values():
        for constraint in table.constraints:
            assert f"CONSTRAINT {constraint.name} " in upgrade_sql, constraint.name


def test_every_geometry_column_gets_a_gist_index(upgrade_sql: str) -> None:
    geometry_columns = [
        (table.name, column.name)
        for table in Base.metadata.tables.values()
        for column in table.columns
        if isinstance(column.type, Geometry)
    ]
    for table, column in geometry_columns:
        assert f"ON {table} USING gist ({column});" in upgrade_sql, f"{table}.{column}"
    assert upgrade_sql.count("USING gist") == len(geometry_columns) == 9


def test_sequences_exist_before_tables_use_them(upgrade_sql: str) -> None:
    for sequence, table in [
        ("incident_number_seq", "incidents"),
        ("planned_work_number_seq", "planned_works"),
        ("action_plan_number_seq", "action_plans"),
    ]:
        assert upgrade_sql.index(f"CREATE SEQUENCE {sequence}") < upgrade_sql.index(
            f"CREATE TABLE {table} ("
        )


def test_audit_log_is_protected_by_triggers(upgrade_sql: str) -> None:
    assert "BEFORE UPDATE OR DELETE ON audit_logs" in upgrade_sql
    assert "BEFORE TRUNCATE ON audit_logs" in upgrade_sql


def test_reference_data_is_seeded(upgrade_sql: str) -> None:
    for code in ("WATER", "ROADS_TRAFFIC", "ELECTRICITY", "WASTE_MANAGEMENT"):
        assert f"VALUES ('{code}'," in upgrade_sql
    for code in ("FIELD_WORKER", "DEPARTMENT_ADMIN", "CENTRAL_ADMIN"):
        assert f"VALUES ('{code}'," in upgrade_sql


def test_boolean_defaults_are_postgres_booleans(upgrade_sql: str) -> None:
    assert "BOOLEAN DEFAULT true NOT NULL" in upgrade_sql
    assert "BOOLEAN DEFAULT false NOT NULL" in upgrade_sql
    assert "BOOLEAN DEFAULT 1" not in upgrade_sql


def test_downgrade_removes_everything(downgrade_sql: str) -> None:
    for table in Base.metadata.tables:
        assert f"DROP TABLE {table};" in downgrade_sql, table
    for sequence in ("incident_number_seq", "planned_work_number_seq", "action_plan_number_seq"):
        assert f"DROP SEQUENCE {sequence};" in downgrade_sql
    assert "DROP FUNCTION IF EXISTS audit_logs_reject_change()" in downgrade_sql
    assert "DROP EXTENSION IF EXISTS postgis" in downgrade_sql
