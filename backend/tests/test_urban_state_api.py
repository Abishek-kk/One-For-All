"""Urban state, dependency graph and potential-impact endpoints without a database: routes
exist and need authentication. Data and access rules are tested against PostGIS in
tests/integration/test_urban_state.py."""

import uuid

import pytest
from fastapi.testclient import TestClient

PATHS = [
    "/api/v1/urban-state/overview",
    "/api/v1/urban-state/entities",
    f"/api/v1/dependency-graph/{uuid.uuid4()}",
    f"/api/v1/incidents/{uuid.uuid4()}/potential-impacts",
]


@pytest.mark.parametrize("path", PATHS)
def test_requires_authentication(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


def test_documented_in_openapi(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    for path in (
        "/api/v1/urban-state/overview",
        "/api/v1/urban-state/entities",
        "/api/v1/dependency-graph/{entity_id}",
        "/api/v1/incidents/{incident_id}/potential-impacts",
    ):
        assert "get" in paths[path]
