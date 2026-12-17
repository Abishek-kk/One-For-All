"""Central decision agent against real PostgreSQL + PostGIS (Firebase and Gemini mocked)."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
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
from app.main import create_app
from app.models import AgentDecision, AuditLog, PlannedWork, User
from tests.auth_helpers import FakeTokenVerifier
from tests.integration.test_urban_state import (  # noqa: F401
    TRF_LAT,
    TRF_LON,
    city,
    configured,
    department_id,
    people,
)

pytestmark = pytest.mark.integration
NOW = datetime.now(UTC)


@pytest.fixture
def api(
    session: Session,
    db_settings: Settings,
    people: dict[str, User],  # noqa: F811
    configured: list[Dependency],  # noqa: F811
) -> Iterator[TestClient]:
    app = create_app(db_settings)
    app.state.token_verifier = FakeTokenVerifier(
        {k: VerifiedToken(uid=f"uid-p7-{k}", email=None, email_verified=False) for k in people}
    )
    app.state.decision_agent.explainer = None  # no Gemini call
    app.state.decision_agent.interpreter = None
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_dependencies] = lambda: configured
    app.dependency_overrides[get_interpreter] = lambda: None
    with TestClient(app) as client:
        yield client


def call(api: TestClient, who: str, method: str, path: str, **kw: Any) -> Any:
    return api.request(
        method, f"/api/v1/decision-agent{path}", headers={"Authorization": f"Bearer {who}"}, **kw
    )


def test_incident_decision_is_stored_and_listed(
    api: TestClient,
    session: Session,
    city: dict[str, Any],  # noqa: F811
    people: dict[str, User],  # noqa: F811
) -> None:
    leak = city["leak"]
    # Roads resurfacing planned right next to the leak this week.
    work = PlannedWork(
        title="Sample Street resurfacing",
        description="Resurfacing",
        department_id=department_id(session, "ROADS_TRAFFIC"),
        submitted_by=people["central"].id,
        work_type="RESURFACING",
        location=f"SRID=4326;POINT({TRF_LON} {TRF_LAT + 0.0002})",
        location_description="Sample Street",
        planned_start=NOW + timedelta(days=1),
        planned_end=NOW + timedelta(days=2),
    )
    session.add(work)
    session.flush()

    response = call(api, "central", "POST", f"/incidents/{leak.id}/decide")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["primary_department"] == "WATER"
    assert body["execution_status"] == "NOT_EXECUTED"
    assert body["review"]["status"] == "PENDING"
    assert body["source_analysis_id"]
    # The simulated transformer is never reported as real.
    sim = [i for i in body["identified_impacts"] if i["entity_reference"] == "SIM-ELE-TRF-002"]
    assert sim and all(i["status"] in ("UNVERIFIED", "UNKNOWN") for i in sim)
    assert "SIM-ELE-TRF-002" in body["data_reliability"]["simulated_records"]
    assert any(a["reference"] == work.work_number for a in body["overlapping_activities"])
    assert any(c["rule_id"] == "PLANNED_WORK_OVERLAPS_INCIDENT" for c in body["conflicts"])
    hospital = [i for i in body["identified_impacts"] if i["entity_category"] == "HOSPITAL"]
    assert hospital

    row = session.get(AgentDecision, body["decision_id"])
    assert row is not None and row.visibility == "CITY"
    assert session.scalars(
        select(AuditLog).where(AuditLog.action == "AGENT_DECISION_GENERATED")
    ).all()

    history = call(api, "central", "GET", f"/incidents/{leak.id}/decisions").json()
    assert history["total"] == 1
    assert call(api, "central", "GET", f"/decisions/{body['decision_id']}").status_code == 200
    # Built from city-wide data: a department admin may not read it.
    assert call(api, "water_admin", "GET", f"/decisions/{body['decision_id']}").status_code == 404
    # The mobile analysis screen receives it with the incident's analysis.
    view = api.get(
        f"/api/v1/intelligence/incidents/{leak.id}/analysis",
        headers={"Authorization": "Bearer central"},
    ).json()
    assert view["decision"]["decision_id"] == body["decision_id"]


def test_planned_work_preflight_never_changes_the_work(
    api: TestClient,
    session: Session,
    city: dict[str, Any],  # noqa: F811
) -> None:
    work = city["no_gps_work"]
    response = call(api, "central", "POST", f"/planned-works/{work.id}/analyze")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["decision_type"] == "PLANNED_WORK_PREFLIGHT"
    assert body["confidence_level"] == "INSUFFICIENT_DATA"
    session.refresh(work)
    assert work.status == "PENDING"  # neither approved nor rejected
    listed = call(api, "central", "GET", f"/planned-works/{work.id}/decisions").json()
    assert listed["total"] == 1


def test_access_rules(api: TestClient, city: dict[str, Any]) -> None:  # noqa: F811
    assert (
        call(api, "water_admin", "POST", f"/incidents/{city['outage'].id}/decide").status_code
        == 403
    )
    assert call(api, "worker", "POST", f"/incidents/{city['leak'].id}/decide").status_code == 403
    own = call(api, "water_admin", "POST", f"/incidents/{city['leak'].id}/decide")
    assert own.status_code == 201, own.text
    assert any(m["kind"] == "ACCESS" for m in own.json()["missing_information"])
