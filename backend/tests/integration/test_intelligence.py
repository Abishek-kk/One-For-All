"""Incident analysis against real PostgreSQL + PostGIS (Firebase and Gemini mocked)."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.endpoints.intelligence import get_interpreter
from app.api.v1.endpoints.urban_state import get_dependencies
from app.auth.firebase import VerifiedToken
from app.core.config import Settings
from app.db.session import get_db
from app.gis.dependencies import Dependency
from app.intelligence.gemini import IncidentInterpretation, InterpreterUnavailableError
from app.main import create_app
from app.models import AuditLog, IncidentAnalysis, User
from tests.auth_helpers import FakeTokenVerifier
from tests.integration.test_urban_state import city, configured, people  # noqa: F401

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
