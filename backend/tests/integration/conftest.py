"""Fixtures for tests against a real PostgreSQL + PostGIS server.

The database URL comes from TEST_DATABASE_URL, or else DATABASE_URL (environment or backend/.env).
When none is set or the server is unreachable, these tests are skipped, so `pytest` still passes
on machines without Docker. Run `pytest --require-db` to make that a failure instead.
"""

import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.db.session import Database
from app.main import create_app


def _unavailable(request: pytest.FixtureRequest, reason: str) -> None:
    if request.config.getoption("--require-db"):
        pytest.fail(reason)
    pytest.skip(reason)


@pytest.fixture(scope="session")
def db_settings(request: pytest.FixtureRequest) -> Settings:
    values: dict[str, object] = {
        "ENVIRONMENT": "test",
        "LOG_LEVEL": "WARNING",
        "DATABASE_CONNECT_TIMEOUT": 3,
    }
    if override := os.environ.get("TEST_DATABASE_URL"):
        values["DATABASE_URL"] = override
    settings = Settings(**values)  # type: ignore[arg-type]
    if settings.DATABASE_URL is None:
        _unavailable(request, "DATABASE_URL is not set; see backend/README.md (Database).")
    return settings


@pytest.fixture(scope="session")
def database(request: pytest.FixtureRequest, db_settings: Settings) -> Iterator[Database]:
    database = Database.from_settings(db_settings)
    try:
        database.ping()
    except SQLAlchemyError as exc:
        database.dispose()
        _unavailable(
            request,
            f"PostgreSQL is not reachable ({type(exc).__name__}). "
            "Start it with `docker compose up -d`.",
        )
    yield database
    database.dispose()


@pytest.fixture
def db_client(database: Database, db_settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(db_settings)) as client:
        yield client
