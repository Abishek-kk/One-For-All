import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.main import create_app
from tests.conftest import make_settings


def test_application_starts_and_stops(app: FastAPI) -> None:
    with TestClient(app) as client:
        assert client.get("/").status_code == 200
    assert app.title == "Urban ATC API"
    assert app.version == "1.0.0"


def test_root_returns_app_info(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {
        "name": "Urban ATC API",
        "description": "Adaptive Urban Coordination Controller Backend",
        "version": "1.0.0",
        "status": "ok",
        "docs_url": "/docs",
        "health_url": "/api/v1/health",
    }


def test_health_returns_200(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "name": "Urban ATC API",
        "status": "ok",
        "version": "1.0.0",
        "environment": "test",
    }


def test_api_version_is_reported_consistently(client: TestClient) -> None:
    openapi = client.get("/openapi.json").json()

    assert openapi["info"]["version"] == "1.0.0"
    assert client.get("/").json()["version"] == "1.0.0"
    assert client.get("/api/v1/health").json()["version"] == "1.0.0"
    assert "/api/v1/health" in openapi["paths"]


def test_health_is_only_under_v1_prefix(client: TestClient) -> None:
    assert client.get("/health").status_code == 404
    assert client.get("/api/v2/health").status_code == 404


def test_unknown_route_returns_json_404(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    assert response.json() == {"error": {"code": "not_found", "message": "Not Found"}}


def test_wrong_method_returns_405(client: TestClient) -> None:
    response = client.post("/api/v1/health")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"
    assert "GET" in response.headers["allow"]


def test_unhandled_error_returns_safe_500(settings: Settings) -> None:
    app = create_app(settings)

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("secret internal detail")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/boom")

    assert response.status_code == 500
    assert response.json() == {
        "error": {"code": "internal_error", "message": "An unexpected error occurred."}
    }
    assert "secret internal detail" not in response.text


def test_docs_are_served(client: TestClient) -> None:
    assert client.get("/docs").status_code == 200
    assert client.get("/redoc").status_code == 200


def test_cors_allows_configured_origin_only(client: TestClient) -> None:
    allowed = client.get("/api/v1/health", headers={"Origin": "http://localhost:8081"})
    blocked = client.get("/api/v1/health", headers={"Origin": "https://evil.example"})

    assert allowed.headers["access-control-allow-origin"] == "http://localhost:8081"
    assert "access-control-allow-origin" not in blocked.headers


def test_responses_do_not_expose_secrets() -> None:
    settings = make_settings(
        SECRET_KEY="test-secret-value-123",
        DATABASE_URL="postgresql://user:db-password-456@localhost/urban_atc",
    )
    with TestClient(create_app(settings)) as client:
        bodies = [client.get(path).text for path in ("/", "/api/v1/health", "/openapi.json")]

    for body in bodies:
        assert "test-secret-value-123" not in body
        assert "db-password-456" not in body


def test_cors_origins_parse_from_comma_separated_string() -> None:
    settings = make_settings(CORS_ORIGINS="http://a.test, http://b.test/ ,")
    assert settings.CORS_ORIGINS == ["http://a.test", "http://b.test"]


@pytest.mark.parametrize("environment", ["staging", "production"])
def test_deployed_environment_requires_real_secret_key(environment: str) -> None:
    with pytest.raises(ValidationError, match="SECRET_KEY must be set"):
        make_settings(ENVIRONMENT=environment)


def test_production_rejects_debug() -> None:
    with pytest.raises(ValidationError, match="DEBUG must be false"):
        make_settings(ENVIRONMENT="production", SECRET_KEY="x" * 64, DEBUG=True)
