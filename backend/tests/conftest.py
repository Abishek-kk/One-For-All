from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--require-db",
        action="store_true",
        help="Fail, instead of skip, integration tests when PostgreSQL is not reachable.",
    )


def make_settings(**overrides: object) -> Settings:
    """Settings for tests. Ignores any local .env file so results never depend on it, and
    starts with no database unless a test asks for one."""
    values: dict[str, object] = {
        "ENVIRONMENT": "test",
        "LOG_LEVEL": "WARNING",
        "DATABASE_URL": None,
        # Most fixtures use real-world coordinates (Chennai, Coimbatore) from before the City
        # Blueprint; tests of the blueprint's location rules switch this on explicitly.
        "CITY_BLUEPRINT_ENFORCE_BOUNDARY": False,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[call-arg]


@pytest.fixture
def settings() -> Settings:
    return make_settings(CORS_ORIGINS="http://localhost:8081")


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    # The context manager runs the startup and shutdown lifespan.
    with TestClient(app) as test_client:
        yield test_client
