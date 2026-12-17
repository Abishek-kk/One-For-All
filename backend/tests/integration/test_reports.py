"""Incident and planned-work APIs against a real PostgreSQL + PostGIS database.
Firebase is MOCKED (FakeTokenVerifier); everything else is the real app and database."""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from geoalchemy2.shape import to_shape
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.firebase import VerifiedToken
from app.core.config import Settings
from app.db.session import get_db
from app.main import create_app
from app.models import AuditLog, Department, Evidence, Incident, PlannedWork, Role, User
from app.models.enums import DepartmentCode, EntityType, RoleCode
from tests.auth_helpers import FakeTokenVerifier

pytestmark = pytest.mark.integration

START = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)


@pytest.fixture
def people(session: Session) -> dict[str, User]:
    departments = {d.code: d for d in session.scalars(select(Department))}
    roles = {r.code: r for r in session.scalars(select(Role))}
    water, power = departments[DepartmentCode.WATER], departments[DepartmentCode.ELECTRICITY]
    specs = {
        "worker": ("WM-30001", RoleCode.FIELD_WORKER, water),
        "colleague": ("WM-30002", RoleCode.FIELD_WORKER, water),
        "water_admin": ("WM-30003", RoleCode.DEPARTMENT_ADMIN, water),
        "power_admin": ("EL-30004", RoleCode.DEPARTMENT_ADMIN, power),
        "central": ("CA-30005", RoleCode.CENTRAL_ADMIN, None),
    }
    users = {}
    for key, (employee_id, role, department) in specs.items():
        users[key] = User(
            employee_id=employee_id,
            full_name=key.title(),
            email=f"{key}.p5@city.gov.in",
            role=roles[role],
            department=department,
            firebase_uid=f"uid-{key}",
        )
        session.add(users[key])
    session.flush()
    return users


@pytest.fixture
def api(session: Session, db_settings: Settings, people: dict[str, User]) -> Iterator[TestClient]:
    app = create_app(db_settings)
    app.state.token_verifier = FakeTokenVerifier(
        {key: VerifiedToken(uid=f"uid-{key}", email=None, email_verified=False) for key in people}
    )
    app.dependency_overrides[get_db] = lambda: session
    with TestClient(app) as client:
        yield client


def call(api: TestClient, who: str, method: str, path: str, **kwargs: object):  # noqa: ANN201
    return api.request(
        method, f"/api/v1{path}", headers={"Authorization": f"Bearer {who}"}, **kwargs
    )


def incident_body(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "title": "Burst main on MG Road",
        "description": "Water gushing onto the carriageway.",
        "incident_type": "water-pipeline-leakage",
        "department": "Water Management",
        "severity": "high",
        "latitude": 13.0827,
        "longitude": 80.2707,
        "location_accuracy_m": 8.5,
        "location_description": "MG Road near bus stop",
        "evidence": [
            {
                "file_url": "https://files.example/inc/1.jpg",
                "file_type": "image/jpeg",
                "file_size": 254_000,
                "captured_at": "2026-12-17T08:30:00Z",
            }
        ],
    }
    body.update(overrides)
    return body


def planned_body(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "title": "Valve replacement",
        "description": "Replace 300 mm gate valve.",
        "work_type": "water-valve-replacement",
        "department": "WATER",
        "location_description": "Anna Salai junction",
        "latitude": 13.06,
        "longitude": 80.25,
        "planned_start": START.isoformat(),
        "expected_duration": "1_4h",
        "coordination_requirements": ["road_closure"],
    }
    body.update(overrides)
    return body


def audit_rows(session: Session, entity_id: object) -> list[AuditLog]:
    return list(
        session.scalars(
            select(AuditLog)
            .where(AuditLog.entity_id == uuid.UUID(str(entity_id)))
            .order_by(AuditLog.id)
        )
    )


# -------------------------------------------------------------------------- incidents


def test_submit_incident(api: TestClient, session: Session, people: dict[str, User]) -> None:
    response = call(api, "worker", "POST", "/incidents", json=incident_body())
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["incident_number"].startswith("INC-")
    assert body["status"] == "REPORTED"
    assert body["reported_by"] == str(people["worker"].id)
    assert body["department"]["code"] == "WATER"
    assert body["incident_type"] == "WATER_PIPELINE_LEAKAGE"
    assert (body["latitude"], body["longitude"]) == (13.0827, 80.2707)
    assert body["location"] == {"type": "Point", "coordinates": [80.2707, 13.0827]}
    assert body["reported_at"].endswith(("Z", "+00:00"))
    assert len(body["evidence"]) == 1

    incident = session.get(Incident, uuid.UUID(body["id"]))
    assert incident is not None
    assert incident.location.srid == 4326
    assert (to_shape(incident.location).x, to_shape(incident.location).y) == (80.2707, 13.0827)
    evidence = session.scalars(select(Evidence).where(Evidence.incident_id == incident.id)).one()
    assert evidence.uploaded_by == people["worker"].id
    assert evidence.location_accuracy_m == 8.5

    (audit,) = audit_rows(session, incident.id)
    assert audit.action == "INCIDENT_SUBMITTED"
    assert audit.actor_id == people["worker"].id
    assert audit.entity_type == EntityType.INCIDENT
    assert audit.old_values is None
    assert audit.new_values == {"status": "REPORTED", "incident_number": body["incident_number"]}
    assert audit.created_at.tzinfo is not None


def test_submit_incident_by_department_id_for_another_department(
    api: TestClient, people: dict[str, User]
) -> None:
    power = people["power_admin"].department_id
    response = call(
        api,
        "worker",
        "POST",
        "/incidents",
        json=incident_body(department=None, department_id=str(power)),
    )
    assert response.status_code == 201, response.text
    assert response.json()["department"]["code"] == "ELECTRICITY"


def test_unknown_department_is_422(api: TestClient) -> None:
    response = call(api, "worker", "POST", "/incidents", json=incident_body(department="Parks"))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_department"


def test_invalid_coordinates_are_rejected(api: TestClient, session: Session) -> None:
    before = session.scalar(select(func.count()).select_from(Incident))
    for coordinates in ({"latitude": 95}, {"longitude": -200}, {"latitude": 0, "longitude": 0}):
        response = call(api, "worker", "POST", "/incidents", json=incident_body(**coordinates))
        assert response.status_code == 422
    assert session.scalar(select(func.count()).select_from(Incident)) == before


def _submit(api: TestClient, who: str, **overrides: object) -> dict[str, object]:
    response = call(api, who, "POST", "/incidents", json=incident_body(**overrides))
    assert response.status_code == 201, response.text
    return response.json()


def test_incident_visibility(api: TestClient, people: dict[str, User]) -> None:
    mine = _submit(api, "worker")
    theirs = _submit(api, "colleague")
    power = _submit(api, "worker", department="Electricity")

    def listed(who: str) -> set[str]:
        response = call(api, who, "GET", "/incidents", params={"limit": 200})
        assert response.status_code == 200
        return {item["id"] for item in response.json()["items"]}

    created = {mine["id"], theirs["id"], power["id"]}
    assert listed("worker") & created == {mine["id"], power["id"]}
    assert listed("colleague") & created == {theirs["id"]}
    assert listed("water_admin") & created == {mine["id"], theirs["id"]}
    assert listed("power_admin") & created == {power["id"]}
    assert listed("central") & created == created

    # Direct reads follow the same rules (no IDOR).
    assert call(api, "worker", "GET", f"/incidents/{mine['id']}").status_code == 200
    assert call(api, "colleague", "GET", f"/incidents/{mine['id']}").status_code == 403
    assert call(api, "water_admin", "GET", f"/incidents/{power['id']}").status_code == 403
    assert call(api, "power_admin", "GET", f"/incidents/{mine['id']}").status_code == 403
    assert call(api, "central", "GET", f"/incidents/{power['id']}").status_code == 200
    missing = "00000000-0000-4000-8000-00000000dead"
    assert call(api, "central", "GET", f"/incidents/{missing}").status_code == 404


def test_list_filters_and_paging(api: TestClient) -> None:
    for _ in range(3):
        _submit(api, "worker")
    response = call(api, "worker", "GET", "/incidents", params={"limit": 2, "status": "REPORTED"})
    body = response.json()
    assert response.status_code == 200
    assert len(body["items"]) == 2
    assert body["total"] >= 3
    assert all(item["status"] == "REPORTED" for item in body["items"])
    times = [item["reported_at"] for item in body["items"]]
    assert times == sorted(times, reverse=True)


def test_incident_status_workflow(
    api: TestClient, session: Session, people: dict[str, User]
) -> None:
    incident = _submit(api, "worker")
    path = f"/incidents/{incident['id']}/status"

    for status in ("UNDER_REVIEW", "VERIFIED", "IN_PROGRESS", "RESOLVED", "CLOSED"):
        response = call(api, "water_admin", "PATCH", path, json={"status": status, "note": "ok"})
        assert response.status_code == 200, response.text
        assert response.json()["status"] == status
    assert response.json()["resolved_at"] is not None

    changes = [row for row in audit_rows(session, incident["id"]) if row.old_values]
    assert [(row.old_values["status"], row.new_values["status"]) for row in changes] == [  # type: ignore[index]
        ("REPORTED", "UNDER_REVIEW"),
        ("UNDER_REVIEW", "VERIFIED"),
        ("VERIFIED", "IN_PROGRESS"),
        ("IN_PROGRESS", "RESOLVED"),
        ("RESOLVED", "CLOSED"),
    ]
    assert all(row.actor_id == people["water_admin"].id for row in changes)
    assert all(row.action == "INCIDENT_STATUS_CHANGED" for row in changes)

    response = call(api, "water_admin", "PATCH", path, json={"status": "IN_PROGRESS"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "invalid_status_transition"


def test_incident_status_permissions(
    api: TestClient, session: Session, people: dict[str, User]
) -> None:
    incident = _submit(api, "worker")
    path = f"/incidents/{incident['id']}/status"
    verify = {"status": "VERIFIED"}
    assert call(api, "worker", "PATCH", path, json=verify).status_code == 403
    assert call(api, "power_admin", "PATCH", path, json=verify).status_code == 403
    assert call(api, "water_admin", "PATCH", path, json={"status": "CLOSED"}).status_code == 409
    assert call(api, "central", "PATCH", path, json=verify).status_code == 200
    assert len(audit_rows(session, incident["id"])) == 2  # submitted + one change

    # An admin cannot review a report they filed themselves.
    own = Incident(
        title="Admin's own report",
        description="Filed by the admin.",
        incident_type="WATER_PIPELINE_LEAKAGE",
        department_id=people["water_admin"].department_id,
        reported_by=people["water_admin"].id,
        severity="LOW",
        location="SRID=4326;POINT(80.27 13.08)",
    )
    session.add(own)
    session.flush()
    response = call(api, "water_admin", "PATCH", f"/incidents/{own.id}/status", json=verify)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "own_submission"


# ----------------------------------------------------------------------- planned work


def test_submit_planned_work(api: TestClient, session: Session, people: dict[str, User]) -> None:
    response = call(api, "worker", "POST", "/planned-works", json=planned_body())
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["work_number"].startswith("PW-")
    assert body["status"] == "PENDING"
    assert body["submitted_by"] == str(people["worker"].id)
    assert body["planned_end"].startswith("2026-12-20T13:00:00")
    assert body["coordination_requirements"] == ["ROAD_CLOSURE"]
    assert (body["latitude"], body["longitude"]) == (13.06, 80.25)

    (audit,) = audit_rows(session, body["id"])
    assert audit.action == "PLANNED_WORK_SUBMITTED"
    assert audit.entity_type == EntityType.PLANNED_WORK
    assert audit.new_values["status"] == "PENDING"  # type: ignore[index]


def test_planned_work_without_gps(api: TestClient) -> None:
    body = planned_body()
    del body["latitude"], body["longitude"]
    response = call(api, "worker", "POST", "/planned-works", json=body)
    assert response.status_code == 201, response.text
    assert response.json()["latitude"] is None


def test_invalid_planned_dates_are_rejected(api: TestClient, session: Session) -> None:
    before = session.scalar(select(func.count()).select_from(PlannedWork))
    bad = planned_body(expected_duration=None, planned_end=(START - timedelta(hours=2)).isoformat())
    response = call(api, "worker", "POST", "/planned-works", json=bad)
    assert response.status_code == 422
    assert session.scalar(select(func.count()).select_from(PlannedWork)) == before


def test_planned_work_visibility_and_status(
    api: TestClient, session: Session, people: dict[str, User]
) -> None:
    work = call(api, "worker", "POST", "/planned-works", json=planned_body()).json()
    path = f"/planned-works/{work['id']}"

    assert call(api, "worker", "GET", path).status_code == 200
    assert call(api, "colleague", "GET", path).status_code == 403
    assert call(api, "power_admin", "GET", path).status_code == 403
    assert call(api, "water_admin", "GET", path).status_code == 200
    water_list = call(api, "water_admin", "GET", "/planned-works").json()["items"]
    assert work["id"] in {item["id"] for item in water_list}
    power_list = call(api, "power_admin", "GET", "/planned-works").json()["items"]
    assert work["id"] not in {item["id"] for item in power_list}

    approve = {"status": "APPROVED", "note": "Coordinate with traffic police."}
    assert call(api, "worker", "PATCH", f"{path}/status", json=approve).status_code == 403
    assert call(api, "power_admin", "PATCH", f"{path}/status", json=approve).status_code == 403
    response = call(api, "water_admin", "PATCH", f"{path}/status", json=approve)
    assert response.status_code == 200
    assert response.json()["status"] == "APPROVED"
    done = {"status": "COMPLETED"}
    assert call(api, "water_admin", "PATCH", f"{path}/status", json=done).status_code == 409
    for status in ("IN_PROGRESS", "COMPLETED"):
        response = call(api, "central", "PATCH", f"{path}/status", json={"status": status})
        assert response.status_code == 200

    changes = [row for row in audit_rows(session, work["id"]) if row.old_values]
    assert [(row.old_values["status"], row.new_values["status"]) for row in changes] == [  # type: ignore[index]
        ("PENDING", "APPROVED"),
        ("APPROVED", "IN_PROGRESS"),
        ("IN_PROGRESS", "COMPLETED"),
    ]
    assert changes[0].description == "Coordinate with traffic police."
