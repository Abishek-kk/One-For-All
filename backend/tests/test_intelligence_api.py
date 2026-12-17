"""Intelligence endpoints without a database: authentication and role checks."""

import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth.dependencies import get_current_user
from app.db.session import get_db
from app.models.enums import RoleCode
from tests.auth_helpers import make_user

ID = uuid.uuid4()
CALLS = [
    ("POST", f"/api/v1/intelligence/incidents/{ID}/analyze", None),
    ("GET", f"/api/v1/intelligence/incidents/{ID}/analyses", None),
    ("GET", f"/api/v1/intelligence/analyses/{ID}", None),
    ("POST", f"/api/v1/intelligence/analyses/{ID}/review", {"decision": "ACCEPTED"}),
]


@pytest.mark.parametrize(("method", "path", "body"), CALLS)
def test_requires_authentication(client: TestClient, method: str, path: str, body: dict) -> None:
    assert client.request(method, path, json=body).status_code == 401


@pytest.mark.parametrize(("method", "path", "body"), CALLS)
def test_field_workers_are_refused(
    app: FastAPI, client: TestClient, method: str, path: str, body: dict
) -> None:
    app.dependency_overrides[get_current_user] = lambda: make_user(RoleCode.FIELD_WORKER)
    response = client.request(method, path, json=body)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


def test_review_body_is_validated(app: FastAPI, client: TestClient) -> None:
    app.dependency_overrides[get_current_user] = lambda: make_user(RoleCode.CENTRAL_ADMIN)
    app.dependency_overrides[get_db] = lambda: None
    bad = client.post(f"/api/v1/intelligence/analyses/{ID}/review", json={"decision": "MAYBE"})
    assert bad.status_code == 422
