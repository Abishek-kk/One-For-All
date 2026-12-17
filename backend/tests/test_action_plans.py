"""Coordinated action plans (deterministic plan rules, priority sourcing, visibility, API checks).

No database and no AI: plans are built from decisions produced by the real central-agent rules
(decision_rules) with the stubbed GIS world of tests/test_decision_agent.py. The stored-plan
workflow (versions, approvals, notifications, 409 on approved plans) runs against PostgreSQL in
tests/integration/test_action_plans.py.

All records are fixture_data: hand-written incidents and planned works, OpenStreetMap-style and
simulated asset references from the decision-agent fixtures.
"""

import uuid
from datetime import timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth.dependencies import get_current_user
from app.db.session import get_db
from app.intelligence import plan_rules
from app.intelligence.plan_rules import (
    NO_RESOURCES,
    PlanInvalidError,
    PriorityInput,
    SubjectInput,
)
from app.models import ActionPlan
from app.models.enums import (
    DepartmentCode,
    EscalationStatus,
    PlanPrioritySource,
    PriorityLevel,
    RiskLevel,
    RoleCode,
    ScheduleTiming,
)
from app.schemas.action_plan import GenerateRequest, PlanDocument
from app.services import action_plan_service
from app.services.action_plan_service import Subject
from tests.auth_helpers import ELECTRICITY_ID, WATER_ID, make_user
from tests.test_decision_agent import (  # noqa: F401 (world is a fixture)
    INCIDENT_ID,
    NOW,
    WORK_ID,
    World,
    asset,
    decide,
    place,
    preflight,
    world,
)

pytestmark = pytest.mark.fixture_data

INCIDENT = SubjectInput(
    type="INCIDENT",
    id=INCIDENT_ID,
    reference="INC-000101",
    title="Burst water main",
    department="WATER",
)


def hospital_leak(world: World) -> dict[str, Any]:  # noqa: F811
    """Burst main by a transformer, a road and a hospital: Water, Roads, Electricity."""
    world.description = "Burst pipe flooding the road; water is near a transformer."
    world.assets = [
        asset("OSM-RD-1", "ROAD", "ROADS_TRAFFIC", distance=12),
        asset("OSM-TRF-1", "ELECTRICITY_ASSET", "ELECTRICITY", distance=30),
    ]
    world.places = [place("City General Hospital")]
    result, _, _ = decide(world)
    return result.model_dump(mode="json")


def by_id(plan: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {a["action_id"]: a for a in plan["actions"]}


# ------------------------------------------------------------------ building a plan


def test_incident_plan_orders_repair_after_electrical_safety(world: World) -> None:  # noqa: F811
    decision = hospital_leak(world)
    plan = plan_rules.build_plan(
        decision, INCIDENT, plan_rules.priority_from_decision(decision), now=NOW
    )
    PlanDocument.model_validate(plan)  # the stored shape

    actions = by_id(plan)
    electricity = next(a for a in plan["actions"] if a["department"] == "ELECTRICITY")
    repair = next(
        a for a in plan["actions"] if a["department"] == "WATER" and a["kind"] == "CONTAIN"
    )
    assert electricity["action_id"] in repair["depends_on"]
    assert repair["sequence"] > electricity["sequence"]
    assert repair["stage"] > electricity["stage"]
    assert plan["execution_order"] == [a["action_id"] for a in plan["actions"]]
    assert sorted(plan["execution_order"]) == sorted(actions)
    # Every dependency comes earlier in the suggested order.
    for action in plan["actions"]:
        for dep in action["depends_on"]:
            assert actions[dep]["sequence"] < action["sequence"]
    # Central coordination actions are never field tasks.
    for action in plan["actions"]:
        assert action["executable"] == (action["department"] != "CENTRAL_COORDINATION")


def test_only_departments_supported_by_the_analysis_take_part(world: World) -> None:  # noqa: F811
    decision = hospital_leak(world)
    plan = plan_rules.build_plan(
        decision, INCIDENT, plan_rules.priority_from_decision(decision), now=NOW
    )
    departments = {d["department"]: d for d in plan["participating_departments"]}
    involved = {d["department"] for d in decision["involved_departments"]}
    assert set(departments) == involved  # nothing added beyond the agent's involvement
    assert departments["WATER"]["role"] == "PRIMARY"
    assert "WASTE_MANAGEMENT" not in departments  # not all four automatically
    for code, entry in departments.items():
        owned = [a["action_id"] for a in plan["actions"] if a["department"] == code]
        assert entry["action_ids"] == owned


def test_without_prioritisation_the_risk_level_is_used_and_labelled(world: World) -> None:  # noqa: F811
    decision = hospital_leak(world)
    plan = plan_rules.build_plan(
        decision, INCIDENT, plan_rules.priority_from_decision(decision), now=NOW
    )
    priority = plan["recommended_priority"]
    assert priority["source"] == "DECISION_RISK"
    assert priority["level"] == plan_rules.RISK_TO_LEVEL[RiskLevel(decision["risk_level"])]
    assert "risk level" in plan["priority_explanation"]
    assert any("not been ranked" in w for w in plan["validation"]["warnings"])


def test_policy_response_target_schedules_never_assume_resources(world: World) -> None:  # noqa: F811
    decision = hospital_leak(world)
    ranked = PriorityInput(
        level=PriorityLevel.CRITICAL,
        source=PlanPrioritySource.PRIORITISATION,
        reasons=["Ranked 1 of 3: life safety near a hospital."],
        rank=1,
        score=71.5,
        run_id=uuid.uuid4(),
    )
    plan = plan_rules.build_plan(decision, INCIDENT, ranked, now=NOW)
    schedule = plan["proposed_schedule"]
    assert schedule["basis"] == "POLICY_RESPONSE_TARGET"
    assert schedule["response_target_hours"] == 1
    respond_by = (NOW + timedelta(hours=1)).isoformat().replace("+00:00", "Z")
    assert schedule["respond_by"] == respond_by
    assert any("not confirmed crew bookings" in n for n in schedule["notes"])
    timings = {a["schedule"]["timing"] for a in plan["actions"]}
    assert timings <= {t.value for t in ScheduleTiming}
    for action in plan["actions"]:
        sched = action["schedule"]
        assert sched["after_actions"] == action["depends_on"]
        if sched["timing"] == "TO_BE_SCHEDULED":
            assert sched["target_by"] is None
    assert plan["resources"]["status"] == "UNKNOWN"
    assert any(m["item"] == NO_RESOURCES for m in plan["missing_information"])
    assert plan["recommended_priority"]["rank"] == 1
    assert not any("not been ranked" in w for w in plan["validation"]["warnings"])


def test_override_and_escalation_make_an_emergency_plan(world: World) -> None:  # noqa: F811
    decision = hospital_leak(world)
    override = PriorityInput(
        level=PriorityLevel.CRITICAL,
        source=PlanPrioritySource.OVERRIDE,
        reasons=[],
        override_reason="Hospital confirmed its supply is affected.",
        escalation_level="EMERGENCY",
    )
    plan = plan_rules.build_plan(decision, INCIDENT, override, now=NOW)
    priority = plan["recommended_priority"]
    assert priority["emergency"] is True
    assert priority["reasons"][0].startswith("Emergency")
    assert "Hospital confirmed" in priority["reasons"][1]
    assert "administrator's override" in plan["priority_explanation"]


def test_conflict_options_become_alternatives_and_risks(world: World) -> None:  # noqa: F811
    decision = hospital_leak(world)
    plan = plan_rules.build_plan(
        decision, INCIDENT, plan_rules.priority_from_decision(decision), now=NOW
    )
    conflicts = decision["conflicts"]
    assert conflicts
    assert len(plan["alternatives"]) == sum(len(c["options"]) for c in conflicts)
    for conflict in conflicts:
        chosen = [
            a
            for a in plan["alternatives"]
            if a["conflict_id"] == conflict["conflict_id"] and a["recommended"]
        ]
        assert [a["alternative_id"] for a in chosen] == [
            f"{conflict['conflict_id']}-{conflict['recommended_option_id']}"
        ]
    risks = plan["risks_and_precautions"]
    assert risks[0]["description"].startswith(f"Risk level {decision['risk_level']}")
    assert all(r["source"] == "RULE" for r in risks)  # no Gemini in this run
    assert plan["generation"]["ai_summary"] is None


def test_ai_cautions_are_labelled_and_cannot_add_actions(world: World) -> None:  # noqa: F811
    decision = hospital_leak(world)
    decision["ai_explanation"] = {
        **decision["ai_explanation"],
        "status": "SUCCEEDED",
        "summary": "Electricity makes the area safe before Water repairs.",
        "cautions": ["Data is not verified."],
    }
    plan = plan_rules.build_plan(
        decision, INCIDENT, plan_rules.priority_from_decision(decision), now=NOW
    )
    ai = [r for r in plan["risks_and_precautions"] if r["source"] == "AI"]
    assert [r["description"] for r in ai] == ["Data is not verified."]
    assert plan["generation"]["ai_summary"].startswith("Electricity")
    assert len(plan["actions"]) == len(decision["recommended_actions"])


def test_planned_work_plan_uses_the_recorded_window() -> None:
    decision = preflight().model_dump(mode="json")
    start, end = NOW + timedelta(days=3), NOW + timedelta(days=5)
    work = SubjectInput(
        type="PLANNED_WORK",
        id=WORK_ID,
        reference="PW-000101",
        title="Anna Salai resurfacing",
        department="ROADS_TRAFFIC",
        planned_start=start,
        planned_end=end,
    )
    plan = plan_rules.build_plan(
        decision, work, plan_rules.priority_from_decision(decision), now=NOW
    )
    assert plan["proposed_schedule"]["basis"] == "PLANNED_WORK_WINDOW"
    for action in plan["actions"]:
        sched = action["schedule"]
        if action["kind"] in plan_rules.BEFORE_WORK_KINDS:
            assert sched["timing"] == "BEFORE_WORK_START"
        else:
            assert sched["timing"] == "DURING_WORK_WINDOW"
    assert not any("already passed" in w for w in plan["validation"]["warnings"])

    late = plan_rules.build_plan(
        decision,
        work,
        plan_rules.priority_from_decision(decision),
        now=start + timedelta(hours=1),
    )
    assert any("already passed" in w for w in late["validation"]["warnings"])


# --------------------------------------------------------------------- validation


def _action(action_id: str, *deps: str, priority: str = "HIGH", kind: str = "VERIFY") -> dict:
    return {"action_id": action_id, "depends_on": list(deps), "priority": priority, "kind": kind}


def test_order_runs_independent_actions_in_parallel_stages() -> None:
    order, stage = plan_rules.order_actions(
        [
            _action("A01", priority="MEDIUM"),
            _action("A02", priority="IMMEDIATE", kind="ESCALATE"),
            _action("A03", "A01", "A02"),
            _action("A04", "A03", priority="LOW", kind="INFORM"),
        ]
    )
    assert order == ["A02", "A01", "A03", "A04"]  # most urgent first among the ready ones
    assert stage == {"A01": 1, "A02": 1, "A03": 2, "A04": 3}


@pytest.mark.parametrize(
    ("actions", "message"),
    [
        ([_action("A01", "A01")], "depends on itself"),
        ([_action("A01", "A09")], "unknown action A09"),
        ([_action("A01", "A02"), _action("A02", "A01")], "cycle"),
    ],
)
def test_invalid_dependencies_are_refused(actions: list[dict], message: str) -> None:
    with pytest.raises(PlanInvalidError) as exc:
        plan_rules.order_actions(actions)
    assert message in str(exc.value)


def test_finalise_refuses_duplicate_ids_and_adds_new_departments(world: World) -> None:  # noqa: F811
    decision = hospital_leak(world)
    plan = plan_rules.build_plan(
        decision, INCIDENT, plan_rules.priority_from_decision(decision), now=NOW
    )
    # An administrator gives Waste an action: Waste joins the plan as COORDINATING.
    edited = {**plan, "actions": [dict(a) for a in plan["actions"]]}
    edited["actions"][-1]["department"] = "WASTE_MANAGEMENT"
    edited["actions"][-1]["source"] = "ADMINISTRATOR"
    result = plan_rules.finalise(edited, NOW)
    waste = next(
        d for d in result["participating_departments"] if d["department"] == "WASTE_MANAGEMENT"
    )
    assert waste["role"] == "COORDINATING" and waste["action_ids"]

    duplicate = {**plan, "actions": [dict(a) for a in plan["actions"]]}
    duplicate["actions"].append({**duplicate["actions"][0], "depends_on": []})
    with pytest.raises(PlanInvalidError, match="Duplicate action IDs"):
        plan_rules.finalise(duplicate, NOW)


def test_validate_reports_errors_and_warnings(world: World) -> None:  # noqa: F811
    decision = hospital_leak(world)
    plan = PlanDocument.model_validate(
        plan_rules.build_plan(
            decision, INCIDENT, plan_rules.priority_from_decision(decision), now=NOW
        )
    ).model_dump(mode="python")
    plan["participating_departments"] = [
        d for d in plan["participating_departments"] if d["department"] != "ELECTRICITY"
    ]
    plan["recommended_priority"]["emergency"] = True
    for action in plan["actions"]:
        action["priority"] = "HIGH"
    checked = plan_rules.validate(plan, NOW)
    assert any("ELECTRICITY, which is not a participating" in e for e in checked.errors)
    assert "Emergency plan without an IMMEDIATE action." in checked.warnings

    assert plan_rules.validate({**plan, "actions": []}, NOW).errors[0] == (
        "The plan has no actions."
    )


# --------------------------------------------------------------------- priority source


def _subject() -> Subject:
    return Subject(
        incident_id=INCIDENT_ID, planned_work_id=None, department_id=WATER_ID, facts=INCIDENT
    )


def _patch_priority(
    monkeypatch: pytest.MonkeyPatch,
    *,
    override: Any = None,
    entry: Any = None,
    escalation: Any = None,
) -> None:
    from app.intelligence import escalation as module

    monkeypatch.setattr(
        module, "active_overrides", lambda s, ids: {INCIDENT_ID: override} if override else {}
    )
    monkeypatch.setattr(module, "latest_entry", lambda s, v, i: entry)
    monkeypatch.setattr(
        module,
        "latest_escalations",
        lambda s, ids: {INCIDENT_ID: escalation} if escalation else {},
    )


DECISION = {"risk_level": "MEDIUM", "risk_explanation": "Moderate."}
ENTRY = SimpleNamespace(
    rank=2,
    score=48.0,
    run_id=uuid.uuid4(),
    effective_level=PriorityLevel.HIGH,
    result={"ranking_reason": "Second: near a school.", "reasoning": ["Severity HIGH."]},
)


def test_priority_prefers_override_then_prioritisation_then_risk(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    admin = make_user(RoleCode.CENTRAL_ADMIN)
    _patch_priority(monkeypatch)
    fallback = action_plan_service.current_priority(None, admin, _subject(), DECISION)  # type: ignore[arg-type]
    assert (fallback.source, fallback.level) == ("DECISION_RISK", PriorityLevel.MEDIUM)

    _patch_priority(monkeypatch, entry=ENTRY)
    ranked = action_plan_service.current_priority(None, admin, _subject(), DECISION)  # type: ignore[arg-type]
    assert (ranked.source, ranked.level, ranked.rank) == ("PRIORITISATION", PriorityLevel.HIGH, 2)
    assert ranked.reasons[0] == "Second: near a school."

    override = SimpleNamespace(priority_level=PriorityLevel.CRITICAL, reason="Hospital affected.")
    escalated = SimpleNamespace(level="EMERGENCY", status=EscalationStatus.OPEN)
    _patch_priority(monkeypatch, override=override, entry=ENTRY, escalation=escalated)
    chosen = action_plan_service.current_priority(None, admin, _subject(), DECISION)  # type: ignore[arg-type]
    assert (chosen.source, chosen.level) == ("OVERRIDE", PriorityLevel.CRITICAL)
    assert chosen.override_reason == "Hospital affected."
    assert chosen.escalation_level == "EMERGENCY"


def test_planned_work_is_never_ranked_against_incidents() -> None:
    work = Subject(
        incident_id=None, planned_work_id=WORK_ID, department_id=WATER_ID, facts=INCIDENT
    )
    result = action_plan_service.current_priority(
        None,  # type: ignore[arg-type]
        make_user(RoleCode.CENTRAL_ADMIN),
        work,
        {"risk_level": "LOW", "risk_explanation": "Minor."},
    )
    assert (result.source, result.level) == ("DECISION_RISK", PriorityLevel.LOW)


# --------------------------------------------------------------------------- visibility


def test_department_admins_see_plans_their_department_takes_part_in() -> None:
    plan = ActionPlan(participating_departments=["WATER", "ROADS_TRAFFIC"])
    assert action_plan_service.can_see(make_user(RoleCode.CENTRAL_ADMIN), plan)
    assert action_plan_service.can_see(make_user(RoleCode.DEPARTMENT_ADMIN), plan)  # Water
    power = make_user(RoleCode.DEPARTMENT_ADMIN, department_id=ELECTRICITY_ID)
    assert power.department_code is DepartmentCode.ELECTRICITY
    assert not action_plan_service.can_see(power, plan)
    assert not action_plan_service.can_see(make_user(RoleCode.FIELD_WORKER), plan)
    inactive = make_user(RoleCode.CENTRAL_ADMIN, is_active=False)
    assert not action_plan_service.can_see(inactive, plan)


# ---------------------------------------------------------------------------------- API

ID = uuid.uuid4()
CALLS = [
    ("POST", "/api/v1/action-plans/generate", {"incident_id": str(ID)}),
    ("GET", "/api/v1/action-plans", None),
    ("GET", f"/api/v1/action-plans/{ID}", None),
    ("GET", f"/api/v1/action-plans/{ID}/history", None),
]


@pytest.mark.parametrize(("method", "path", "body"), CALLS)
def test_requires_authentication(client: TestClient, method: str, path: str, body: Any) -> None:
    assert client.request(method, path, json=body).status_code == 401


@pytest.mark.parametrize(("method", "path", "body"), CALLS)
def test_field_workers_are_refused(
    app: FastAPI, client: TestClient, method: str, path: str, body: Any
) -> None:
    app.dependency_overrides[get_current_user] = lambda: make_user(RoleCode.FIELD_WORKER)
    response = client.request(method, path, json=body)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


@pytest.mark.parametrize(
    "body",
    [{}, {"incident_id": str(ID), "planned_work_id": str(ID)}, {"incident_id": "not-a-uuid"}],
)
def test_generate_needs_exactly_one_subject(app: FastAPI, client: TestClient, body: dict) -> None:
    app.dependency_overrides[get_current_user] = lambda: make_user(RoleCode.CENTRAL_ADMIN)
    app.dependency_overrides[get_db] = lambda: None
    assert client.post("/api/v1/action-plans/generate", json=body).status_code == 422


def test_generate_request_schema() -> None:
    assert GenerateRequest(incident_id=ID).planned_work_id is None
    with pytest.raises(ValueError, match="exactly one"):
        GenerateRequest()
