"""Incident analysis against real PostgreSQL + PostGIS (Firebase and Gemini mocked)."""

import uuid
from collections.abc import Iterator
from contextlib import nullcontext
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.endpoints import intelligence as intelligence_endpoint
from app.api.v1.endpoints.intelligence import get_interpreter
from app.api.v1.endpoints.urban_state import get_dependencies
from app.auth.firebase import VerifiedToken
from app.core.config import Settings
from app.db.session import get_db
from app.gis.dependencies import Dependency
from app.intelligence import service
from app.intelligence.gemini import IncidentInterpretation, InterpreterUnavailableError
from app.main import create_app
from app.models import AuditLog, IncidentAnalysis, User
from tests.auth_helpers import FakeTokenVerifier
from tests.integration.test_urban_state import (  # noqa: F401
    TRF_LAT,
    TRF_LON,
    city,
    configured,
    people,
)

pytestmark = pytest.mark.integration


class FakeGemini:
    model_name = "gemini-test"

    def __init__(self) -> None:
        self.calls = 0
        self.fail = False

    def interpret(self, report: dict[str, Any]) -> IncidentInterpretation:
        self.calls += 1
        if self.fail:
            raise InterpreterUnavailableError("Gemini answered HTTP 503.")
        return IncidentInterpretation(
            detected_problem="Water leak next to a transformer.",
            primary_department="WATER",
            incident_category="PIPELINE_LEAKAGE",
        )


@pytest.fixture
def gemini() -> FakeGemini:
    return FakeGemini()


@pytest.fixture
def api(
    session: Session,
    db_settings: Settings,
    people: dict[str, User],  # noqa: F811
    configured: list[Dependency],  # noqa: F811
    gemini: FakeGemini,
) -> Iterator[TestClient]:
    app = create_app(db_settings)
    app.state.token_verifier = FakeTokenVerifier(
        {k: VerifiedToken(uid=f"uid-p7-{k}", email=None, email_verified=False) for k in people}
    )
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_dependencies] = lambda: configured
    app.dependency_overrides[get_interpreter] = lambda: gemini
    with TestClient(app) as client:
        yield client


def call(api: TestClient, who: str, method: str, path: str, **kw: Any) -> Any:
    return api.request(
        method, f"/api/v1/intelligence{path}", headers={"Authorization": f"Bearer {who}"}, **kw
    )


def test_analysis_is_stored_and_reused(
    api: TestClient,
    session: Session,
    city: dict[str, Any],  # noqa: F811
    gemini: FakeGemini,
) -> None:
    leak = city["leak"]
    first = call(api, "central", "POST", f"/incidents/{leak.id}/analyze", params={"radius_m": 100})
    assert first.status_code == 201, first.text
    body = first.json()
    assert body["analysis_status"] == "COMPLETED"
    assert body["detected_category"] in {"PIPELINE_LEAKAGE", "UNKNOWN"}
    assert body["primary_department"] == "WATER"
    assert body["ai_interpretation"]["status"] == "SUCCEEDED"
    refs = {i["entity"]["reference"] for i in body["unverified_impacts"] if i["entity"]}
    assert "SIM-ELE-TRF-002" in refs  # simulated asset: never potential or confirmed
    assert "SIM-WTR-AST-005" in refs  # via the simulated dependency
    assert body["review"]["status"] == "PENDING_REVIEW"

    second = call(api, "central", "POST", f"/incidents/{leak.id}/analyze").json()
    assert gemini.calls == 1
    assert second["ai_interpretation"]["status"] == "REUSED"
    rows = session.scalars(
        select(IncidentAnalysis).where(IncidentAnalysis.incident_id == leak.id)
    ).all()
    assert len(rows) == 2  # history, not overwritten
    assert session.scalars(select(AuditLog).where(AuditLog.action == "INCIDENT_ANALYZED")).all()

    history = call(api, "central", "GET", f"/incidents/{leak.id}/analyses").json()
    assert history["total"] == 2
    # Built from city-wide data: a department admin may not read it.
    assert call(api, "water_admin", "GET", f"/analyses/{body['analysis_id']}").status_code == 404
    assert call(api, "water_admin", "GET", f"/incidents/{leak.id}/analyses").json()["total"] == 0


def test_gemini_failure_still_stores_rule_based_result(
    api: TestClient,
    city: dict[str, Any],  # noqa: F811
    gemini: FakeGemini,
) -> None:
    gemini.fail = True
    response = call(api, "water_admin", "POST", f"/incidents/{city['leak'].id}/analyze")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["analysis_status"] == "COMPLETED_WITHOUT_AI"
    assert body["model_name"] == "RULE_BASED_ONLY"
    assert body["ai_interpretation"]["result"] is None
    refs = {i["entity"]["reference"] for k in ("potential_impacts", "unverified_impacts",
            "unknown_impacts") for i in body[k] if i["entity"]}  # fmt: skip
    assert "SIM-ELE-TRF-002" not in refs  # another department's register


def test_review_and_access(api: TestClient, city: dict[str, Any]) -> None:  # noqa: F811
    leak, outage = city["leak"], city["outage"]
    analysis = call(api, "water_admin", "POST", f"/incidents/{leak.id}/analyze").json()
    path = f"/analyses/{analysis['analysis_id']}/review"
    assert call(api, "water_admin", "POST", path, json={"decision": "CORRECTED"}).status_code == 422
    reviewed = call(
        api,
        "water_admin",
        "POST",
        path,
        json={"decision": "CORRECTED", "corrected_category": "DRAINAGE_BLOCKAGE", "notes": "Drain"},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["review"]["reviewed_category"] == "DRAINAGE_BLOCKAGE"
    assert call(api, "water_admin", "POST", path, json={"decision": "ACCEPTED"}).status_code == 409

    assert call(api, "water_admin", "POST", f"/incidents/{outage.id}/analyze").status_code == 403
    assert call(api, "worker", "POST", f"/incidents/{leak.id}/analyze").status_code == 403
    missing = "00000000-0000-4000-8000-00000000abcd"
    assert call(api, "central", "POST", f"/incidents/{missing}/analyze").status_code == 404


# ------------------------------------------------- automatic analysis and the mobile views


@pytest.fixture
def background(
    api: TestClient,
    session: Session,
    configured: list[Dependency],  # noqa: F811
    gemini: FakeGemini,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Run the automatic analysis (TestClient runs background tasks before returning) with
    the test's session, dependency configuration and Gemini fake."""
    state = api.app.state  # type: ignore[attr-defined]
    database = SimpleNamespace(
        session_factory=lambda: nullcontext(session), dispose=lambda: None, ping=lambda: None
    )
    monkeypatch.setattr(state, "database", database)
    monkeypatch.setattr(state, "incident_interpreter", gemini)
    monkeypatch.setattr(intelligence_endpoint, "get_dependencies", lambda settings: configured)


def submit(api: TestClient, who: str, department: str) -> Any:
    response = api.post(
        "/api/v1/incidents",
        headers={"Authorization": f"Bearer {who}"},
        json={
            "title": "Pipe burst next to the transformer",
            "description": "Water is leaking onto the road beside the transformer.",
            "department": department,
            "incident_type": "WATER_PIPELINE_LEAKAGE",
            "severity": "high",
            "situation": "ongoing",
            "latitude": TRF_LAT,
            "longitude": TRF_LON + 0.00005,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.usefixtures("background")
def test_submitted_incident_is_analysed_automatically(
    api: TestClient, session: Session, gemini: FakeGemini
) -> None:
    incident = submit(api, "worker", "WATER")
    assert gemini.calls == 1

    view = call(api, "worker", "GET", f"/incidents/{incident['id']}/analysis")
    assert view.status_code == 200, view.text
    body = view.json()
    assert body["state"] == "COMPLETED"
    assert body["incident"]["incident_number"] == incident["incident_number"]
    assert body["can_request_analysis"] is False  # field workers read, admins re-run
    analysis = body["analysis"]
    assert analysis["requested_by"] is None  # automatic
    assert analysis["analysis_status"] == "COMPLETED"
    assert analysis["review"]["status"] == "PENDING_REVIEW"
    for action in analysis["recommended_verification_actions"]:
        assert action["reason"]

    actions = [
        row.action
        for row in session.scalars(
            select(AuditLog)
            .where(
                AuditLog.entity_id == uuid.UUID(incident["id"]),
                AuditLog.action.like("INCIDENT_ANAL%"),
            )
            .order_by(AuditLog.id)
        )
    ]
    assert actions == [service.SCHEDULED, service.ANALYZED]

    admin_view = call(api, "water_admin", "GET", f"/incidents/{incident['id']}/analysis").json()
    assert admin_view["analysis"]["analysis_id"] == analysis["analysis_id"]
    assert admin_view["can_request_analysis"] is True

    recent = call(api, "worker", "GET", "/analyses/recent").json()["items"]
    assert [item["incident_id"] for item in recent] == [incident["id"]]
    assert recent[0]["state"] == "COMPLETED"
    assert recent[0]["affected_departments"][0] == "WATER"
    assert call(api, "other_worker", "GET", "/analyses/recent").json()["items"] == []
    other = call(api, "other_worker", "GET", f"/incidents/{incident['id']}/analysis")
    assert other.status_code == 403


@pytest.mark.usefixtures("background")
def test_analysis_from_another_departments_records_is_not_shown(api: TestClient) -> None:
    # A water field worker reports for Electricity: the automatic analysis uses Electricity's
    # records, so the reporter is told it exists but does not see it.
    incident = submit(api, "worker", "ELECTRICITY")
    worker_view = call(api, "worker", "GET", f"/incidents/{incident['id']}/analysis").json()
    assert worker_view["state"] == "RESTRICTED"
    assert worker_view["analysis"] is None
    power_view = call(api, "power_admin", "GET", f"/incidents/{incident['id']}/analysis").json()
    assert power_view["state"] == "COMPLETED"
    water_admin = call(api, "water_admin", "GET", f"/incidents/{incident['id']}/analysis")
    assert water_admin.status_code == 403


@pytest.mark.usefixtures("background")
def test_failed_automatic_analysis_can_be_run_again(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(settings: Any) -> list[Dependency]:
        raise ValueError("invalid dependency file")

    monkeypatch.setattr(intelligence_endpoint, "get_dependencies", broken)
    incident = submit(api, "worker", "WATER")  # still accepted
    path = f"/incidents/{incident['id']}/analysis"
    failed = call(api, "worker", "GET", path).json()
    assert failed["state"] == "FAILED"
    assert failed["analysis"] is None
    assert (
        call(api, "water_admin", "POST", f"/incidents/{incident['id']}/analyze").status_code == 201
    )
    assert call(api, "worker", "GET", path).json()["state"] == "COMPLETED"


def test_pending_and_not_analysed_states(
    api: TestClient,
    session: Session,
    city: dict[str, Any],  # noqa: F811
) -> None:
    leak = city["leak"]  # reported by "worker", never analysed
    path = f"/incidents/{leak.id}/analysis"
    assert call(api, "worker", "GET", path).json()["state"] == "NOT_ANALYSED"
    service.mark_scheduled(session, leak.id)
    pending = call(api, "worker", "GET", path).json()
    assert pending["state"] == "PENDING"
    assert pending["poll_after_seconds"] == intelligence_endpoint.POLL_AFTER_SECONDS
    items = call(api, "worker", "GET", "/analyses/recent").json()["items"]
    assert [(item["incident_id"], item["state"]) for item in items] == [(str(leak.id), "PENDING")]
