"""PostgreSQL 16 + PostGIS 3.4 server checks (see tests/integration/conftest.py)."""

import pytest
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db.session import Database
from tests.integration.conftest import alembic_config

pytestmark = pytest.mark.integration


def test_postgresql_accepts_connections(database: Database) -> None:
    with database.engine.connect() as connection:
        version = connection.execute(text("SHOW server_version_num")).scalar_one()

    assert int(version) // 10000 == 16, f"expected PostgreSQL 16, got {version}"


def test_session_executes_select_1(database: Database) -> None:
    with database.session_factory() as session:
        assert session.execute(text("SELECT 1")).scalar_one() == 1


def test_postgis_extension_is_enabled(database: Database) -> None:
    with database.engine.connect() as connection:
        installed = connection.execute(
            text("SELECT extversion FROM pg_extension WHERE extname = 'postgis'")
        ).scalar_one_or_none()

    assert installed is not None


def test_postgis_version_is_3_4(database: Database) -> None:
    with database.engine.connect() as connection:
        version = connection.execute(text("SELECT PostGIS_Version()")).scalar_one()
        full_version = connection.execute(text("SELECT PostGIS_Full_Version()")).scalar_one()

    assert version.startswith("3.4"), version
    assert 'POSTGIS="3.4' in full_version, full_version


def test_postgis_functions_work(database: Database) -> None:
    with database.engine.connect() as connection:
        # Two points ~1.1 km apart on a north-south line at the equator.
        meters = connection.execute(
            text(
                "SELECT ST_Distance("
                "ST_SetSRID(ST_MakePoint(0, 0), 4326)::geography, "
                "ST_SetSRID(ST_MakePoint(0, 0.01), 4326)::geography)"
            )
        ).scalar_one()

    assert 1100 < meters < 1110


def test_migrations_are_at_head(database: Database) -> None:
    head = ScriptDirectory.from_config(alembic_config()).get_current_head()
    with database.engine.connect() as connection:
        current = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()

    assert current == head


def test_connections_use_utc(database: Database) -> None:
    with database.engine.connect() as connection:
        assert connection.execute(text("SHOW timezone")).scalar_one() == "UTC"


def test_readiness_reports_ready(db_client: TestClient) -> None:
    response = db_client.get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"database": "ok"}}
