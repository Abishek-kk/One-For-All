"""Multi-incident prioritisation against real PostgreSQL + PostGIS (Firebase mocked, no AI).

Reuses the incident scene of tests/integration/test_multi_incident.py: seven incidents (six
unresolved), complete / incomplete / missing analyses, two agent decisions on one incident."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AgentDecision, AuditLog, Incident, IncidentPriority, Place, PriorityRun
from tests.integration.test_multi_incident import LAT, LON, api, scene  # noqa: F401
from tests.integration.test_urban_state import department_id, people  # noqa: F401

pytestmark = pytest.mark.integration
UNRESOLVED = {"leak", "leak_again", "verified", "old", "outage", "running"}


def call(api: TestClient, who: str, method: str, path: str, **params: Any) -> Any:  # noqa: F811
    return api.request(
        method,
        f"/api/v1/decision-agent{path}",
        params=params,
        headers={"Authorization": f"Bearer {who}"},
    )


def prioritise(api: TestClient, who: str = "central", **params: Any) -> dict[str, Any]:  # noqa: F811
    response = call(api, who, "POST", "/prioritisations", limit=200, **params)
    assert response.status_code == 201, response.text
    return response.json()


def by_number(body: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {item["incident"]["incident_number"]: item for item in body["items"]}


def factor(item: dict[str, Any], name: str) -> dict[str, Any]:
    return next(f for f in item["factors"] if f["factor"] == name)


def test_every_open_incident_is_ranked_once_stored_and_audited(
    api: TestClient,  # noqa: F811
    session: Session,
    scene: dict[str, Any],  # noqa: F811
) -> None:
    assert call(api, "central", "GET", "/prioritisations/latest").json()["error"]["code"] == (
        "not_prioritised"
    )
    body = prioritise(api)
    expected = {str(scene[k].id) for k in UNRESOLVED}
    ranked_ids = [item["incident"]["incident_id"] for item in body["items"]]
    assert set(ranked_ids) == expected and len(ranked_ids) == len(expected)
    assert [item["rank"] for item in body["items"]] == list(range(1, 7))
    assert body["incident_count"] == 6 and body["filtered"] is False
    assert sum(body["level_counts"].values()) == 6

    leak = body["items"][0]
    assert leak["incident"]["incident_id"] == str(scene["leak"].id)
    assert leak["priority_level"] == "HIGH"
    assert {r["rule_id"] for r in leak["rules_applied"]} >= {
        "IMMEDIATE_REVIEW",
        "CRITICAL_SEVERITY",
    }
    newest = session.scalars(
        select(AgentDecision.id).where(
            AgentDecision.incident_id == scene["leak"].id, AgentDecision.risk_level == "HIGH"
        )
    ).one()
    assert leak["source_decision_id"] == str(newest)
    assert leak["source_analysis_id"]

    run = session.get(PriorityRun, body["run_id"])
    assert run is not None and run.visibility == "CITY"
    rows = session.scalars(
        select(IncidentPriority)
        .where(IncidentPriority.run_id == run.id)
        .order_by(IncidentPriority.rank)
    ).all()
    assert [str(r.incident_id) for r in rows] == ranked_ids
    assert rows[0].result["factors"] and rows[0].score <= rows[0].score_upper
    audit = session.scalars(
        select(AuditLog).where(AuditLog.action == "INCIDENTS_PRIORITISED")
    ).one()
    assert audit.new_values["run_id"] == body["run_id"] and audit.new_values["executed"] is False


def test_missing_evidence_is_unknown_and_flagged(
    api: TestClient,  # noqa: F811
    session: Session,
    scene: dict[str, Any],  # noqa: F811
) -> None:
    items = by_number(prioritise(api))
    old = items[scene["old"].incident_number]
    assert factor(old, "human_safety")["status"] == "UNKNOWN"
    assert old["priority_level"] in ("MEDIUM", "HIGH") and old["needs_assessment"] is True
    assert factor(old, "urgency")["evidence"][-1].startswith("Waiting for review")
    broken = items[scene["leak_again"].incident_number]
    assert broken["analysis_state"] == "INCOMPLETE"
    assert broken["source_analysis_id"] is None
    assert "incomplete" in broken["analysis_notes"][0]
    assert broken["possible_duplicates"] == [scene["leak"].incident_number]
    leak = items[scene["leak"].incident_number]
    # No places dataset loaded: facility impact is unknown, not "none".
    assert "No public-facility dataset" in factor(leak, "critical_facilities")["unknown_reason"]
    assert factor(leak, "affected_population")["status"] == "UNKNOWN"

    session.add(
        Place(
            name="Elsewhere Hospital",
            category="HOSPITAL",
            location=f"SRID=4326;POINT({LON + 0.05} {LAT + 0.05})",
            data_source="OPENSTREETMAP",
            source_ref="node/990001",
        )
    )
    session.flush()
    leak = by_number(prioritise(api))[scene["leak"].incident_number]
    facilities = factor(leak, "critical_facilities")
    assert facilities["status"] == "KNOWN" and facilities["value"] == 0


def test_reading_runs_and_incident_priorities(
    api: TestClient,  # noqa: F811
    scene: dict[str, Any],  # noqa: F811
) -> None:
    body = prioritise(api)
    filtered = prioritise(api, department="ELECTRICITY")
    assert filtered["filtered"] is True and filtered["incident_count"] == 1

    latest = call(api, "central", "GET", "/prioritisations/latest").json()
    assert latest["run_id"] == body["run_id"]  # a filtered run is never "the latest list"
    one = call(
        api, "central", "GET", f"/prioritisations/{body['run_id']}", limit=2, offset=2
    ).json()
    assert [i["rank"] for i in one["items"]] == [3, 4] and one["total"] == 6
    for level, count in body["level_counts"].items():
        listed = call(api, "central", "GET", "/prioritisations/latest", level=level).json()
        assert listed["total"] == count
    flagged = call(api, "central", "GET", "/prioritisations/latest", needs_assessment="true").json()
    assert all(i["needs_assessment"] for i in flagged["items"])

    entry = call(api, "central", "GET", f"/incidents/{scene['leak'].id}/priority").json()
    assert entry["rank"] == 1 and entry["run"]["run_id"] == body["run_id"]
    history = call(api, "central", "GET", "/prioritisations").json()
    assert history["total"] == 2


def test_visibility_and_access(
    api: TestClient,  # noqa: F811
    scene: dict[str, Any],  # noqa: F811
) -> None:
    city = prioritise(api)
    water = prioritise(api, "water_admin")
    assert water["visibility"].startswith("DEPARTMENT:")
    assert water["incident_count"] == 5  # not the Electricity outage
    leak = by_number(water)[scene["leak"].incident_number]
    assert leak["analysis_state"] == "RESTRICTED"  # built from city-wide data
    assert leak["source_analysis_id"] is None and leak["source_decision_id"] is None

    assert (
        call(api, "water_admin", "GET", "/prioritisations/latest").json()["run_id"]
        == water["run_id"]
    )
    assert call(api, "central", "GET", "/prioritisations/latest").json()["run_id"] == city["run_id"]
    assert call(api, "water_admin", "GET", f"/prioritisations/{city['run_id']}").status_code == 404
    assert call(api, "central", "GET", f"/prioritisations/{water['run_id']}").status_code == 200
    assert (
        call(api, "power_admin", "GET", f"/incidents/{scene['leak'].id}/priority").status_code
        == 403
    )
    assert call(api, "worker", "POST", "/prioritisations").status_code == 403


def test_prioritisation_changes_no_incident(
    api: TestClient,  # noqa: F811
    session: Session,
    scene: dict[str, Any],  # noqa: F811
) -> None:
    before = {
        row.id: (row.status, row.priority, row.severity, row.updated_at)
        for row in session.scalars(select(Incident))
    }
    decisions = session.scalar(select(func.count()).select_from(AgentDecision))
    prioritise(api)
    session.expire_all()
    after = {
        row.id: (row.status, row.priority, row.severity, row.updated_at)
        for row in session.scalars(select(Incident))
    }
    assert after == before
    assert session.scalar(select(func.count()).select_from(AgentDecision)) == decisions
