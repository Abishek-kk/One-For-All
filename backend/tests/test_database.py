"""Database layer tests that need no running PostgreSQL."""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.session import Database, DbSession
from app.main import create_app
from tests.conftest import make_settings

# Nothing listens on port 1, so connecting fails fast with "connection refused".
UNREACHABLE_URL = "postgresql+psycopg://urban_atc_user:not-a-real-pw-789@127.0.0.1:1/urban_atc"


def _client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings), raise_server_exceptions=False) as client:
        yield client


@pytest.fixture
def unreachable_client() -> Iterator[TestClient]:
    yield from _client(make_settings(DATABASE_URL=UNREACHABLE_URL, DATABASE_CONNECT_TIMEOUT=1))


# --------------------------------------------------------------------------- readiness


def test_liveness_health_still_ok_without_database(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_readiness_reports_not_configured(client: TestClient) -> None:
    response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "checks": {"database": "not_configured"}}


def test_readiness_reports_unavailable_database(unreachable_client: TestClient) -> None:
    response = unreachable_client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "checks": {"database": "unavailable"}}
    assert "not-a-real-pw-789" not in response.text
    assert "127.0.0.1" not in response.text


def test_readiness_reports_ready_when_ping_succeeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(Database, "ping", lambda self: None)
    settings = make_settings(DATABASE_URL=UNREACHABLE_URL)

    with TestClient(create_app(settings)) as client:
        response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"database": "ok"}}


def test_app_starts_while_database_is_down(unreachable_client: TestClient) -> None:
    assert unreachable_client.get("/").status_code == 200


# --------------------------------------------------------------- session dependency


def _app_with_db_route(settings: Settings) -> FastAPI:
    app = create_app(settings)

    @app.get("/db-probe")
    def db_probe(session: DbSession) -> dict[str, int]:
        return {"value": session.execute(text("SELECT 1")).scalar_one()}

    return app


def test_session_dependency_without_database_returns_503() -> None:
    with TestClient(_app_with_db_route(make_settings())) as client:
        response = client.get("/db-probe")

    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "database_not_configured",
            "message": "The database is not configured.",
        }
    }


def test_session_dependency_with_database_down_returns_safe_503() -> None:
    settings = make_settings(DATABASE_URL=UNREACHABLE_URL, DATABASE_CONNECT_TIMEOUT=1)
    with TestClient(_app_with_db_route(settings), raise_server_exceptions=False) as client:
        response = client.get("/db-probe")

    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "database_unavailable",
            "message": "The database is temporarily unavailable.",
        }
    }
    assert "not-a-real-pw-789" not in response.text


def test_session_is_closed_after_request(monkeypatch: pytest.MonkeyPatch) -> None:
    closed: list[bool] = []
    original_close = Session.close

    def tracking_close(self: Session) -> None:
        closed.append(True)
        original_close(self)

    monkeypatch.setattr(Session, "close", tracking_close)
    app = create_app(make_settings(DATABASE_URL=UNREACHABLE_URL))

    @app.get("/session-only")
    def session_only(session: DbSession) -> dict[str, bool]:
        return {"active": session.is_active}

    with TestClient(app) as client:
        assert client.get("/session-only").status_code == 200

    assert closed, "the request session was not closed"


def test_operational_error_maps_to_503() -> None:
    app = create_app(make_settings())

    @app.get("/raises-db-error")
    def raises() -> None:
        raise OperationalError("SELECT 1", {}, Exception("password=leaked-secret"))

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/raises-db-error")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "database_unavailable"
    assert "leaked-secret" not in response.text


def test_engine_uses_configured_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    database = Database.from_settings(
        make_settings(DATABASE_URL=UNREACHABLE_URL, DATABASE_POOL_SIZE=3, DATABASE_MAX_OVERFLOW=2)
    )
    try:
        pool = database.engine.pool
        assert pool.size() == 3  # type: ignore[attr-defined]
        assert database.engine.url.drivername == "postgresql+psycopg"
        assert "not-a-real-pw-789" not in repr(database.engine.url)
    finally:
        database.dispose()


# ------------------------------------------------------------------------- settings


def test_database_url_is_optional() -> None:
    assert make_settings().DATABASE_URL is None
    assert make_settings(DATABASE_URL="").DATABASE_URL is None
    assert make_settings(DATABASE_URL="   ").DATABASE_URL is None


def test_plain_postgresql_url_uses_psycopg_driver() -> None:
    settings = make_settings(DATABASE_URL="postgresql://u:p@localhost:5432/urban_atc")

    assert settings.database_url_parts is not None
    assert settings.database_url_parts.drivername == "postgresql+psycopg"


@pytest.mark.parametrize(
    ("url", "message"),
    [
        ("not a url", "not a valid database URL"),
        ("mysql+pymysql://u:secret-pw@localhost/urban_atc", "must start with postgresql+psycopg"),
        ("postgresql+psycopg://u:secret-pw@localhost:5432/", "must include a host and a database"),
    ],
)
def test_invalid_database_url_is_rejected_without_leaking_it(url: str, message: str) -> None:
    with pytest.raises(ValidationError) as error:
        make_settings(DATABASE_URL=url)

    assert message in str(error.value)
    assert "secret-pw" not in str(error.value)


def test_database_password_is_hidden_in_settings_repr() -> None:
    settings = make_settings(DATABASE_URL="postgresql+psycopg://u:secret-pw@localhost/urban_atc")

    assert "secret-pw" not in repr(settings)
    assert "secret-pw" not in str(settings.DATABASE_URL)


def test_production_rejects_example_database_password() -> None:
    with pytest.raises(ValidationError, match="example password"):
        make_settings(
            ENVIRONMENT="production",
            SECRET_KEY="x" * 64,
            DATABASE_URL="postgresql+psycopg://u:change_this_password@db/urban_atc",
        )
