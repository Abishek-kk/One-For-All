"""Action-plan generation against real PostgreSQL + PostGIS (Firebase and Gemini mocked).

Records are fixture_data from tests/integration/test_urban_state.py (hand-written incidents and
planned work, sample assets and the configured dependencies)."""

from collections.abc import Iterator
from datetime import UTC, datetime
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
from app.models import ActionPlan, ActionPlanVersion, Approval, AuditLog, Notification, User
from app.models.enums import ActionPlanStatus
from tests.auth_helpers import FakeTokenVerifier
from tests.integration.test_urban_state import (  # noqa: F401
    city,
    configured,
    people,
)

pytestmark = [pytest.mark.integration, pytest.mark.fixture_data]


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
        method, f"/api/v1/action-plans{path}", headers={"Authorization": f"Bearer {who}"}, **kw
    )


def test_generate_stores_a_pending_versioned_plan(
    api: TestClient,
    session: Session,
    city: dict[str, Any],  # noqa: F811
    people: dict[str, User],  # noqa: F811
) -> None:
    leak = city["leak"]
    response = call(api, "central", "POST", "/generate", json={"incident_id": str(leak.id)})
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "PENDING_APPROVAL"
    assert body["version"] == 1
    assert body["approved_by"] is None
    plan = body["plan"]
    assert plan["subject"]["reference"] == leak.incident_number
    assert plan["validation"]["valid"] is True
    assert plan["human_approval_required"] is True
    assert "WATER" in body["participating_departments"]
    assert plan["recommended_priority"]["source"] == "DECISION_RISK"  # not prioritised yet
    assert plan["resources"]["status"] == "UNKNOWN"
    # The incident itself is not changed by generating a plan.
    session.refresh(leak)
    assert leak.status == "REPORTED"

    row = session.get(ActionPlan, body["plan_id"])
    assert row is not None and row.source_decision_id is not None
    pending = session.scalars(select(Approval).where(Approval.action_plan_id == row.id)).all()
    assert [a.decision for a in pending] == ["PENDING"]
    assert session.scalars(
        select(AuditLog).where(
            AuditLog.action == "ACTION_PLAN_GENERATED", AuditLog.entity_id == row.id
        )
    ).one()
    notified = session.scalars(
        select(Notification.recipient_id).where(Notification.related_entity_id == row.id)
    ).all()
    assert people["water_admin"].id in notified
    assert people["central"].id not in notified  # the requester

    # Regenerating while it awaits approval: same plan, new version, original kept.
    again = call(api, "central", "POST", "/generate", json={"incident_id": str(leak.id)})
    assert again.status_code == 201, again.text
    assert again.json()["plan_id"] == body["plan_id"]
    assert again.json()["version"] == 2
    history = call(api, "central", "GET", f"/{body['plan_id']}/history").json()
    assert [v["change_type"] for v in history["versions"]] == ["GENERATED", "REGENERATED"]
    assert len(history["approvals"]) == 1  # still one pending request

    listed = call(api, "central", "GET", "", params={"incident_id": str(leak.id)}).json()
    assert listed["total"] == 1 and listed["items"][0]["version"] == 2


def test_visibility_and_access(
    api: TestClient,
    city: dict[str, Any],  # noqa: F811
) -> None:
    created = call(
        api, "water_admin", "POST", "/generate", json={"incident_id": str(city["leak"].id)}
    )
    assert created.status_code == 201, created.text
    plan_id = created.json()["plan_id"]
    assert call(api, "water_admin", "GET", f"/{plan_id}").status_code == 200
    assert call(api, "worker", "GET", f"/{plan_id}").status_code == 403
    participating = created.json()["participating_departments"]
    power = call(api, "power_admin", "GET", f"/{plan_id}").status_code
    assert power == (200 if "ELECTRICITY" in participating else 404)
    # Another department's incident.
    assert (
        call(
            api, "water_admin", "POST", "/generate", json={"incident_id": str(city["outage"].id)}
        ).status_code
        == 403
    )


def test_approved_plans_are_never_regenerated(
    api: TestClient,
    session: Session,
    city: dict[str, Any],  # noqa: F811
    people: dict[str, User],  # noqa: F811
) -> None:
    leak = city["leak"]
    body = call(api, "central", "POST", "/generate", json={"incident_id": str(leak.id)}).json()
    row = session.get(ActionPlan, body["plan_id"])
    assert row is not None
    # Approved by a person (the approval workflow does this; set directly here).
    row.status = ActionPlanStatus.APPROVED
    row.approved_by = people["central"].id
    row.approved_at = datetime.now(UTC)
    session.flush()
    refused = call(api, "central", "POST", "/generate", json={"incident_id": str(leak.id)})
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "plan_already_approved"
    versions = session.scalars(
        select(ActionPlanVersion).where(ActionPlanVersion.action_plan_id == row.id)
    ).all()
    assert len(versions) == 1


def test_planned_work_plan_and_decision_reuse(
    api: TestClient,
    city: dict[str, Any],  # noqa: F811
) -> None:
    work = city["no_gps_work"]
    decision = api.post(
        f"/api/v1/decision-agent/planned-works/{work.id}/analyze",
        headers={"Authorization": "Bearer central"},
    ).json()
    response = call(
        api,
        "central",
        "POST",
        "/generate",
        json={"planned_work_id": str(work.id), "decision_id": decision["decision_id"]},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["source_decision_id"] == decision["decision_id"]
    assert body["plan"]["proposed_schedule"]["basis"] == "PLANNED_WORK_WINDOW"
    # A decision about another subject is refused.
    mismatch = call(
        api,
        "central",
        "POST",
        "/generate",
        json={"incident_id": str(city["leak"].id), "decision_id": decision["decision_id"]},
    )
    assert mismatch.status_code == 422
    assert mismatch.json()["error"]["code"] == "decision_subject_mismatch"
