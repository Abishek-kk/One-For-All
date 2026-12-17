"""Analysis pipeline with Gemini mocked and the database stubbed: AI success, reuse, fallback
on failure, stored history rows. Real PostGIS runs are in tests/integration."""

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from app.core.exceptions import PermissionDeniedError
from app.intelligence import service
from app.intelligence.gemini import (
    IncidentInterpretation,
    InterpreterUnavailableError,
    InvalidInterpretationError,
)
from app.models import AuditLog, IncidentAnalysis
from app.models.enums import AnalysisStatus, DepartmentCode, RoleCode
from app.schemas.intelligence import AnalysisResult
from app.services import impact_service, incident_service, urban_state
from tests.auth_helpers import WATER_ID, make_user

NOW = datetime.now(UTC)
INCIDENT_ID = uuid.uuid4()
WATER = {"id": WATER_ID, "code": "WATER", "name": "Water Management"}
AI_OK = IncidentInterpretation(
    detected_problem="Leaking water main.",
    primary_department="WATER",
    incident_category="PIPELINE_LEAKAGE",
    possible_affected_departments=[DepartmentCode.ROADS_TRAFFIC],
    missing_information=["Leak size"],
    clarification_questions=["Is the road flooded?"],
)


class FakeInterpreter:
    model_name = "gemini-test"

    def __init__(self, outcome: Any) -> None:
        self.outcome, self.calls = outcome, 0

    def interpret(self, report: dict[str, Any]) -> IncidentInterpretation:
        self.calls += 1
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


class FakeSession:
    def __init__(self, previous: IncidentAnalysis | None = None) -> None:
        self.added: list[Any] = []
        self.previous = previous
        self.commits = 0

    def add(self, row: Any) -> None:
        self.added.append(row)

    def commit(self) -> None:
        self.commits += 1

    def scalars(self, statement: Any) -> Any:
        return SimpleNamespace(first=lambda: self.previous)


@pytest.fixture(autouse=True)
def world(monkeypatch: pytest.MonkeyPatch) -> None:
    incident = SimpleNamespace(
        id=INCIDENT_ID,
        incident_number="INC-000001",
        title="Burst water main",
        description="Water gushing from a burst pipe and flooding the road surface.",
        department=SimpleNamespace(code=DepartmentCode.WATER, name="Water Management"),
        department_id=WATER_ID,
        incident_type="WATER_PIPELINE_LEAKAGE",
        severity="HIGH",
        situation="ONGOING",
        location_description="MG Road",
        location=object(),
        evidence=[1],
        reported_at=NOW,
        reported_by=uuid.uuid4(),
    )
    record = {
        "entity_id": INCIDENT_ID,
        "entity_type": "INCIDENT",
        "reference": "INC-000001",
        "department": WATER,
        "data_source": "FIELD_REPORT",
        "last_updated": NOW,
        "reliability": {"status": "UNVERIFIED", "simulated": False, "reasons": ["Field report"]},
    }
    road = {
        "entity_id": uuid.uuid4(),
        "entity_type": "INFRASTRUCTURE_ASSET",
        "reference": "OSM-RD-1",
        "name": "MG Road",
        "category": "ROAD",
        "department": {"id": uuid.uuid4(), "code": "ROADS_TRAFFIC", "name": "Roads"},
        "data_source": "OPENSTREETMAP",
        "verification_status": "UNVERIFIED",
        "reliability": {"status": "UNVERIFIED", "simulated": False},
        "relationship_type": "SPATIAL_PROXIMITY",
        "distance_meters": 12.0,
        "explanation": "About 12 m away.",
    }
    monkeypatch.setattr(incident_service, "get_visible", lambda s, u, i: incident)
    monkeypatch.setattr(
        impact_service,
        "potential_impacts",
        lambda *a, **k: {
            "incident": record,
            "nearby_infrastructure": [road],
            "nearby_important_places": [],
            "omitted_relationships": 0,
        },
    )
    monkeypatch.setattr(urban_state, "records_for", lambda *a, **k: [])


def analyze(session: FakeSession, interpreter: Any, **kw: Any) -> IncidentAnalysis:
    user = make_user(RoleCode.DEPARTMENT_ADMIN)
    return service.analyze(
        session, user, INCIDENT_ID, interpreter=interpreter, dependencies=[], **kw
    )  # type: ignore[arg-type]


def test_successful_ai_analysis_is_stored_as_history() -> None:
    session, gemini = FakeSession(), FakeInterpreter(AI_OK)
    row = analyze(session, gemini)
    assert gemini.calls == 1
    assert row.analysis_status is AnalysisStatus.COMPLETED
    assert row.model_name == "gemini-test"
    assert row.visibility == f"DEPARTMENT:{WATER_ID}"
    assert row in session.added and session.commits == 1
    assert any(isinstance(a, AuditLog) and a.action == "INCIDENT_ANALYZED" for a in session.added)
    result = AnalysisResult.model_validate(row.analysis_result)  # stored JSON round-trips
    assert result.detected_category == "PIPELINE_LEAKAGE"
    assert result.category_source == "INCIDENT_TYPE"  # rules decide, not the AI
    assert result.ai_interpretation.status == "SUCCEEDED"
    assert result.ai_interpretation.result["detected_problem"] == "Leaking water main."
    assert {"source": "AI", "item": "Leak size"} in [
        m.model_dump() for m in result.missing_information
    ]
    rule = next(i for i in result.potential_impacts if i.source == "RULE")
    assert rule.rule_id == "WATER_TO_ROAD_SURFACE"  # "flooding the road surface" reported
    # Obstruction is not mentioned: that consequence stays UNKNOWN (a question to ask).
    assert [i.rule_id for i in result.unknown_impacts] == ["OBSTRUCTION_TO_TRAFFIC"]


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (InterpreterUnavailableError("Gemini answered HTTP 503."), "UNAVAILABLE"),
        (InvalidInterpretationError("The response is not valid JSON."), "INVALID_RESPONSE"),
        (None, "NOT_CONFIGURED"),
    ],
)
def test_gemini_failure_falls_back_to_rules(error: Exception | None, status: str) -> None:
    row = analyze(FakeSession(), FakeInterpreter(error) if error else None)
    assert row.analysis_status is AnalysisStatus.COMPLETED_WITHOUT_AI
    assert row.model_name == "RULE_BASED_ONLY"
    ai = row.analysis_result["ai_interpretation"]
    assert ai["status"] == status
    assert ai["result"] is None  # never a made-up AI result
    assert ai["error"]
    assert row.analysis_result["detected_category"] == "PIPELINE_LEAKAGE"
    assert row.analysis_result["risk_level"] in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}


def test_unchanged_report_reuses_the_stored_interpretation() -> None:
    first = analyze(FakeSession(), FakeInterpreter(AI_OK))
    first.analysis_status = AnalysisStatus.COMPLETED
    gemini = FakeInterpreter(AI_OK)
    again = analyze(FakeSession(previous=first), gemini)
    assert gemini.calls == 0
    assert again.analysis_result["ai_interpretation"]["status"] == "REUSED"
    assert again.analysis_result["ai_interpretation"]["reused_from_analysis_id"] == str(first.id)
    assert again.id != first.id  # a new history row, not an overwrite
    forced = FakeInterpreter(AI_OK)
    analyze(FakeSession(previous=first), forced, force_refresh=True)
    assert forced.calls == 1


def test_fingerprint_changes_with_the_report() -> None:
    report = {"title": "a", "description": "b", "incident_number": "INC-1"}
    assert service.fingerprint(report, "m") == service.fingerprint(
        {**report, "incident_number": "INC-2"}, "m"
    )
    assert service.fingerprint(report, "m") != service.fingerprint({**report, "title": "c"}, "m")
    assert service.fingerprint(report, "m") != service.fingerprint(report, "other-model")


def test_other_department_admin_is_refused() -> None:
    from tests.auth_helpers import ELECTRICITY_ID

    user = make_user(RoleCode.DEPARTMENT_ADMIN, department_id=ELECTRICITY_ID)
    with pytest.raises(PermissionDeniedError):
        service.analyze(FakeSession(), user, INCIDENT_ID, interpreter=None, dependencies=[])  # type: ignore[arg-type]
