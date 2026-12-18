"""Automatic analysis after submission, the analysis state shown in the mobile app, and the
recent-analyses list. No database: services are faked or monkeypatched. The SQL itself is
covered by tests/integration/test_intelligence.py."""

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import BackgroundTasks, FastAPI
from fastapi.testclient import TestClient

from app.api.v1.endpoints import incidents as incidents_endpoint
from app.api.v1.endpoints import intelligence as intelligence_endpoint
from app.auth.dependencies import get_current_user
from app.db.session import get_db
from app.intelligence import service
from app.models import AuditLog
from app.models.enums import DepartmentCode, ImpactStatus, RoleCode
from tests.auth_helpers import ELECTRICITY_ID, WATER_ID, make_user

NOW = datetime(2026, 12, 17, 10, 0, tzinfo=UTC)
INCIDENT_ID = uuid.uuid4()


def fake_incident(department_id: uuid.UUID = WATER_ID, **overrides: Any) -> SimpleNamespace:
    values: dict[str, Any] = {
        "id": INCIDENT_ID,
        "incident_number": "INC-000042",
        "title": "Water main burst near bus stand",
        "description": "Water is flooding the road next to the transformer.",
        "incident_type": "WATER_PIPELINE_LEAKAGE",
        "department_id": department_id,
        "department": SimpleNamespace(
            id=department_id, code=DepartmentCode.WATER, name="Water Management"
        ),
        "reported_by": uuid.uuid4(),
        "status": "REPORTED",
        "severity": "HIGH",
        "priority": "MEDIUM",
        "situation": "ONGOING",
        "location": {"type": "Point", "coordinates": [76.9558, 11.0168]},
        "location_description": "Gandhipuram bus stand",
        "geometry": None,
        "reported_at": NOW,
        "updated_at": NOW,
        "resolved_at": None,
        "evidence": [],
    }
    values.update(overrides)
    return SimpleNamespace(**values)


# ------------------------------------------------------------------------- derive_state


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        (
            {"has_visible": True, "any_analysis": True, "last_action": service.SCHEDULED},
            "COMPLETED",
        ),
        (
            {"has_visible": False, "any_analysis": False, "last_action": service.SCHEDULED},
            "PENDING",
        ),
        ({"has_visible": False, "any_analysis": False, "last_action": service.FAILED}, "FAILED"),
        (
            {"has_visible": False, "any_analysis": True, "last_action": service.ANALYZED},
            "RESTRICTED",
        ),
        ({"has_visible": False, "any_analysis": False, "last_action": None}, "NOT_ANALYSED"),
    ],
)
def test_derive_state(kwargs: dict[str, Any], expected: str) -> None:
    state, message = service.derive_state(last_at=NOW - timedelta(seconds=20), now=NOW, **kwargs)
    assert state == expected
    assert message


def test_pending_too_long_is_reported_as_failed() -> None:
    state, message = service.derive_state(
        has_visible=False,
        any_analysis=False,
        last_action=service.SCHEDULED,
        last_at=NOW - service.PENDING_TIMEOUT - timedelta(seconds=1),
        now=NOW,
    )
    assert state == "FAILED"
    assert "did not finish" in message


# ---------------------------------------------------------------------- automatic runs


def test_department_viewer_sees_what_the_incident_department_sees() -> None:
    viewer = service.department_viewer(fake_incident(ELECTRICITY_ID))
    assert viewer.role is RoleCode.DEPARTMENT_ADMIN
    assert viewer.department_id == ELECTRICITY_ID
    assert service.visibility_of(viewer) == f"DEPARTMENT:{ELECTRICITY_ID}"
    assert viewer.user_id == service.AUTOMATED_ANALYSIS_ID


class FakeSession:
    def __init__(self, log: list["FakeSession"], fail_commit: bool = False) -> None:
        self.added: list[Any] = []
        self.commits = 0
        self.fail_commit = fail_commit
        log.append(self)

    def __enter__(self) -> "FakeSession":
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def add(self, item: Any) -> None:
        self.added.append(item)

    def commit(self) -> None:
        if self.fail_commit:
            raise RuntimeError("database down")
        self.commits += 1

    def rollback(self) -> None:
        pass


def test_run_scheduled_analyses_as_the_incident_department(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sessions: list[FakeSession] = []
    calls: list[dict[str, Any]] = []
    incident = fake_incident(ELECTRICITY_ID)
    monkeypatch.setattr(service.incident_service, "load", lambda session, incident_id: incident)

    def fake_run(session: Any, viewer: Any, row: Any, **kwargs: Any) -> str:
        calls.append({"viewer": viewer, "incident": row, **kwargs})
        return "stored-row"

    monkeypatch.setattr(service, "_run", fake_run)
    result = service.run_scheduled(
        lambda: FakeSession(sessions),
        INCIDENT_ID,
        interpreter=None,
        load_dependencies=lambda: ["dependency"],
    )
    assert result == "stored-row"
    assert calls[0]["requested_by"] is None  # automatic: no person requested it
    assert calls[0]["viewer"].department_id == ELECTRICITY_ID
    assert calls[0]["dependencies"] == ["dependency"]


def test_run_scheduled_records_a_failure_and_never_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sessions: list[FakeSession] = []
    incident = fake_incident()
    monkeypatch.setattr(service.incident_service, "load", lambda session, incident_id: incident)

    def broken_run(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("PostGIS query failed")

    monkeypatch.setattr(service, "_run", broken_run)
    result = service.run_scheduled(
        lambda: FakeSession(sessions), INCIDENT_ID, interpreter=None, load_dependencies=list
    )
    assert result is None
    failure = sessions[-1].added[0]
    assert isinstance(failure, AuditLog)
    assert failure.action == service.FAILED
    assert failure.actor_id is None
    assert failure.new_values == {"error": "RuntimeError"}
    assert sessions[-1].commits == 1


def test_run_scheduled_survives_when_the_failure_cannot_be_recorded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sessions: list[FakeSession] = []

    def broken_load(session: Any, incident_id: Any) -> None:
        raise RuntimeError("connection refused")

    monkeypatch.setattr(service.incident_service, "load", broken_load)
    result = service.run_scheduled(
        lambda: FakeSession(sessions, fail_commit=True),
        INCIDENT_ID,
        interpreter=None,
        load_dependencies=list,
    )
    assert result is None


# -------------------------------------------------------------------- schedule_analysis


def fake_request(*, auto: bool = True, database: bool = True) -> SimpleNamespace:
    state = SimpleNamespace(
        settings=SimpleNamespace(AUTO_ANALYZE_INCIDENTS=auto, GIS_DATA_DIR="data"),
        database=SimpleNamespace(session_factory="factory") if database else None,
        incident_interpreter="gemini",
    )
    return SimpleNamespace(app=SimpleNamespace(state=state))


def test_schedule_analysis_queues_a_background_task(monkeypatch: pytest.MonkeyPatch) -> None:
    marked: list[uuid.UUID] = []
    monkeypatch.setattr(
        service, "mark_scheduled", lambda session, incident_id: marked.append(incident_id)
    )
    background = BackgroundTasks()
    queued = intelligence_endpoint.schedule_analysis(
        fake_request(),  # type: ignore[arg-type]
        background,
        FakeSession([]),  # type: ignore[arg-type]
        INCIDENT_ID,
    )
    assert queued is True
    assert marked == [INCIDENT_ID]
    task = background.tasks[0]
    assert task.func is service.run_scheduled
    assert task.args == ("factory", INCIDENT_ID)
    assert task.kwargs["interpreter"] == "gemini"


@pytest.mark.parametrize("request_kwargs", [{"auto": False}, {"database": False}])
def test_schedule_analysis_can_be_switched_off(request_kwargs: dict[str, bool]) -> None:
    background = BackgroundTasks()
    queued = intelligence_endpoint.schedule_analysis(
        fake_request(**request_kwargs),  # type: ignore[arg-type]
        background,
        FakeSession([]),  # type: ignore[arg-type]
        INCIDENT_ID,
    )
    assert queued is False
    assert background.tasks == []


def test_schedule_failure_does_not_fail_the_submission(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(session: Any, incident_id: Any) -> None:
        raise RuntimeError("audit insert failed")

    monkeypatch.setattr(service, "mark_scheduled", broken)
    background = BackgroundTasks()
    queued = intelligence_endpoint.schedule_analysis(
        fake_request(),  # type: ignore[arg-type]
        background,
        FakeSession([]),  # type: ignore[arg-type]
        INCIDENT_ID,
    )
    assert queued is False
    assert background.tasks == []


# ------------------------------------------------------------ recommendations, summaries


def test_recommended_actions_carry_reason_and_evidence() -> None:
    record = {"reliability": {"status": "UNVERIFIED", "reasons": ["Field report, not verified."]}}
    impact = {
        "impact_id": "I001",
        "status": ImpactStatus.POTENTIAL,
        "explanation": "Water may undermine Avinashi Road.",
        "evidence": ["Avinashi Road is 12 m away (GIS)."],
        "verification_action": "Inspect Avinashi Road for subsidence.",
    }
    risk = {
        "requires_immediate_human_review": True,
        "explanation": "HIGH risk from 6 rule point(s).",
        "breakdown": [{"rule": "severity", "points": 2, "detail": "Reported severity HIGH."}],
        "floors_applied": [],
    }
    actions = service._actions(record, [impact], risk, None)
    escalate, verify, inspect = actions
    assert escalate["reason"] == "HIGH risk from 6 rule point(s)."
    assert escalate["evidence"] == ["Reported severity HIGH."]
    assert verify["evidence"] == ["Field report, not verified."]
    assert inspect["impact_id"] == "I001"
    assert inspect["reason"].endswith("Water may undermine Avinashi Road.")
    assert inspect["evidence"] == ["Avinashi Road is 12 m away (GIS)."]
    assert {a["source"] for a in actions} == {"RULE"}


def test_recent_item_counts_departments_with_a_possible_impact() -> None:
    row = SimpleNamespace(
        id=uuid.uuid4(),
        analysis_status="COMPLETED",
        review_status="PENDING_REVIEW",
        created_at=NOW,
        analysis_result={
            "primary_department": "WATER",
            "affected_departments": [
                {"department": "ROADS", "status": "POTENTIAL"},
                {"department": "ELECTRICITY", "status": "UNVERIFIED"},
                {"department": "WASTE", "status": "UNKNOWN"},
            ],
            "ai_interpretation": {"status": "SUCCEEDED"},
            "risk_level": "HIGH",
            "confidence_level": "MEDIUM",
            "requires_immediate_human_review": False,
        },
    )
    item = service._completed_item(row, fake_incident())  # type: ignore[arg-type]
    assert item["affected_departments"] == ["WATER", "ELECTRICITY", "ROADS"]
    assert item["state"] == "COMPLETED"
    pending = service._pending_item(fake_incident(), NOW)  # type: ignore[arg-type]
    assert pending["state"] == "PENDING"
    assert pending["risk_level"] is None


@pytest.mark.parametrize(
    ("role", "department_id", "allowed"),
    [
        (RoleCode.FIELD_WORKER, WATER_ID, False),
        (RoleCode.DEPARTMENT_ADMIN, WATER_ID, True),
        (RoleCode.DEPARTMENT_ADMIN, ELECTRICITY_ID, False),
        (RoleCode.CENTRAL_ADMIN, None, True),
    ],
)
def test_who_may_request_a_new_analysis(
    role: RoleCode, department_id: uuid.UUID | None, allowed: bool
) -> None:
    user = make_user(role, department_id=department_id)
    assert service.can_request_analysis(user, fake_incident(WATER_ID)) is allowed  # type: ignore[arg-type]


# ------------------------------------------------------------------------------- API


def stored_analysis() -> dict[str, Any]:
    return {"state": "COMPLETED"}


def test_incident_analysis_requires_authentication(client: TestClient) -> None:
    path = f"/api/v1/intelligence/incidents/{INCIDENT_ID}/analysis"
    assert client.get(path).status_code == 401
    assert client.get("/api/v1/intelligence/analyses/recent").status_code == 401


def test_field_worker_reads_the_state_of_their_incident(
    app: FastAPI, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    worker = make_user(RoleCode.FIELD_WORKER)
    app.dependency_overrides[get_current_user] = lambda: worker
    app.dependency_overrides[get_db] = lambda: None
    seen: list[Any] = []

    def fake_state(session: Any, user: Any, incident_id: uuid.UUID) -> dict[str, Any]:
        seen.append((user, incident_id))
        return {
            "incident": fake_incident(),
            "state": "PENDING",
            "message": "Urban ATC is analysing this incident.",
            "analysis": None,
            "last_event_at": NOW,
            "can_request_analysis": False,
        }

    monkeypatch.setattr(service, "analysis_state", fake_state)
    response = client.get(f"/api/v1/intelligence/incidents/{INCIDENT_ID}/analysis")
    assert response.status_code == 200, response.text
    body = response.json()
    assert seen == [(worker, INCIDENT_ID)]
    assert body["state"] == "PENDING"
    assert body["analysis"] is None
    assert body["poll_after_seconds"] == intelligence_endpoint.POLL_AFTER_SECONDS
    assert body["incident"]["incident_number"] == "INC-000042"
    assert body["incident"]["latitude"] == pytest.approx(11.0168)
    assert body["can_request_analysis"] is False


def test_recent_route_is_not_taken_for_an_analysis_id(
    app: FastAPI, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    app.dependency_overrides[get_current_user] = lambda: make_user(RoleCode.FIELD_WORKER)
    app.dependency_overrides[get_db] = lambda: None
    item = service._pending_item(fake_incident(), NOW)  # type: ignore[arg-type]
    monkeypatch.setattr(service, "recent", lambda session, user, limit: [item][:limit])
    response = client.get("/api/v1/intelligence/analyses/recent", params={"limit": 5})
    assert response.status_code == 200, response.text
    assert response.json()["items"][0]["state"] == "PENDING"
    assert client.get("/api/v1/intelligence/analyses/recent?limit=0").status_code == 422


def test_submitting_an_incident_schedules_its_analysis(
    app: FastAPI, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    app.dependency_overrides[get_current_user] = lambda: make_user(RoleCode.FIELD_WORKER)
    app.dependency_overrides[get_db] = lambda: None
    incident = fake_incident()
    scheduled: list[uuid.UUID] = []
    monkeypatch.setattr(
        incidents_endpoint.incident_service, "submit", lambda session, user, body, **_: incident
    )
    monkeypatch.setattr(
        incidents_endpoint,
        "schedule_analysis",
        lambda request, background, session, incident_id: scheduled.append(incident_id),
    )
    response = client.post(
        "/api/v1/incidents",
        json={
            "title": incident.title,
            "description": incident.description,
            "department": "WATER",
            "incident_type": "WATER_PIPELINE_LEAKAGE",
            "severity": "high",
            "situation": "ongoing",
            "latitude": 11.0168,
            "longitude": 76.9558,
        },
    )
    assert response.status_code == 201, response.text
    assert scheduled == [INCIDENT_ID]
