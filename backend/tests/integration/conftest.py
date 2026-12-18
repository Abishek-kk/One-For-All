"""Fixtures for tests against a real PostgreSQL + PostGIS server.

The server comes from TEST_DATABASE_URL, or else DATABASE_URL (environment or backend/.env).
Each run creates a throwaway database `<name>_pytest` on that server, applies the Alembic
migrations to it, and drops it afterwards; the development database is never touched. The
user needs the CREATEDB privilege (the Docker Compose user has it).

Without a reachable server these tests are skipped and reported as NOT EXECUTED in the test
summary. Run `pytest --require-db` to make that a failure instead.
"""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import Session

from alembic import command
from app.core.config import Settings
from app.db.session import Database
from app.main import create_app

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _unavailable(request: pytest.FixtureRequest, reason: str) -> None:
    reason = f"NOT EXECUTED: {reason}"
    if request.config.getoption("--require-db"):
        pytest.fail(reason)
    pytest.skip(reason)


def alembic_config(connection: object | None = None) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    config.attributes["configure_logger"] = False
    if connection is not None:
        config.attributes["connection"] = connection
    return config


@pytest.fixture(scope="session")
def server_url(request: pytest.FixtureRequest) -> URL:
    values: dict[str, object] = {"ENVIRONMENT": "test", "LOG_LEVEL": "WARNING"}
    if override := os.environ.get("TEST_DATABASE_URL"):
        values["DATABASE_URL"] = override
    url = Settings(**values).database_url_parts  # type: ignore[arg-type]
    if url is None:
        _unavailable(request, "DATABASE_URL is not set; see backend/README.md (Database).")
    assert url is not None
    return url


@pytest.fixture(scope="session")
def test_database_url(request: pytest.FixtureRequest, server_url: URL) -> Iterator[URL]:
    test_url = server_url.set(database=f"{server_url.database}_pytest")
    admin = create_engine(
        server_url.set(database="postgres"),
        isolation_level="AUTOCOMMIT",
        connect_args={"connect_timeout": 3},
    )
    name = admin.dialect.identifier_preparer.quote(str(test_url.database))
    try:
        with admin.connect() as connection:
            connection.execute(text(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))
            connection.execute(text(f"CREATE DATABASE {name}"))
    except OperationalError as exc:
        admin.dispose()
        _unavailable(
            request,
            f"PostgreSQL is not reachable ({type(exc).__name__}). "
            "Start it with `docker compose up -d`.",
        )
    except ProgrammingError:
        admin.dispose()
        pytest.fail("The database user needs the CREATEDB privilege to create the test database.")

    yield test_url

    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))
    admin.dispose()


@pytest.fixture(scope="session")
def db_settings(test_database_url: URL) -> Settings:
    return Settings(
        ENVIRONMENT="test",
        LOG_LEVEL="WARNING",
        DATABASE_CONNECT_TIMEOUT=3,
        # Fixtures use real-world coordinates; City Blueprint rules are tested explicitly.
        CITY_BLUEPRINT_ENFORCE_BOUNDARY=False,
        DATABASE_URL=test_database_url.render_as_string(hide_password=False),  # type: ignore[arg-type]
    )


@pytest.fixture(scope="session")
def database(db_settings: Settings) -> Iterator[Database]:
    """The test database, migrated to head with the project's real Alembic migrations."""
    database = Database.from_settings(db_settings)
    with database.engine.begin() as connection:
        command.upgrade(alembic_config(connection), "head")
    yield database
    database.dispose()


@pytest.fixture
def session(database: Database) -> Iterator[Session]:
    """A session whose work is rolled back after the test. Commits inside the test become
    savepoints, so constraint violations can be asserted and the session keeps working."""
    connection = database.engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def db_client(database: Database, db_settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(db_settings)) as client:
        yield client
