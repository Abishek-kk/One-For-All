"""Central decision agent (UrbanATCDecisionAgent), Phase 11.

Gemini is MOCKED and the database is stubbed (as in test_intelligence_service.py): the real
incident intelligence pipeline, cascade rules, decision engine and Pydantic validation run;
PostGIS queries are replaced by fixed nearby-infrastructure lists. Real PostGIS runs are in
tests/integration/test_decision_agent.py.
"""

import inspect
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.endpoints import decision_agent as decision_endpoint
from app.api.v1.endpoints.urban_state import get_dependencies
from app.auth.dependencies import get_current_user
from app.core.exceptions import PermissionDeniedError
from app.db.session import get_db
from app.gis import queries
from app.gis.dependencies import Dependency
from app.intelligence import decision_agent, decision_explainer, decision_rules, service
from app.intelligence.decision_agent import UrbanATCDecisionAgent
from app.intelligence.decision_explainer import (
    DecisionNarrative,
    GeminiDecisionExplainer,
    build_explainer,
)
from app.intelligence.gemini import InterpreterUnavailableError
from app.main import create_app
from app.models import AgentDecision, AuditLog, IncidentAnalysis
from app.models.enums import (
    ApprovalDecision,
    DecisionType,
    DepartmentCode,
    RelationshipBasis,
    RelationshipType,
    RoleCode,
)
from app.schemas.decision_agent import DecisionResult
from app.services import (
    dependency_graph,
    impact_service,
    incident_service,
    planned_work_service,
    urban_state,
)
from tests.auth_helpers import ELECTRICITY_ID, WATER_ID, make_user
from tests.conftest import make_settings
from tests.test_intelligence_automatic import fake_incident

NOW = datetime.now(UTC)
INCIDENT_ID = uuid.uuid4()
WORK_ID = uuid.uuid4()
FULL_COVERAGE = {d.value: {"OPENSTREETMAP": 10, "OFFICIAL:CITY": 5} for d in DepartmentCode}
DEPT_IDS = {
    "WATER": WATER_ID,
    "ROADS_TRAFFIC": uuid.UUID(int=3),
    "ELECTRICITY": ELECTRICITY_ID,
    "WASTE_MANAGEMENT": uuid.UUID(int=4),
}


def dept(code: str) -> dict[str, Any]:
    return {"id": DEPT_IDS[code], "code": code, "name": decision_rules.DEPARTMENT_NAMES[code]}


def asset(
    ref: str,
    category: str,
    department: str,
    *,
    distance: float = 25.0,
    source: str = "OPENSTREETMAP",
    simulated: bool = False,
) -> dict[str, Any]:
    status = "SIMULATED" if simulated else "UNVERIFIED"
    return {
        "entity_id": uuid.uuid5(uuid.NAMESPACE_DNS, ref),
        "entity_type": "INFRASTRUCTURE_ASSET",
        "reference": ref,
        "name": f"[SIMULATED] {ref}" if simulated else ref.replace("-", " ").title(),
        "category": category,
        "department": dept(department),
        "data_source": "SIMULATED" if simulated else source,
        "verification_status": "UNVERIFIED",
        "reliability": {"status": status, "simulated": simulated, "reasons": ["test"]},
        "relationship_type": "SPATIAL_PROXIMITY",
        "distance_meters": distance,
        "explanation": f"About {distance:.0f} m away. Spatial proximity only.",
        "location": {"latitude": 13.08, "longitude": 80.27},
    }


def place(name: str, category: str = "HOSPITAL", distance: float = 150.0) -> dict[str, Any]:
    return {
        "entity_id": uuid.uuid5(uuid.NAMESPACE_DNS, name),
        "entity_type": "PLACE",
        "reference": f"osm:node/{abs(hash(name)) % 10_000}",
        "name": name,
        "category": category,
        "department": None,
        "data_source": "OPENSTREETMAP",
        "verification_status": "UNVERIFIED",
        "reliability": {"status": "UNVERIFIED", "simulated": False, "reasons": ["map"]},
        "distance_meters": distance,
        "explanation": f"About {distance:.0f} m away. Proximity only.",
    }


class FakeSession:
    def __init__(self) -> None:
        self.added: list[Any] = []
        self.commits = 0

    def add(self, row: Any) -> None:
        self.added.append(row)

    def commit(self) -> None:
        self.commits += 1

    def scalars(self, statement: Any) -> Any:  # no stored interpretation to reuse
        return SimpleNamespace(first=lambda: None)

    def of(self, kind: type) -> list[Any]:
        return [row for row in self.added if isinstance(row, kind)]


class FakeExplainer:
    model_name = "gemini-test"

    def __init__(self, outcome: Any = None) -> None:
        self.outcome, self.facts = outcome, None

    def explain(self, facts: dict[str, Any]) -> DecisionNarrative:
        self.facts = facts
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome or DecisionNarrative(
            summary="Water leads; Electricity makes the area safe first.",
            action_rationales=[
                {"action_id": "A01", "rationale": "Verification comes first."},
                {"action_id": "A99", "rationale": "Invented action."},
            ],
            cautions=["Data is not verified."],
        )


class World:
    """The incident, nearby data and activities the stubbed queries return."""

    def __init__(self) -> None:
        self.department = "WATER"
        self.incident_type = "WATER_PIPELINE_LEAKAGE"
        self.title = "Burst water main"
        self.description = "Water gushing from a burst pipe, flooding the road surface."
        self.severity = "HIGH"
        self.situation = "ONGOING"
        self.reliability = "UNVERIFIED"
        self.assets: list[dict[str, Any]] = []
        self.places: list[dict[str, Any]] = []
        self.dependents: list[dict[str, Any]] = []
        self.activities: list[dict[str, Any]] = []
        self.coverage: dict[str, dict[str, int]] = FULL_COVERAGE

    def incident(self) -> SimpleNamespace:
        return SimpleNamespace(
            id=INCIDENT_ID,
            incident_number="INC-000101",
            title=self.title,
            description=self.description,
            department=SimpleNamespace(
                code=DepartmentCode(self.department),
                name=decision_rules.DEPARTMENT_NAMES[self.department],
            ),
            department_id=DEPT_IDS[self.department],
            incident_type=self.incident_type,
            severity=self.severity,
            situation=self.situation,
            location_description="Near the bus stop",
            location=object(),
            evidence=[1],
            reported_at=NOW,
            reported_by=uuid.uuid4(),
        )

    def record(self) -> dict[str, Any]:
        return {
            "entity_id": INCIDENT_ID,
            "entity_type": "INCIDENT",
            "reference": "INC-000101",
            "department": dept(self.department),
            "data_source": "FIELD_REPORT",
            "last_updated": NOW,
            "reliability": {
                "status": self.reliability,
                "simulated": False,
                "reasons": ["Field report"],
            },
        }


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> World:
    w = World()
    monkeypatch.setattr(incident_service, "get_visible", lambda s, u, i: w.incident())
    monkeypatch.setattr(
        impact_service,
        "potential_impacts",
        lambda *a, **k: {
            "incident": w.record(),
            "nearby_infrastructure": w.assets,
            "nearby_important_places": w.places,
            "omitted_relationships": 0,
            "location_available": True,
            "search": {"asset_radius_m": 200, "place_radius_m": 500},
        },
    )
    monkeypatch.setattr(urban_state, "records_for", lambda *a, **k: list(w.dependents))
    monkeypatch.setattr(dependency_graph, "load_center", lambda s, u, i: ({}, None))
    monkeypatch.setattr(decision_agent, "nearby_activities", lambda *a, **k: list(w.activities))
    monkeypatch.setattr(decision_agent, "dataset_coverage", lambda s, u: w.coverage)
    return w


def decide(
    world: World,
    *,
    user: Any = None,
    explainer: Any = None,
    dependencies: list[Dependency] | None = None,
    session: FakeSession | None = None,
) -> tuple[DecisionResult, AgentDecision, FakeSession]:
    session = session or FakeSession()
    agent = UrbanATCDecisionAgent(interpreter=None, explainer=explainer)
    row = agent.decide_incident(
        session,  # type: ignore[arg-type]
        user or make_user(RoleCode.CENTRAL_ADMIN),
        INCIDENT_ID,
        dependencies=dependencies or [],
    )
    return DecisionResult.model_validate(row.decision_result), row, session


def roles(result: DecisionResult) -> dict[str, str]:
    return {str(d.department): d.role for d in result.involved_departments}


def actions_for(result: DecisionResult, department: str) -> list[Any]:
    return [a for a in result.recommended_actions if a.department == department]


def conflict(result: DecisionResult, rule_id: str) -> Any:
    return next(c for c in result.conflicts if c.rule_id == rule_id)


# ------------------------------------------------------------------ 1. one central agent


def test_exactly_one_central_agent_is_initialised_for_all_departments() -> None:
    app = create_app(make_settings(GEMINI_API_KEY="test-key"))
    agent = app.state.decision_agent
    assert isinstance(agent, UrbanATCDecisionAgent)
    assert agent.interpreter is app.state.incident_interpreter  # reuses Phase 09 Gemini step
    assert agent.explainer is app.state.decision_explainer
    assert set(agent.DEPARTMENTS) == set(DepartmentCode)
    # One agent class; incidents and planned work are methods of the same agent.
    agent_classes = [
        name
        for module in (decision_agent, decision_rules, decision_explainer)
        for name, obj in inspect.getmembers(module, inspect.isclass)
        if name.endswith("Agent") and obj.__module__ == module.__name__
    ]
    assert agent_classes == ["UrbanATCDecisionAgent"]
    assert callable(agent.decide_incident) and callable(agent.analyze_planned_work)
    assert "Never executes" in agent.identity["role"]


def test_without_gemini_key_the_agent_still_runs_rule_based() -> None:
    app = create_app(make_settings())
    assert app.state.decision_explainer is None
    assert isinstance(app.state.decision_agent, UrbanATCDecisionAgent)


# ------------------------------------------------------- 2-5. the four departments' incidents


def test_water_leak_coordinates_roads_and_electricity_when_evidence_supports_it(
    world: World,
) -> None:
    world.description = "Water gushing from a burst pipe, flooding the road next to a transformer."
    world.assets = [
        asset("OSM-RD-1", "ROAD", "ROADS_TRAFFIC", distance=12),
        asset("OSM-TRF-1", "ELECTRICITY_ASSET", "ELECTRICITY", distance=30),
    ]
    result, row, session = decide(world)

    assert result.primary_department == "WATER"
    assert roles(result) == {
        "WATER": "PRIMARY",
        "ELECTRICITY": "COORDINATING",
        "ROADS_TRAFFIC": "COORDINATING",
    }
    water = actions_for(result, "WATER")
    assert water[0].kind == "VERIFY" and "field team" in water[0].action  # field verification
    electricity = actions_for(result, "ELECTRICITY")
    assert len(electricity) == 1
    assert electricity[0].priority == "IMMEDIATE"
    assert electricity[0].priority_rule == "LIFE_SAFETY"
    assert "Osm Trf 1" in electricity[0].action
    assert electricity[0].evidence_refs  # every action points at its evidence
    assert any("transformer" in e for e in electricity[0].supporting_evidence)
    roads = actions_for(result, "ROADS_TRAFFIC")
    assert any("road disruption" in a.action for a in roads)
    assert result.risk_level == "HIGH"
    assert result.source_analysis_id == session.of(IncidentAnalysis)[0].id  # built on Phase 09


def test_water_leak_without_electrical_evidence_does_not_involve_electricity(
    world: World,
) -> None:
    world.description = "Water leaking from a pipe near the bus stop."
    world.assets = [asset("OSM-TRF-1", "ELECTRICITY_ASSET", "ELECTRICITY", distance=30)]
    result, _, _ = decide(world)

    assert "ELECTRICITY" not in roles(result)  # nearby is not involved
    assert actions_for(result, "ELECTRICITY") == []
    unknown = [i for i in result.unknown_impacts if i.department == "ELECTRICITY"]
    assert unknown and unknown[0].source == "RULE"
    verify = actions_for(result, "WATER")[0]
    assert "Osm Trf 1" in (verify.verification_requirement or "")  # checked while on site


def test_road_excavation_asks_water_to_mark_buried_pipes(world: World) -> None:
    world.department, world.incident_type = "ROADS_TRAFFIC", "ROADS_EXCAVATION"
    world.title, world.description = "Unmarked trench", "Excavation trench dug across the lane."
    world.assets = [asset("CMW-PIPE-7", "WATER_PIPELINE", "WATER", source="OFFICIAL:CMWSSB")]
    result, _, _ = decide(world)

    assert result.primary_department == "ROADS_TRAFFIC"
    assert result.incident_understanding.category == "ROAD_EXCAVATION"
    assert roles(result)["WATER"] == "COORDINATING"
    water = actions_for(result, "WATER")
    assert water[0].kind == "PROTECT"
    assert "Locate and mark" in water[0].action
    own = [a.action for a in actions_for(result, "ROADS_TRAFFIC")]
    assert any("authorised planned work" in a for a in own)  # department playbook


def test_power_outage_checks_dependent_water_assets_and_orders_restoration(
    world: World,
) -> None:
    world.department, world.incident_type = "ELECTRICITY", "POWER_OUTAGE"
    world.title = "Area power outage"
    world.description = "Transformer tripped, no electricity in the whole street."
    trf = asset("OFF-TRF-1", "ELECTRICITY_ASSET", "ELECTRICITY", source="OFFICIAL:TNEB")
    pump = asset("OFF-PS-1", "WATER_ASSET", "WATER", source="OFFICIAL:CMWSSB", distance=60)
    tank = asset("OFF-TANK-1", "WATER_ASSET", "WATER", source="OFFICIAL:CMWSSB", distance=900)
    world.assets = [trf, pump]
    world.dependents = [tank]
    deps = [
        Dependency(
            "OFF-TANK-1", "OFF-TRF-1", "POWER_SUPPLY", RelationshipBasis.CONFIRMED, "Feeder map 7"
        )
    ]
    result, _, _ = decide(world, dependencies=deps)

    assert result.primary_department == "ELECTRICITY"
    assert roles(result)["WATER"] == "COORDINATING"
    water = " ".join(a.action for a in actions_for(result, "WATER"))
    assert "Off Ps 1" in water  # rule: pumps near the outage
    assert "Off Tank 1" in water  # declared, confirmed dependency
    chain = next(i for i in result.potential_impacts if i.source == "DEPENDENCY_CONFIG")
    assert chain.entity_reference == "OFF-TANK-1"
    restoration = conflict(result, "RESTORATION_ORDER_VS_DEPENDENTS")
    assert restoration.recommended_option_id == "O1"


def test_waste_overflow_coordinates_drainage_and_traffic(world: World) -> None:
    world.department, world.incident_type = "WASTE_MANAGEMENT", "WASTE_GARBAGE_OVERFLOW"
    world.title = "Overflowing bins"
    world.description = "Garbage overflowing the bins and blocking the drain at the junction."
    world.severity, world.situation = "MEDIUM", "ONGOING"
    world.assets = [
        asset("CITY-DRN-3", "DRAINAGE", "WATER", source="OFFICIAL:CITY", distance=8),
        asset("OSM-RD-9", "ROAD", "ROADS_TRAFFIC", distance=5),
    ]
    result, _, _ = decide(world)

    assert result.primary_department == "WASTE_MANAGEMENT"
    assert roles(result) == {
        "WASTE_MANAGEMENT": "PRIMARY",
        "ROADS_TRAFFIC": "COORDINATING",
        "WATER": "COORDINATING",
    }
    assert any("clearance" in a.action for a in actions_for(result, "WASTE_MANAGEMENT"))
    assert any("blockage" in a.action for a in actions_for(result, "WATER"))
    zone = conflict(result, "WORK_ZONE_VS_TRAFFIC")
    assert zone.recommended_option_id == "O1"  # partial closure: nothing above SCHEDULE lost


# ------------------------------------------------------- 6. cross-department + facilities


def test_hospital_nearby_protects_access_and_sequences_repair_after_electrical_safety(
    world: World,
) -> None:
    world.description = "Burst pipe flooding the road; water is near a transformer."
    world.assets = [
        asset("OSM-RD-1", "ROAD", "ROADS_TRAFFIC", distance=12),
        asset("OSM-TRF-1", "ELECTRICITY_ASSET", "ELECTRICITY", distance=30),
    ]
    world.places = [place("City General Hospital")]
    result, _, _ = decide(world)

    central = actions_for(result, "CENTRAL_COORDINATION")
    facility = next(a for a in central if a.kind == "PROTECT")
    assert facility.priority == "HIGH"
    assert "City General Hospital" in facility.action

    safety = conflict(result, "REPAIR_VS_ELECTRICAL_SAFETY")
    assert safety.recommended_option_id == "O1"  # Electricity first: life safety outranks
    assert safety.requires_human_review
    electricity_id = actions_for(result, "ELECTRICITY")[0].action_id
    repair = next(a for a in actions_for(result, "WATER") if a.kind == "CONTAIN")
    assert electricity_id in repair.depends_on

    zone = conflict(result, "WORK_ZONE_VS_TRAFFIC")
    full = next(o for o in zone.options if o.option_id == "O2")
    assert "CRITICAL_FACILITIES" in full.compromises
    assert zone.recommended_option_id == "O1"
    assert "not an optimisation" in zone.resolution_explanation
    assert any("life safety or critical facilities" in r for r in result.human_review_reasons)


def test_overlapping_planned_work_is_held_until_the_incident_is_assessed(world: World) -> None:
    world.activities = [
        {
            "entity_type": "PLANNED_WORK",
            "entity_id": uuid.uuid4(),
            "reference": "PW-000007",
            "title": "Road resurfacing",
            "category": "RESURFACING",
            "department": "ROADS_TRAFFIC",
            "status": "APPROVED",
            "severity": None,
            "distance_meters": 40.0,
            "planned_start": NOW,
            "planned_end": NOW + timedelta(days=2),
            "reliability_status": "VERIFIED",
        }
    ]
    result, _, _ = decide(world)

    overlap = conflict(result, "PLANNED_WORK_OVERLAPS_INCIDENT")
    assert overlap.recommended_option_id == "O1"
    assert set(overlap.departments) == {"WATER", "ROADS_TRAFFIC"}
    hold = next(a for a in actions_for(result, "ROADS_TRAFFIC") if a.kind == "SCHEDULE")
    assert "PW-000007" in hold.action
    assert result.overlapping_activities[0].reference == "PW-000007"


# ---------------------------------------------------------------- 8. conflict resolution


def test_choose_option_is_lexicographic_by_priority_and_says_so() -> None:
    options = [
        {"option_id": "O1", "description": "", "protects": [], "compromises": ["LIFE_SAFETY"]},
        {
            "option_id": "O2",
            "description": "",
            "protects": [],
            "compromises": ["INCIDENT_CONTAINMENT", "SCHEDULE_CONVENIENCE"],
        },
        {
            "option_id": "O3",
            "description": "",
            "protects": [],
            "compromises": ["INCIDENT_CONTAINMENT"],
        },
    ]
    best, explanation = decision_rules.choose_option(options)
    assert best["option_id"] == "O3"  # same top compromise as O2, but fewer
    assert "O1 compromises LIFE_SAFETY (rank 1)" in explanation
    assert "not an optimisation" in explanation
    tie = [dict(options[2], option_id="A"), dict(options[2], option_id="B")]
    assert decision_rules.choose_option(tie)[0]["option_id"] == "A"  # ties: listed first
    assert [r["criterion"] for r in decision_rules.priority_rules()][0] == "LIFE_SAFETY"


def test_emergency_is_escalated_for_immediate_review(world: World) -> None:
    world.severity = "CRITICAL"
    world.description = "Burst pipe; live wire in the water, a person got a shock."
    result, row, _ = decide(world)

    first = result.recommended_actions[0]
    assert first.kind == "ESCALATE" and first.priority == "IMMEDIATE"
    assert first.department == "CENTRAL_COORDINATION"
    assert result.immediate_review_required and row.immediate_review_required
    assert result.risk_level in ("HIGH", "CRITICAL")


# ------------------------------------------------------- 9-10. missing and simulated data


def test_missing_datasets_and_limited_access_are_reported(world: World) -> None:
    world.coverage = {
        "WATER": {"OPENSTREETMAP": 3},
        "ROADS_TRAFFIC": {"OPENSTREETMAP": 30},
        "ELECTRICITY": {"SIMULATED": 12},
    }
    world.assets = []
    result, row, _ = decide(world, user=make_user(RoleCode.DEPARTMENT_ADMIN))

    missing = {m.item: m.kind for m in result.missing_information}
    assert any(
        "Electricity infrastructure dataset: only SIMULATED" in item and kind == "DATASET"
        for item, kind in missing.items()
    )
    assert any("Waste Management infrastructure dataset: no records" in i for i in missing)
    assert any("Mapped infrastructure near the incident" in i for i in missing)
    assert any(kind == "ACCESS" for kind in missing.values())
    assert result.data_reliability.overall == "INSUFFICIENT_DATA"
    assert row.visibility == f"DEPARTMENT:{WATER_ID}"


def test_simulated_assets_are_never_treated_as_verified(world: World) -> None:
    world.description = "Burst pipe flooding the street next to the transformer."
    world.assets = [asset("SIM-ELE-TRF-002", "ELECTRICITY_ASSET", "ELECTRICITY", simulated=True)]
    result, _, _ = decide(world)

    sim = [i for i in result.identified_impacts if i.entity_reference == "SIM-ELE-TRF-002"]
    assert sim and all(i.simulated for i in sim)
    assert all(i.status in ("UNVERIFIED", "UNKNOWN") for i in sim)
    assert roles(result)["ELECTRICITY"] == "VERIFY_ONLY"
    (check,) = actions_for(result, "ELECTRICITY")
    assert check.kind == "VERIFY"
    assert "not reliable" in check.action
    assert result.data_reliability.overall == "SIMULATED_DATA"
    assert result.data_reliability.simulated_records == ["SIM-ELE-TRF-002"]
    assert any("SIMULATED" in r for r in result.human_review_reasons)


# --------------------------------------------- 11. structured output and the Gemini step


def test_decision_output_is_complete_and_never_executed(world: World) -> None:
    world.assets = [asset("OSM-RD-1", "ROAD", "ROADS_TRAFFIC", distance=12)]
    result, row, _ = decide(world)

    for name in (
        "decision_id",
        "incident_id",
        "primary_department",
        "involved_departments",
        "incident_understanding",
        "identified_impacts",
        "confirmed_impacts",
        "potential_impacts",
        "unknown_impacts",
        "recommended_actions",
        "action_reasons",
        "supporting_evidence",
        "data_reliability",
        "risk_level",
        "confidence_level",
        "missing_information",
        "human_review_required",
        "generated_at",
    ):
        assert name in row.decision_result, name
    assert result.decision_id == row.id
    assert result.decision_type is DecisionType.INCIDENT_RESPONSE
    assert result.incident_id == INCIDENT_ID and result.planned_work_id is None
    assert result.human_review_required is True
    assert result.execution_status == "NOT_EXECUTED"
    assert all(a.status == "RECOMMENDED" and a.source == "RULE" for a in result.recommended_actions)
    assert [a.action_id for a in result.recommended_actions] == [
        r.action_id for r in result.action_reasons
    ]
    ids = {a.action_id for a in result.recommended_actions}
    assert all(set(a.depends_on) <= ids for a in result.recommended_actions)
    priorities = [
        decision_rules.PRIORITY_ORDER.index(a.priority) for a in result.recommended_actions
    ]
    assert priorities == sorted(priorities)
    assert result.ai_explanation.status == "NOT_CONFIGURED"
    assert row.model_name == "RULE_BASED_ONLY"


def test_gemini_explains_but_cannot_change_the_decision(world: World) -> None:
    world.assets = [asset("OSM-RD-1", "ROAD", "ROADS_TRAFFIC", distance=12)]
    plain, _, _ = decide(world)
    gemini = FakeExplainer()
    explained, row, _ = decide(world, explainer=gemini)

    ai = explained.ai_explanation
    assert ai.status == "SUCCEEDED" and ai.model_name == "gemini-test"
    assert ai.action_rationales == {"A01": "Verification comes first."}  # A99 discarded
    assert any("A99" in c for c in ai.cautions)
    assert row.model_name == "gemini-test"
    strip = lambda r: [a.model_dump() for a in r.recommended_actions]  # noqa: E731
    assert strip(explained) == strip(plain)  # same actions with or without the AI
    assert explained.summary == plain.summary
    # Only decision facts are sent: no coordinates, no people.
    sent = str(gemini.facts)
    assert "latitude" not in sent and "reported_by" not in sent


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (InterpreterUnavailableError("Gemini answered HTTP 503."), "UNAVAILABLE"),
        (decision_explainer.InvalidInterpretationError("not JSON"), "INVALID_RESPONSE"),
    ],
)
def test_gemini_failure_keeps_the_rule_based_decision(
    world: World, error: Exception, status: str
) -> None:
    result, row, _ = decide(world, explainer=FakeExplainer(error))
    assert result.ai_explanation.status == status
    assert result.ai_explanation.summary is None and result.ai_explanation.error
    assert result.recommended_actions
    assert row.ai_status == status and row.model_name == "RULE_BASED_ONLY"


def test_gemini_explainer_http_round_trip_is_validated() -> None:
    import json

    narrative = {
        "summary": "Water leads the response.",
        "action_rationales": [{"action_id": "A01", "rationale": "Verify first."}],
        "considerations": ["Traffic"],
        "cautions": [],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-goog-api-key"] == "k"
        assert "key=" not in str(request.url)
        text = json.dumps(narrative)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})

    explainer = GeminiDecisionExplainer(
        api_key="k",
        model="gemini-test",
        base_url="https://gemini.example/v1beta",
        timeout=5,
        transport=httpx.MockTransport(handler),
    )
    assert explainer.explain({"actions": []}).summary == "Water leads the response."
    assert build_explainer(make_settings()) is None
    assert isinstance(build_explainer(make_settings(GEMINI_API_KEY="k")), GeminiDecisionExplainer)


# ---------------------------------------------------------------- 12. history storage


def test_each_run_is_stored_as_history_and_audited(world: World) -> None:
    session = FakeSession()
    first, row1, _ = decide(world, session=session)
    second, row2, _ = decide(world, session=session)

    decisions = session.of(AgentDecision)
    assert decisions == [row1, row2] and row1.id != row2.id  # history, not overwritten
    assert row1.decision_type is DecisionType.INCIDENT_RESPONSE
    assert row1.incident_id == INCIDENT_ID and row1.planned_work_id is None
    assert row1.review_status is ApprovalDecision.PENDING
    assert row1.visibility == "CITY"
    audits = [a for a in session.of(AuditLog) if a.action == decision_agent.GENERATED]
    assert len(audits) == 2
    assert audits[0].new_values["executed"] is False
    assert audits[0].new_values["decision_id"] == str(row1.id)
    summary = decision_endpoint.to_summary(row1)
    assert summary.decision_id == row1.id and summary.actions == len(first.recommended_actions)
    assert decision_endpoint.to_response(row1).review.status is ApprovalDecision.PENDING


# ------------------------------------------------------------- 7. planned-work preflight


def work_record(**overrides: Any) -> dict[str, Any]:
    record = {
        "entity_id": WORK_ID,
        "entity_type": "PLANNED_WORK",
        "reference": "PW-000101",
        "name": "Anna Salai resurfacing",
        "category": "RESURFACING",
        "department": dept("ROADS_TRAFFIC"),
        "status": "PENDING",
        "is_active": True,
        "location": {"latitude": 13.08, "longitude": 80.27},
        "data_source": "DEPARTMENT_SUBMISSION",
        "verification_status": "UNVERIFIED",
        "last_updated": NOW,
        "reliability": {"status": "UNVERIFIED", "simulated": False, "reasons": ["submission"]},
        "planned_start": NOW + timedelta(days=3),
        "planned_end": NOW + timedelta(days=5),
        "description": "Milling and resurfacing of the carriageway.",
        "coordination_requirements": ["ROAD_CLOSURE"],
        "location_description": "Anna Salai",
    }
    record.update(overrides)
    return record


def overlapping_water_work() -> dict[str, Any]:
    return {
        "entity_type": "PLANNED_WORK",
        "entity_id": uuid.uuid4(),
        "reference": "PW-000102",
        "title": "Pipeline replacement",
        "category": "PIPE_REPLACEMENT",
        "department": "WATER",
        "status": "UNDER_REVIEW",
        "severity": None,
        "distance_meters": 35.0,
        "planned_start": NOW + timedelta(days=4),
        "planned_end": NOW + timedelta(days=8),
        "reliability_status": "UNVERIFIED",
    }


def preflight(**overrides: Any) -> DecisionResult:
    context = {
        "work": work_record(),
        "nearby_assets": [asset("OSM-RD-1", "ROAD", "ROADS_TRAFFIC", distance=3)],
        "dependents": [],
        "places": [],
        "activities": [],
        "coverage": FULL_COVERAGE,
        "access_limited": False,
        "radius_m": 200,
        "now": NOW,
    }
    context.update(overrides)
    content = decision_rules.build_planned_work_decision(decision_rules.WorkContext(**context))
    return DecisionResult.model_validate(
        {
            **content,
            "decision_id": uuid.uuid4(),
            "decision_type": DecisionType.PLANNED_WORK_PREFLIGHT,
            "agent": {"name": "UrbanATCDecisionAgent", "version": "1.0"},
            "incident_id": None,
            "planned_work_id": WORK_ID,
            "source_analysis_id": None,
            "human_review_required": True,
            "ai_explanation": decision_explainer.explain(None, content),
            "result_sources": {},
            "sources_used": {},
            "generated_at": NOW,
        }
    )


def test_preflight_sequences_utility_work_before_resurfacing_and_protects_hospital() -> None:
    result = preflight(
        places=[place("Government Hospital", distance=120)],
        activities=[overlapping_water_work()],
    )
    assert result.primary_department == "ROADS_TRAFFIC"
    assert roles(result)["WATER"] == "COORDINATING"
    overlap = conflict(result, "OVERLAPPING_PLANNED_WORKS")
    assert overlap.recommended_option_id == "O1"
    assert "buried-utility work (PW-000102)" in overlap.options[0].description
    facility = conflict(result, "DISRUPTION_VS_CRITICAL_FACILITY")
    assert facility.recommended_option_id == "O1" and facility.requires_human_review
    closure = next(a for a in actions_for(result, "ROADS_TRAFFIC") if "closure" in a.action)
    assert "Osm Rd 1" in closure.action
    assert result.risk_level in ("MEDIUM", "HIGH")
    # Recommendations only: never an approval or a rejection.
    assert "neither approved nor rejected" in result.summary
    assert "neither approved nor rejected" in result.risk_explanation
    assert result.incident_understanding.planned_start == NOW + timedelta(days=3)


def test_preflight_excavation_near_cables_and_shutdown_near_dependents() -> None:
    line = asset("OSM-HT-LINE-4", "ELECTRICITY_LINE", "ELECTRICITY", distance=6)
    pump = asset("OFF-PS-1", "WATER_ASSET", "WATER", source="OFFICIAL:CMWSSB")
    result = preflight(
        work=work_record(
            name="Main pipeline laying",
            category="PIPELINE_LAYING",
            department=dept("WATER"),
            description="Trench excavation for a new main.",
            coordination_requirements=["POWER_SHUTDOWN"],
        ),
        nearby_assets=[asset("OSM-RD-1", "ROAD", "ROADS_TRAFFIC", distance=4), line],
        dependents=[
            {
                "entity": pump,
                "via": line,
                "basis": "ASSUMED",
                "explanation": "Assumed POWER_SUPPLY dependency.",
            }
        ],
    )
    cables = conflict(result, "EXCAVATION_VS_BURIED_CABLES")
    assert cables.recommended_option_id == "O1" and cables.requires_human_review
    marking = next(a for a in actions_for(result, "ELECTRICITY") if a.kind == "PROTECT")
    assert marking.priority_rule == "LIFE_SAFETY"
    # A closure was not requested, but the data suggests one may be needed.
    assert any("not requested" in a.action for a in actions_for(result, "ROADS_TRAFFIC"))
    assert conflict(result, "SHUTDOWN_VS_DEPENDENT_ASSETS").recommended_option_id == "O1"
    assert any("ASSUMED" in m.item for m in result.missing_information)
    dependency = next(i for i in result.identified_impacts if i.source == "DEPENDENCY_CONFIG")
    assert dependency.status == "UNVERIFIED"  # assumed, not confirmed


def test_preflight_without_location_has_insufficient_data() -> None:
    result = preflight(work=work_record(location=None), nearby_assets=[])
    assert result.confidence_level == "INSUFFICIENT_DATA"
    assert result.data_reliability.overall == "INSUFFICIENT_DATA"
    assert any("GPS" in a.action for a in actions_for(result, "ROADS_TRAFFIC"))


def test_agent_preflight_reuses_the_dependency_graph(monkeypatch: pytest.MonkeyPatch) -> None:
    center = work_record()
    road = asset("OSM-RD-1", "ROAD", "ROADS_TRAFFIC", distance=3)
    graph = dependency_graph.build_graph(
        [center, road],
        spatial=[
            dependency_graph.SpatialLink(
                WORK_ID, road["entity_id"], RelationshipType.SPATIAL_PROXIMITY, 3.0
            )
        ],
    )
    work = SimpleNamespace(
        id=WORK_ID,
        department_id=DEPT_IDS["ROADS_TRAFFIC"],
        description=center["description"],
        coordination_requirements=["ROAD_CLOSURE"],
        location_description="Anna Salai",
        planned_start=center["planned_start"],
        planned_end=center["planned_end"],
    )
    seen: dict[str, Any] = {}

    def activities(*args: Any, **kwargs: Any) -> list[dict[str, Any]]:
        seen.update(kwargs)
        return [overlapping_water_work()]

    monkeypatch.setattr(planned_work_service, "get_visible", lambda s, u, i: work)
    monkeypatch.setattr(
        dependency_graph,
        "entity_graph",
        lambda *a, **k: dependency_graph.EntityGraph(graph, center, 200, 0),
    )
    monkeypatch.setattr(dependency_graph, "load_center", lambda s, u, i: (center, None))
    monkeypatch.setattr(queries, "nearby_places", lambda *a, **k: [])
    monkeypatch.setattr(decision_agent, "nearby_activities", activities)
    monkeypatch.setattr(decision_agent, "dataset_coverage", lambda s, u: FULL_COVERAGE)
    session = FakeSession()
    agent = UrbanATCDecisionAgent(interpreter=None, explainer=None)
    row = agent.analyze_planned_work(
        session,  # type: ignore[arg-type]
        make_user(RoleCode.CENTRAL_ADMIN),
        WORK_ID,
        dependencies=[],
    )
    result = DecisionResult.model_validate(row.decision_result)
    assert row.decision_type is DecisionType.PLANNED_WORK_PREFLIGHT
    assert row.planned_work_id == WORK_ID and row.incident_id is None
    assert seen["start"] == work.planned_start and seen["end"] == work.planned_end
    assert seen["exclude"] == [WORK_ID]
    assert result.overlapping_activities[0].reference == "PW-000102"
    assert any(i.entity_reference == "OSM-RD-1" for i in result.potential_impacts)
    assert row.review_status is ApprovalDecision.PENDING  # not approved, not rejected


# --------------------------------------------------------- 13. authentication, permissions


ID = uuid.uuid4()
CALLS = [
    ("POST", f"/api/v1/decision-agent/incidents/{ID}/decide"),
    ("POST", f"/api/v1/decision-agent/planned-works/{ID}/analyze"),
    ("GET", f"/api/v1/decision-agent/decisions/{ID}"),
    ("GET", f"/api/v1/decision-agent/incidents/{ID}/decisions"),
    ("GET", f"/api/v1/decision-agent/planned-works/{ID}/decisions"),
]


@pytest.mark.parametrize(("method", "path"), CALLS)
def test_requires_authentication(client: TestClient, method: str, path: str) -> None:
    assert client.request(method, path).status_code == 401


@pytest.mark.parametrize(("method", "path"), CALLS)
def test_field_workers_are_refused(
    app: FastAPI, client: TestClient, method: str, path: str
) -> None:
    app.dependency_overrides[get_current_user] = lambda: make_user(RoleCode.FIELD_WORKER)
    response = client.request(method, path)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


def test_admin_of_another_department_is_refused(world: World) -> None:
    other = make_user(RoleCode.DEPARTMENT_ADMIN, department_id=ELECTRICITY_ID)
    with pytest.raises(PermissionDeniedError):
        decide(world, user=other)


def test_decide_endpoint_runs_the_central_agent(
    app: FastAPI, client: TestClient, world: World
) -> None:
    app.dependency_overrides[get_current_user] = lambda: make_user(RoleCode.CENTRAL_ADMIN)
    app.dependency_overrides[get_db] = lambda: FakeSession()
    app.dependency_overrides[get_dependencies] = lambda: []
    response = client.post(f"/api/v1/decision-agent/incidents/{INCIDENT_ID}/decide")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["agent"]["name"] == "UrbanATCDecisionAgent"
    assert body["review"]["status"] == "PENDING"
    assert body["execution_status"] == "NOT_EXECUTED"
    assert body["recommended_actions"][0]["department"] == "WATER"


def test_mobile_analysis_endpoint_includes_the_latest_decision(
    app: FastAPI, client: TestClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, row, _ = decide(world)
    incident = fake_incident()
    monkeypatch.setattr(
        service,
        "analysis_state",
        lambda session, user, incident_id: {
            "incident": incident,
            "state": "NOT_ANALYSED",
            "message": "Not analysed.",
            "analysis": None,
            "last_event_at": None,
            "can_request_analysis": False,
            "decision": row,
        },
    )
    app.dependency_overrides[get_current_user] = lambda: make_user(RoleCode.FIELD_WORKER)
    app.dependency_overrides[get_db] = lambda: None
    response = client.get(f"/api/v1/intelligence/incidents/{INCIDENT_ID}/analysis")
    assert response.status_code == 200, response.text
    decision = response.json()["decision"]
    assert decision["decision_id"] == str(row.id)
    assert decision["primary_department"] == "WATER"
    assert decision["summary"].startswith("Water Management leads")
