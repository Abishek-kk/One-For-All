"""Incident and planned-work APIs without a database: validation, auth gates, status rules.
Firebase is mocked; flows that need PostgreSQL are in tests/integration/test_reports.py."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.auth.dependencies import get_current_user
from app.core.exceptions import ConflictError, PermissionDeniedError
from app.db.session import get_db
from app.models.enums import (
    CoordinationRequirement,
    IncidentSituation,
    IncidentStatus,
    PlannedWorkStatus,
    RoleCode,
    Severity,
)
from app.schemas.reports import IncidentSubmit, PlannedWorkSubmit
from app.services import incident_service, planned_work_service, reports
from tests.auth_helpers import make_user

START = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)


def incident_body(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "title": "Burst main on MG Road",
        "description": "Water gushing onto the carriageway.",
        "incident_type": "water-pipeline-leakage",
        "department": "Water Management",
        "severity": "critical",
        "situation": "escalating",
        "latitude": 13.0827,
        "longitude": 80.2707,
        "location_description": "MG Road near bus stop",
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
        "planned_start": START.isoformat(),
        "planned_end": (START + timedelta(hours=6)).isoformat(),
        "coordination_requirements": ["road_closure", "traffic_diversion", "road_closure"],
    }
    body.update(overrides)
    return body


# ------------------------------------------------------------------------- validation


def test_incident_accepts_the_mobile_app_values() -> None:
    data = IncidentSubmit.model_validate(incident_body())
    assert data.incident_type == "WATER_PIPELINE_LEAKAGE"
    assert data.severity is Severity.CRITICAL
    assert data.situation is IncidentSituation.ESCALATING
    assert data.department == "Water Management"
    assert (data.latitude, data.longitude) == (13.0827, 80.2707)


@pytest.mark.parametrize(
    "coordinates",
    [
        {"latitude": 91, "longitude": 80},
        {"latitude": -90.5, "longitude": 80},
        {"latitude": 13, "longitude": 180.01},
        {"latitude": 13, "longitude": -181},
        {"latitude": 0, "longitude": 0},
        {"latitude": "NaN", "longitude": 80},
        {"latitude": "north", "longitude": 80},
        {"latitude": None, "longitude": 80},
    ],
)
def test_incident_rejects_invalid_coordinates(coordinates: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        IncidentSubmit.model_validate(incident_body(**coordinates))


def test_incident_requires_coordinates() -> None:
    body = incident_body()
    del body["latitude"]
    with pytest.raises(ValidationError):
        IncidentSubmit.model_validate(body)


def test_client_cannot_set_reporter_status_or_number() -> None:
    for field, value in [
        ("reported_by", str(uuid.uuid4())),
        ("status", "VERIFIED"),
        ("incident_number", "INC-000001"),
        ("role", "CENTRAL_ADMIN"),
    ]:
        with pytest.raises(ValidationError, match="Extra inputs"):
            IncidentSubmit.model_validate(incident_body(**{field: value}))


def test_exactly_one_department_reference() -> None:
    body = incident_body(department_id=str(uuid.uuid4()))
    with pytest.raises(ValidationError, match="exactly one"):
        IncidentSubmit.model_validate(body)
    body = incident_body()
    del body["department"]
    with pytest.raises(ValidationError, match="exactly one"):
        IncidentSubmit.model_validate(body)


def test_evidence_reference_validation() -> None:
    photo = {"file_url": "https://files.example/p1.jpg", "file_type": "IMAGE/JPEG", "file_size": 1}
    data = IncidentSubmit.model_validate(incident_body(evidence=[photo]))
    assert data.evidence[0].file_type == "image/jpeg"
    for bad in ({**photo, "file_size": 0}, {**photo, "file_type": "jpeg"}):
        with pytest.raises(ValidationError):
            IncidentSubmit.model_validate(incident_body(evidence=[bad]))
    with pytest.raises(ValidationError):
        IncidentSubmit.model_validate(incident_body(evidence=[photo] * 11))


def test_planned_work_valid() -> None:
    data = PlannedWorkSubmit.model_validate(planned_body())
    assert data.work_type == "WATER_VALVE_REPLACEMENT"
    assert data.planned_end == START + timedelta(hours=6)
    assert data.coordination_requirements == [
        CoordinationRequirement.ROAD_CLOSURE,
        CoordinationRequirement.TRAFFIC_DIVERSION,
    ]
    assert data.latitude is None


@pytest.mark.parametrize(
    ("duration", "hours"),
    [("under_1h", 1), ("1_4h", 4), ("4_8h", 8), ("about_1d", 24), ("multi_day", 72)],
)
def test_planned_end_from_app_duration(duration: str, hours: int) -> None:
    body = planned_body(expected_duration=duration)
    del body["planned_end"]
    assert PlannedWorkSubmit.model_validate(body).planned_end == START + timedelta(hours=hours)


@pytest.mark.parametrize(
    "overrides",
    [
        {"planned_end": START.isoformat()},  # equal
        {"planned_end": (START - timedelta(minutes=1)).isoformat()},  # before
        {"planned_start": "2026-12-20T09:00:00"},  # no time zone
        {"planned_end": "2026-12-20T15:00:00"},  # no time zone
        {"planned_end": None},  # neither end nor duration
        {"expected_duration": "1_4h"},  # both end and duration
        {"expected_duration": "fortnight", "planned_end": None},
        {"planned_start": "next tuesday"},
    ],
)
def test_planned_work_rejects_invalid_dates(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        PlannedWorkSubmit.model_validate(planned_body(**overrides))


def test_planned_work_needs_both_coordinates_or_neither() -> None:
    with pytest.raises(ValidationError, match="both latitude and longitude"):
        PlannedWorkSubmit.model_validate(planned_body(latitude=13.08))
    data = PlannedWorkSubmit.model_validate(planned_body(latitude=13.08, longitude=80.27))
    assert (data.latitude, data.longitude) == (13.08, 80.27)


# ------------------------------------------------------------------------ status rules


def test_incident_transitions() -> None:
    allowed = incident_service.TRANSITIONS
    assert IncidentStatus.VERIFIED in allowed[IncidentStatus.REPORTED]
    assert IncidentStatus.CLOSED not in allowed[IncidentStatus.REPORTED]
    assert allowed[IncidentStatus.CLOSED] == frozenset()
    assert set(allowed) == set(IncidentStatus)
    with pytest.raises(ConflictError):
        reports.ensure_transition(allowed, IncidentStatus.REPORTED, IncidentStatus.RESOLVED)
    with pytest.raises(ConflictError):
        reports.ensure_transition(allowed, IncidentStatus.REPORTED, IncidentStatus.REPORTED)


def test_planned_work_transitions() -> None:
    allowed = planned_work_service.TRANSITIONS
    assert PlannedWorkStatus.APPROVED in allowed[PlannedWorkStatus.PENDING]
    assert PlannedWorkStatus.COMPLETED not in allowed[PlannedWorkStatus.APPROVED]
    assert set(allowed) == set(PlannedWorkStatus)
    for terminal in (PlannedWorkStatus.REJECTED, PlannedWorkStatus.COMPLETED):
        assert allowed[terminal] == frozenset()


def test_nobody_changes_status_of_own_submission() -> None:
    admin = make_user(RoleCode.DEPARTMENT_ADMIN)
    with pytest.raises(PermissionDeniedError) as caught:
        reports.ensure_not_own_submission(admin, admin.user_id)
    assert caught.value.code == "own_submission"
    reports.ensure_not_own_submission(admin, uuid.uuid4())
    reports.ensure_not_own_submission(admin, None)


# ------------------------------------------------------------------- endpoint gates

ROUTES = [
    ("POST", "/api/v1/incidents"),
    ("GET", "/api/v1/incidents"),
    ("GET", f"/api/v1/incidents/{uuid.uuid4()}"),
    ("PATCH", f"/api/v1/incidents/{uuid.uuid4()}/status"),
    ("POST", "/api/v1/planned-works"),
    ("GET", "/api/v1/planned-works"),
    ("GET", f"/api/v1/planned-works/{uuid.uuid4()}"),
    ("PATCH", f"/api/v1/planned-works/{uuid.uuid4()}/status"),
]


@pytest.mark.parametrize(("method", "path"), ROUTES)
def test_every_route_requires_a_token(client: TestClient, method: str, path: str) -> None:
    response = client.request(method, path, json={})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


def _as(app: FastAPI, role: RoleCode) -> TestClient:
    user = make_user(role)
    app.dependency_overrides[get_current_user] = lambda: user
    # Validation and permission checks happen before the session is used.
    app.dependency_overrides[get_db] = lambda: None
    return TestClient(app)


@pytest.mark.parametrize("role", [RoleCode.DEPARTMENT_ADMIN, RoleCode.CENTRAL_ADMIN])
def test_admins_do_not_submit(app: FastAPI, role: RoleCode) -> None:
    client = _as(app, role)
    assert client.post("/api/v1/incidents", json=incident_body()).status_code == 403
    assert client.post("/api/v1/planned-works", json=planned_body()).status_code == 403


def test_field_worker_cannot_change_status(app: FastAPI) -> None:
    client = _as(app, RoleCode.FIELD_WORKER)
    for path in (
        f"/api/v1/incidents/{uuid.uuid4()}/status",
        f"/api/v1/planned-works/{uuid.uuid4()}/status",
    ):
        response = client.patch(path, json={"status": "APPROVED"})
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "forbidden"


def test_invalid_submission_is_422_without_echoing_input(app: FastAPI) -> None:
    client = _as(app, RoleCode.FIELD_WORKER)
    response = client.post("/api/v1/incidents", json=incident_body(latitude=123.456))
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert ["body", "latitude"] in [detail["loc"] for detail in error["details"]]
    assert "123.456" not in response.text

    bad_dates = planned_body(planned_end=(START - timedelta(hours=1)).isoformat())
    response = client.post("/api/v1/planned-works", json=bad_dates)
    assert response.status_code == 422
    assert "later than planned_start" in response.text


def test_invalid_status_value_is_422(app: FastAPI) -> None:
    client = _as(app, RoleCode.DEPARTMENT_ADMIN)
    response = client.patch(f"/api/v1/incidents/{uuid.uuid4()}/status", json={"status": "DONE"})
    assert response.status_code == 422


# ------------------------------------------------------------------ response shapes


def test_orm_objects_serialize_to_api_responses() -> None:
    from app.models import Department, Evidence, Incident, PlannedWork
    from app.schemas.reports import IncidentOut, Page, PlannedWorkOut
    from app.services.reports import gps_point

    now = datetime(2026, 12, 17, 8, 30, tzinfo=UTC)
    water = Department(id=uuid.uuid4(), code="WATER", name="Water Management")
    point = gps_point(13.0827, 80.2707)
    photo = Evidence(
        id=uuid.uuid4(),
        file_url="https://files.example/1.jpg",
        file_type="image/jpeg",
        file_size=1000,
        captured_at=None,
        uploaded_at=now,
    )
    incident = Incident(
        id=uuid.uuid4(),
        incident_number="INC-000042",
        title="t",
        description="d",
        incident_type="WATER_PIPELINE_LEAKAGE",
        department_id=water.id,
        department=water,
        reported_by=uuid.uuid4(),
        status=IncidentStatus.REPORTED,
        severity=Severity.HIGH,
        priority="MEDIUM",
        location=point,
        reported_at=now,
        updated_at=now,
        evidence=[photo],
    )
    body = IncidentOut.model_validate(incident).model_dump(mode="json")
    assert (body["latitude"], body["longitude"]) == (13.0827, 80.2707)
    assert body["location"] == {"type": "Point", "coordinates": [80.2707, 13.0827]}
    assert body["department"] == {"id": str(water.id), "code": "WATER", "name": "Water Management"}
    assert body["evidence"][0]["file_size"] == 1000
    assert body["status"] == "REPORTED"

    work = PlannedWork(
        id=uuid.uuid4(),
        work_number="PW-000007",
        title="t",
        description="d",
        department_id=water.id,
        department=water,
        submitted_by=uuid.uuid4(),
        work_type="WATER_VALVE_REPLACEMENT",
        location=None,
        location_description="Anna Salai",
        planned_start=START,
        planned_end=START + timedelta(hours=4),
        coordination_requirements=[],
        status=PlannedWorkStatus.PENDING,
        created_at=now,
        updated_at=now,
        evidence=[],
    )
    page = Page[PlannedWorkOut](
        items=[PlannedWorkOut.model_validate(work)], total=1, limit=50, offset=0
    ).model_dump(mode="json")
    assert page["items"][0]["latitude"] is None
    assert page["items"][0]["status"] == "PENDING"
    assert page["total"] == 1
