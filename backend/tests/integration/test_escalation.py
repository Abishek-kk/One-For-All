"""Emergency escalation, priority overrides, history and explanations against real PostgreSQL +
PostGIS (Firebase mocked, no AI: GEMINI_API_KEY is not set).

Reuses the incident scene of tests/integration/test_multi_incident.py: seven incidents (six
unresolved); the CRITICAL leak and the verified incident have analyses requiring immediate
review; the duplicate leak's analysis is incomplete; the old leak and the Electricity outage
were never analysed; the hydrant leak's analysis is pending."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    AuditLog,
    EscalationEvent,
    Incident,
    Notification,
    PriorityChange,
    PriorityOverride,
    User,
)
from app.models.enums import EscalationTrigger, NotificationType
from tests.integration.test_multi_incident import LAT, LON, api, scene  # noqa: F401
from tests.integration.test_urban_state import department_id, people  # noqa: F401

pytestmark = pytest.mark.integration
REASON = "Confirmed on site by the duty engineer."


def call(api: TestClient, who: str, method: str, path: str, body: Any = None, **params: Any) -> Any:  # noqa: F811
    return api.request(
        method,
        f"/api/v1/decision-agent{path}",
        params=params,
        json=body,
        headers={"Authorization": f"Bearer {who}"},
    )


def prioritise(api: TestClient, who: str = "central") -> dict[str, Any]:  # noqa: F811
    response = call(api, who, "POST", "/prioritisations", limit=200)
    assert response.status_code == 201, response.text
    return response.json()


def emergencies(api: TestClient, who: str = "central", **params: Any) -> dict[str, Any]:  # noqa: F811
    response = call(api, who, "GET", "/emergencies", **params)
    assert response.status_code == 200, response.text
    return response.json()


def escalation_of(body: dict[str, Any], incident: Incident) -> dict[str, Any]:
    return next(
        i["escalation"] for i in body["items"] if i["incident"]["incident_id"] == str(incident.id)
    )


def count(session: Session, model: Any, *where: Any) -> int:
    return session.scalar(select(func.count()).select_from(model).where(*where)) or 0


def test_prioritisation_escalates_notifies_and_records_changes_once(
    api: TestClient,  # noqa: F811
    session: Session,
    scene: dict[str, Any],  # noqa: F811
    people: dict[str, User],  # noqa: F811
) -> None:
    body = prioritise(api)
    by_number = {i["incident"]["incident_number"]: i for i in body["items"]}
    assert by_number[scene["leak"].incident_number]["escalation"]["escalate"] is True
    assert by_number[scene["running"].incident_number]["escalation"]["escalate"] is False

    listed = emergencies(api)
    leak = escalation_of(listed, scene["leak"])
    assert leak["level"] == "URGENT" and leak["status"] == "OPEN"
    assert {r["rule_id"] for r in leak["rules"]} >= {
        "CRITICAL_SEVERITY_REPORTED",
        "IMMEDIATE_REVIEW_REQUIRED",
    }
    unassessed = escalation_of(listed, scene["leak_again"])  # incomplete analysis
    assert [r["rule_id"] for r in unassessed["rules"]] == ["SAFETY_UNASSESSED"]
    assert str(scene["running"].id) not in {i["incident"]["incident_id"] for i in listed["items"]}
    assert listed["open_counts"]["URGENT"] == listed["total"]

    recipients = set(
        session.scalars(
            select(Notification.recipient_id).where(
                Notification.related_entity_id == scene["leak"].id,
                Notification.notification_type == NotificationType.EMERGENCY_ESCALATION,
            )
        )
    )
    assert recipients == {people["central"].id, people["water_admin"].id}
    escalations = count(session, EscalationEvent)
    assert count(session, AuditLog, AuditLog.action == "INCIDENT_ESCALATED") == escalations
    assert count(session, PriorityChange) == body["incident_count"]  # first computation each

    prioritise(api)  # the same findings again: nothing new
    assert count(session, EscalationEvent) == escalations
    assert count(session, PriorityChange) == body["incident_count"]

    water = emergencies(api, "water_admin")
    assert str(scene["outage"].id) not in {i["incident"]["incident_id"] for i in water["items"]}
    assert escalation_of(water, scene["leak"])["evidence_hidden"] is True  # city-wide records
    assert call(api, "worker", "GET", "/emergencies").status_code == 403


def test_acknowledging_and_overriding_with_reasons_and_history(
    api: TestClient,  # noqa: F811
    session: Session,
    scene: dict[str, Any],  # noqa: F811
) -> None:
    prioritise(api)
    leak = scene["leak"]
    escalation_id = escalation_of(emergencies(api), leak)["escalation_id"]
    path = f"/escalations/{escalation_id}/acknowledge"
    acknowledged = call(api, "water_admin", "POST", path, {"note": "Crew on site."})
    assert acknowledged.status_code == 200, acknowledged.text
    assert acknowledged.json()["status"] == "ACKNOWLEDGED"
    again = call(api, "water_admin", "POST", path)
    assert again.status_code == 409 and again.json()["error"]["code"] == "escalation_not_open"
    assert all(i["escalation"]["escalation_id"] != escalation_id for i in emergencies(api)["items"])

    override = f"/incidents/{leak.id}/priority-override"
    no_reason = call(api, "water_admin", "POST", override, {"priority_level": "LOW"})
    assert no_reason.status_code == 422
    assert (
        call(
            api, "worker", "POST", override, {"priority_level": "LOW", "reason": REASON}
        ).status_code
        == 403
    )
    power = call(api, "power_admin", "POST", override, {"priority_level": "LOW", "reason": REASON})
    assert power.status_code == 403  # another department
    set_by_dept = call(
        api, "water_admin", "POST", override, {"priority_level": "LOW", "reason": REASON}
    )
    assert set_by_dept.status_code == 201, set_by_dept.text
    assert set_by_dept.json()["computed_level"] is None  # never prioritised in its view

    ranked = {i["incident"]["incident_id"]: i for i in prioritise(api)["items"]}
    entry = ranked[str(leak.id)]
    assert entry["effective_level"] == "LOW" and entry["priority_level"] != "LOW"
    assert entry["override"]["reason"] == REASON
    low = call(api, "central", "GET", "/prioritisations/latest", level="LOW").json()
    assert str(leak.id) in {i["incident"]["incident_id"] for i in low["items"]}

    by_central = call(
        api, "central", "POST", override, {"priority_level": "HIGH", "reason": REASON}
    )
    assert by_central.status_code == 201
    clear = f"/incidents/{leak.id}/priority-override/clear"
    refused = call(api, "water_admin", "POST", clear, {"reason": "Not needed any more."})
    assert refused.status_code == 403 and refused.json()["error"]["code"] == "central_override"
    cleared = call(api, "central", "POST", clear, {"reason": "Not needed any more."})
    assert cleared.status_code == 200 and cleared.json()["active"] is False
    assert (
        call(api, "central", "POST", clear, {"reason": "Not needed any more."}).status_code == 404
    )
    assert count(session, PriorityOverride, PriorityOverride.cleared_at.is_(None)) == 0

    history = call(api, "central", "GET", f"/incidents/{leak.id}/priority-history").json()
    types = [c["change_type"] for c in history["changes"]]
    assert types[:3] == ["OVERRIDE_CLEARED", "OVERRIDE_SET", "OVERRIDE_SET"]
    assert "COMPUTED" in types
    assert [o["active"] for o in history["overrides"]] == [False, False]
    assert history["overrides"][1]["clear_reason"] == "Replaced by a new override."
    assert history["escalations"][0]["status"] == "ACKNOWLEDGED"
    assert history["current"]["override"] is None
    actions = set(session.scalars(select(AuditLog.action).where(AuditLog.entity_id == leak.id)))
    assert {
        "ESCALATION_ACKNOWLEDGED",
        "PRIORITY_OVERRIDDEN",
        "PRIORITY_OVERRIDE_CLEARED",
    } <= actions

    own = call(
        api,
        "power_admin",
        "POST",
        f"/incidents/{scene['outage'].id}/priority-override",
        {"priority_level": "LOW", "reason": REASON},
    )
    assert own.status_code == 403 and own.json()["error"]["code"] == "own_submission"
    closed = call(
        api,
        "central",
        "POST",
        f"/incidents/{scene['resolved'].id}/priority-override",
        {"priority_level": "LOW", "reason": REASON},
    )
    assert closed.status_code == 409 and closed.json()["error"]["code"] == "incident_closed"


def emergency_incident(session: Session, people: dict[str, User]) -> Incident:  # noqa: F811
    row = Incident(
        title="Cable in the water",
        description="A live wire fell into the flooded street; a pedestrian was injured.",
        incident_type="WATER_PIPELINE_LEAKAGE",
        department_id=department_id(session, "WATER"),
        reported_by=people["other_worker"].id,
        severity="MEDIUM",
        location=f"SRID=4326;POINT({LON} {LAT})",
    )
    session.add(row)
    session.flush()
    return row


def test_an_emergency_is_escalated_at_once_and_guards_overrides(
    api: TestClient,  # noqa: F811
    session: Session,
    scene: dict[str, Any],  # noqa: F811
    people: dict[str, User],  # noqa: F811
) -> None:
    row = emergency_incident(session, people)
    agent = api.app.state.decision_agent  # type: ignore[attr-defined]
    (created,) = agent.check_escalation(session, row.id)  # as after the automatic analysis
    assert created.level == "EMERGENCY" and created.trigger == EscalationTrigger.ANALYSIS
    assert created.visibility == f"DEPARTMENT:{row.department_id}"
    assert created.rules[0]["rule_id"] == "LIFE_THREAT_REPORTED"
    assert agent.check_escalation(session, row.id) == []  # no duplicate

    first = emergencies(api)["items"][0]  # EMERGENCY first
    assert first["incident"]["incident_id"] == str(row.id)
    assert first["escalation"]["human_safety_risk"] is True

    override = f"/incidents/{row.id}/priority-override"
    blocked = call(api, "central", "POST", override, {"priority_level": "LOW", "reason": REASON})
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "escalation_open"
    raised = call(
        api, "central", "POST", override, {"priority_level": "CRITICAL", "reason": REASON}
    )
    assert raised.status_code == 201
    path = f"/escalations/{first['escalation']['escalation_id']}/acknowledge"
    assert (
        call(api, "water_admin", "POST", path, {"note": "Power cut, area closed."}).status_code
        == 200
    )
    lowered = call(api, "central", "POST", override, {"priority_level": "LOW", "reason": REASON})
    assert lowered.status_code == 201

    # One OPEN escalation per incident, enforced by the database too.
    open_index = "uq_escalation_events_incident_id_open"
    with pytest.raises(IntegrityError, match=open_index), session.begin_nested():
        for _ in range(2):
            session.add(
                EscalationEvent(
                    incident_id=row.id,
                    level="URGENT",
                    trigger="PRIORITISATION",
                    rules=[],
                    priority_level="HIGH",
                    score=1,
                    visibility="CITY",
                    detail={},
                )
            )
        session.flush()


def test_priority_explanation(
    api: TestClient,  # noqa: F811
    scene: dict[str, Any],  # noqa: F811
) -> None:
    path = f"/incidents/{scene['leak'].id}/priority-explanation"
    missing = call(api, "central", "GET", path)
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "not_prioritised"
    body = prioritise(api)
    response = call(api, "central", "GET", path)
    assert response.status_code == 200, response.text
    explanation = response.json()
    assert explanation["run"]["run_id"] == body["run_id"]
    assert explanation["computed_level"] == explanation["effective_level"]
    points = [f["points"] for f in explanation["contributions"]]
    assert points == sorted(points, reverse=True)
    assert explanation["escalation_assessment"]["level"] == "URGENT"
    assert explanation["escalation"]["status"] == "OPEN"
    kinds = {(i["kind"], i["subject"]) for i in explanation["data_issues"]}
    assert ("MISSING", "Affected population") in kinds
    assert explanation["ai_explanation"]["status"] == "NOT_CONFIGURED"  # no GEMINI_API_KEY
    assert "not a probability" in explanation["summary"][0]
    skipped = call(api, "central", "GET", path, include_ai="false").json()
    assert skipped["ai_explanation"]["status"] == "NOT_REQUESTED"
    assert call(api, "power_admin", "GET", path).status_code == 403
    assert call(api, "water_admin", "GET", path).json()["error"]["code"] == "not_prioritised"


def test_database_refuses_an_override_without_a_reason(
    session: Session,
    scene: dict[str, Any],  # noqa: F811
    people: dict[str, User],  # noqa: F811
) -> None:
    with pytest.raises(IntegrityError, match="reason_given"), session.begin_nested():
        session.add(
            PriorityOverride(
                incident_id=scene["leak"].id,
                priority_level="LOW",
                reason="   short  ",
                overridden_by=people["central"].id,
                overridden_by_role="CENTRAL_ADMIN",
            )
        )
        session.flush()
