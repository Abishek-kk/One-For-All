"""City Blueprint incident locations against a real PostgreSQL + PostGIS database: the
selected point and its blueprint association are stored, read back the same way by the
workers' and administrators' APIs, and points outside the city are refused.
Firebase is MOCKED (FakeTokenVerifier)."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from geoalchemy2.shape import to_shape
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.firebase import VerifiedToken
from app.core.config import Settings
from app.db.session import get_db
from app.main import create_app
from app.models import Department, Incident, Role, User
from app.models.enums import DepartmentCode, RoleCode
from tests.auth_helpers import FakeTokenVerifier

pytestmark = pytest.mark.integration

INSIDE = {"latitude": 13.4380, "longitude": 81.2592}  # Riverside Boulevard, CBD


@pytest.fixture
def people(session: Session) -> dict[str, User]:
    departments = {d.code: d for d in session.scalars(select(Department))}
    roles = {r.code: r for r in session.scalars(select(Role))}
    water = departments[DepartmentCode.WATER]
    specs = {
        "worker": ("WM-40001", RoleCode.FIELD_WORKER, water),
        "central": ("CA-40002", RoleCode.CENTRAL_ADMIN, None),
    }
    users = {}
    for key, (employee_id, role, department) in specs.items():
        users[key] = User(
            employee_id=employee_id,
            full_name=key.title(),
            email=f"{key}.cbp@city.gov.in",
            role=roles[role],
            department=department,
            firebase_uid=f"uid-cbp-{key}",
        )
        session.add(users[key])
    session.flush()
    return users


@pytest.fixture
def api(session: Session, db_settings: Settings, people: dict[str, User]) -> Iterator[TestClient]:
    settings = db_settings.model_copy(update={"CITY_BLUEPRINT_ENFORCE_BOUNDARY": True})
    app = create_app(settings)
    app.state.token_verifier = FakeTokenVerifier(
        {
            key: VerifiedToken(uid=f"uid-cbp-{key}", email=None, email_verified=False)
            for key in people
        }
    )
    app.dependency_overrides[get_db] = lambda: session
    with TestClient(app) as client:
        yield client


def call(api: TestClient, who: str, method: str, path: str, **kwargs: object):  # noqa: ANN201
    return api.request(
        method, f"/api/v1{path}", headers={"Authorization": f"Bearer {who}"}, **kwargs
    )


def body(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "title": "Burst main on Riverside Boulevard",
        "description": "Water gushing onto the carriageway.",
        "incident_type": "water-pipeline-burst",
        "department": "Water Management",
        "severity": "critical",
        "selected_feature_id": "WP-0100",
        **INSIDE,
    }
    data.update(overrides)
    return data


def test_incident_is_stored_with_its_city_location(api: TestClient, session: Session) -> None:
    response = call(api, "worker", "POST", "/incidents", json=body())
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["location"]["coordinates"] == [INSIDE["longitude"], INSIDE["latitude"]]
    assert created["location_source"] == "CITY_BLUEPRINT"
    assert created["city_district_id"] == "DIST-CBD"
    assert created["city_feature_ids"][0] == "WP-0100"

    row = session.get(Incident, created["id"])
    assert row is not None
    point = to_shape(row.location)
    assert (point.x, point.y) == (INSIDE["longitude"], INSIDE["latitude"])
    assert "RD-0122" in row.city_feature_ids
    assert row.city_reference["district_name"] == "Central Business District"

    # The administrator sees the same location and references.
    admin_view = call(api, "central", "GET", f"/incidents/{created['id']}").json()
    assert admin_view["location"] == created["location"]
    assert admin_view["city_feature_ids"] == created["city_feature_ids"]

    context = call(api, "central", "GET", f"/blueprint/incidents/{created['id']}/context")
    assert context.status_code == 200, context.text
    ctx = context.json()
    assert ctx["stored_reference"]["district_id"] == "DIST-CBD"
    assert any(link["via"].startswith("WP-0100.") for link in ctx["context"]["linked_features"])


def test_location_outside_the_city_is_not_stored(api: TestClient, session: Session) -> None:
    before = session.scalar(select(func.count()).select_from(Incident))
    response = call(
        api, "worker", "POST", "/incidents", json=body(latitude=13.0827, longitude=80.2707)
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "location_outside_city"
    assert session.scalar(select(func.count()).select_from(Incident)) == before
