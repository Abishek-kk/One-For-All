"""Multi-incident prioritisation by the central agent: scoring scenarios, unknown evidence, safety
rules, configuration, ranking, storage and the API. No database (services are faked or
monkeypatched) and no AI: prioritisation is deterministic. The SQL is covered by
tests/integration/test_prioritisation.py."""

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth.dependencies import get_current_user
from app.core.exceptions import NotFoundError, PermissionDeniedError, UnprocessableError
from app.db.session import get_db
from app.intelligence import prioritisation, priority_rules
from app.intelligence.priority_rules import PriorityConfig, PriorityEvidence
from app.main import create_app
from app.models import AuditLog, IncidentPriority, PriorityRun
from app.models.enums import ConfidenceLevel, IncidentLifecycle, PriorityLevel, RoleCode
from app.schemas.prioritisation import PrioritisedIncident
from app.services import multi_incident_service
from app.services.incident_service import IncidentFilters
from app.services.multi_incident_service import Related
from tests.auth_helpers import make_user
from tests.conftest import make_settings
from tests.test_intelligence_automatic import fake_incident

P = PriorityLevel
NOW = datetime(2026, 12, 17, 10, 0, tzinfo=UTC)
CONFIG = PriorityConfig()


# ------------------------------------------------------------------------------ builders


def analysis(**overrides: Any) -> dict[str, Any]:
    """A stored analysis result with nothing alarming in it."""
    result: dict[str, Any] = {
        "detected_category": "PIPELINE_LEAKAGE",
        "primary_department": "WATER",
        "risk": {"emergency_indicators": []},
        "requires_immediate_human_review": False,
        "confidence_level": "MEDIUM",
        "sources_used": {"place_radius_m": 500, "dependency_config_entries": 4},
        "confirmed_impacts": [],
        "potential_impacts": [],
        "unverified_impacts": [],
        "unknown_impacts": [],
    }
    result.update(overrides)
    return result


def place(category: str, distance: float, *, simulated: bool = False) -> dict[str, Any]:
    return {
        "impact_id": f"P-{category}-{distance}",
        "source": "GIS",
        "status": "POTENTIAL",
        "department": None,
        "distance_meters": distance,
        "entity": {
            "entity_type": "PLACE",
            "category": category,
            "name": f"{category.title()} {distance:g}",
            "reference": f"node/{category}{distance:g}",
            "data_source": "OPENSTREETMAP",
            "simulated": simulated,
        },
    }


def rule(rule_id: str, department: str, status: str = "POTENTIAL") -> dict[str, Any]:
    return {
        "impact_id": f"R-{rule_id}-{status}",
        "source": "RULE",
        "rule_id": rule_id,
        "status": status,
        "department": department,
        "explanation": f"{rule_id} fired.",
    }


def nearby(department: str, status: str = "POTENTIAL") -> dict[str, Any]:
    return {
        "impact_id": f"G-{department}",
        "source": "GIS",
        "status": status,
        "department": department,
        "entity": {"entity_type": "INFRASTRUCTURE_ASSET", "simulated": False},
    }


def chain(basis: str = "CONFIRMED", status: str = "POTENTIAL") -> dict[str, Any]:
    return {
        "impact_id": f"D-{uuid.uuid4().hex[:6]}",
        "source": "DEPENDENCY_CONFIG",
        "basis": basis,
        "status": status,
        "department": "WATER",
        "explanation": "Tank depends on the pumping station.",
    }


def evidence(number: str = "INC-000001", **overrides: Any) -> PriorityEvidence:
    values: dict[str, Any] = {
        "incident_id": uuid.uuid4(),
        "incident_number": number,
        "title": "Water leaking on the road",
        "department": "WATER",
        "status": "REPORTED",
        "severity": "HIGH",
        "situation": "ONGOING",
        "reported_at": NOW - timedelta(hours=2),
        "updated_at": NOW - timedelta(hours=2),
        "report_text": "Water leaking on the road near the bus stop.",
    }
    if "analysis" in overrides and overrides["analysis"] is not None:
        values.setdefault("analysis_state", "COMPLETED")
        values.setdefault("analysis_id", uuid.uuid4())
    values.update(overrides)
    return PriorityEvidence(**values)


def evaluate(ev: PriorityEvidence, config: PriorityConfig = CONFIG) -> dict[str, Any]:
    return priority_rules.evaluate(ev, config, NOW)


def factor(result: dict[str, Any], name: str) -> dict[str, Any]:
    return next(f for f in result["factors"] if f["factor"] == name)


def rules(result: dict[str, Any]) -> dict[str, str]:
    return {r["rule_id"]: r["effect"] for r in result["rules_applied"]}


# ---------------------------------------------------------------------------- scenarios


def test_life_threatening_incident_is_critical_with_every_factor_explained() -> None:
    ev = evidence(
        severity="CRITICAL",
        situation="ESCALATING",
        analysis=analysis(
            risk={"emergency_indicators": ["live wire"]},
            requires_immediate_human_review=True,
            potential_impacts=[
                place("HOSPITAL", 65),
                rule("WATER_TO_ELECTRICAL_EXPOSURE", "ELECTRICITY"),
                rule("WATER_TO_ROAD_SURFACE", "ROADS_TRAFFIC"),
                chain(),
            ],
        ),
    )
    result = evaluate(ev)
    assert result["priority_level"] is P.CRITICAL
    assert result["score_level"] is P.CRITICAL
    assert factor(result, "human_safety")["value"] == 1.0
    assert "live wire" in " ".join(factor(result, "human_safety")["evidence"])
    assert factor(result, "critical_facilities")["value"] == 1.0
    assert factor(result, "cross_department")["value"] == 0.75  # Electricity and Roads
    assert factor(result, "infrastructure_dependencies")["value"] == 0.5
    assert factor(result, "urgency")["value"] == 1.0
    assert rules(result)["LIFE_THREAT"] == "NO_CHANGE"  # the score already reached CRITICAL
    # The score is exactly the sum of the factor points.
    assert result["score"] == pytest.approx(sum(f["points"] for f in result["factors"]), abs=0.1)
    assert result["needs_assessment"] is False


def test_minor_contained_issue_is_low_and_not_raised() -> None:
    result = evaluate(evidence(severity="LOW", situation="CONTAINED", analysis=analysis()))
    assert result["priority_level"] is P.LOW
    assert result["rules_applied"] == []
    assert factor(result, "human_safety")["status"] == "KNOWN"
    assert factor(result, "human_safety")["value"] == 0.0
    assert result["score"] < CONFIG.thresholds["medium"]


def test_unanalysed_incident_marks_missing_evidence_unknown_and_is_held_at_medium() -> None:
    result = evaluate(
        evidence(severity="MEDIUM", analysis_notes=["This incident has not been analysed yet."])
    )
    for name in (
        "human_safety",
        "critical_facilities",
        "cross_department",
        "infrastructure_dependencies",
        "affected_population",
    ):
        entry = factor(result, name)
        assert entry["status"] == "UNKNOWN", name
        assert entry["value"] is None and entry["points"] == 0
        assert entry["unknown_reason"]
    assert "has not been analysed" in factor(result, "critical_facilities")["unknown_reason"]
    # Unknowns add nothing to the score, their full weight to the upper bound.
    assert result["score"] == pytest.approx(5 + 9)  # severity MEDIUM + situation ONGOING
    assert result["score_upper"] == pytest.approx(5 + 9 + 25 + 10 + 15 + 10 + 10)
    assert result["score_level"] is P.LOW
    assert result["priority_level"] is P.MEDIUM
    assert rules(result) == {"UNKNOWN_SAFETY": "RAISED"}
    assert result["needs_assessment"] is True
    assert result["confidence"]["level"] is ConfidenceLevel.INSUFFICIENT_DATA


def test_emergency_words_in_an_unanalysed_report_count_and_raise_to_high() -> None:
    result = evaluate(evidence(severity="MEDIUM", report_text="Sparks and smoke from the pole."))
    safety = factor(result, "human_safety")
    assert safety["status"] == "KNOWN" and safety["value"] == 1.0
    assert result["priority_level"] is P.HIGH
    assert rules(result)["EMERGENCY_INDICATORS"] == "RAISED"
    assert "UNKNOWN_SAFETY" not in rules(result)


def test_critical_severity_is_at_least_high_even_without_analysis() -> None:
    result = evaluate(evidence(severity="CRITICAL", situation="ESCALATING"))
    assert result["priority_level"] is P.HIGH
    assert rules(result)["CRITICAL_SEVERITY"] == "RAISED"
    assert result["needs_assessment"] is True


def test_immediate_review_from_the_analysis_is_at_least_high() -> None:
    result = evaluate(
        evidence(severity="LOW", analysis=analysis(requires_immediate_human_review=True))
    )
    assert result["priority_level"] is P.HIGH
    assert rules(result)["IMMEDIATE_REVIEW"] == "RAISED"


def test_safety_rules_never_lower_a_level() -> None:
    ev = evidence(
        severity="CRITICAL",
        situation="ESCALATING",
        report_text="Live wire touching the water",
        analysis=None,
    )
    config = PriorityConfig.from_overrides(thresholds={"critical": 30, "high": 20, "medium": 10})
    result = evaluate(ev, config)
    assert result["score_level"] is P.CRITICAL
    assert result["priority_level"] is P.CRITICAL
    assert all(r["effect"] == "NO_CHANGE" for r in result["rules_applied"])


# ---------------------------------------------------------------------------- factors


def test_affected_population_is_never_estimated() -> None:
    result = evaluate(evidence(analysis=analysis()))
    population = factor(result, "affected_population")
    assert population["status"] == "UNKNOWN"
    assert "No population data source" in population["unknown_reason"]
    # When a source provides a count, it is used on a stated scale.
    known = priority_rules.affected_population(
        evidence(population=2500, population_source="CENSUS_WARD_DATA")
    )
    assert known.status == "KNOWN" and known.value == 0.75


@pytest.mark.parametrize(
    ("impacts", "value"),
    [
        ([place("HOSPITAL", 120)], 1.0),
        ([place("HOSPITAL", 420)], 0.8),
        ([place("SCHOOL", 90), place("PARK", 10)], 0.6),
        ([place("COLLEGE", 300)], 0.4),
        ([place("PARK", 20)], 0.0),  # parks are not critical facilities
        ([], 0.0),
    ],
)
def test_critical_facilities_from_measured_places(
    impacts: list[dict[str, Any]], value: float
) -> None:
    entry = factor(
        evaluate(evidence(analysis=analysis(potential_impacts=impacts))), "critical_facilities"
    )
    assert entry["status"] == "KNOWN"
    assert entry["value"] == value


def test_facilities_need_a_dataset_and_real_records() -> None:
    no_dataset = evaluate(evidence(analysis=analysis(), places_dataset=False))
    assert factor(no_dataset, "critical_facilities")["status"] == "UNKNOWN"
    simulated = evaluate(
        evidence(analysis=analysis(potential_impacts=[place("HOSPITAL", 50, simulated=True)]))
    )
    entry = factor(simulated, "critical_facilities")
    assert entry["status"] == "PARTIAL" and entry["value"] == 0.0
    assert "Simulated" in entry["unknown_reason"]


def test_cross_department_counts_what_the_central_agent_would_involve() -> None:
    impacts = [
        nearby("ROADS_TRAFFIC"),  # proximity alone: not counted
        rule("WATER_TO_ELECTRICAL_EXPOSURE", "ELECTRICITY"),  # backed by real data
        rule("WASTE_TO_DRAINAGE", "WASTE_MANAGEMENT", status="UNVERIFIED"),  # simulated data
        rule("WATER_TO_ROAD_SURFACE", "ROADS_TRAFFIC", status="UNKNOWN"),  # not reported
    ]
    entry = factor(
        evaluate(evidence(analysis=analysis(potential_impacts=impacts))), "cross_department"
    )
    assert entry["value"] == 0.5  # Electricity only
    assert entry["status"] == "PARTIAL"
    assert "WASTE_MANAGEMENT" in entry["unknown_reason"]
    assert entry["upper_points"] > entry["points"]


@pytest.mark.parametrize(
    ("chains", "status", "value"),
    [
        ([chain(), chain(), chain()], "KNOWN", 1.0),
        ([chain()], "KNOWN", 0.5),
        ([chain(basis="ASSUMED", status="UNVERIFIED")], "PARTIAL", 0.0),
        ([chain(basis="SIMULATED", status="UNVERIFIED"), chain()], "PARTIAL", 0.5),
        ([], "KNOWN", 0.0),
    ],
)
def test_only_verified_dependencies_count(
    chains: list[dict[str, Any]], status: str, value: float
) -> None:
    entry = factor(
        evaluate(evidence(analysis=analysis(potential_impacts=chains))),
        "infrastructure_dependencies",
    )
    assert (entry["status"], entry["value"]) == (status, value)


def test_dependencies_unknown_without_a_dependency_configuration() -> None:
    for sources in ({"dependency_config_entries": 0}, {}):
        result = evaluate(evidence(analysis=analysis(sources_used=sources)))
        assert factor(result, "infrastructure_dependencies")["status"] == "UNKNOWN"


def test_urgency_from_situation_waiting_time_and_overlapping_work() -> None:
    assert factor(evaluate(evidence(situation="CONTAINED")), "urgency")["value"] == 0.2
    partial = factor(evaluate(evidence(situation=None)), "urgency")
    assert partial["status"] == "PARTIAL" and partial["value"] == 0.0
    waiting = factor(
        evaluate(evidence(situation="ONGOING", reported_at=NOW - timedelta(days=2))), "urgency"
    )
    assert waiting["value"] == 0.85 and "Waiting for review" in waiting["evidence"][-1]
    upcoming = {
        "entity_type": "PLANNED_WORK",
        "reference": "PW-000007",
        "title": "Resurfacing",
        "planned_end": (NOW + timedelta(days=2)).isoformat(),
    }
    finished = {**upcoming, "reference": "PW-000003", "planned_end": "2026-01-01T00:00:00+00:00"}
    with_work = factor(
        evaluate(
            evidence(
                situation="CONTAINED",
                decision={"overlapping_activities": [upcoming, finished], "conflicts": []},
                decision_id=uuid.uuid4(),
            )
        ),
        "urgency",
    )
    assert with_work["value"] == 0.45
    assert "PW-000007" in with_work["evidence"][-1] and "PW-000003" not in with_work["evidence"][-1]
    assert "AGENT_DECISION" in with_work["sources"]


def test_human_safety_from_hazard_rules_categories_and_agent_conflicts() -> None:
    hazard = evaluate(evidence(analysis=analysis(detected_category="ROAD_DAMAGE")))
    assert factor(hazard, "human_safety")["value"] == 0.5
    electrical = evaluate(
        evidence(
            analysis=analysis(
                potential_impacts=[rule("WATER_TO_ELECTRICAL_EXPOSURE", "ELECTRICITY")]
            )
        )
    )
    assert factor(electrical, "human_safety")["value"] == 0.75
    unverified = factor(
        evaluate(
            evidence(
                analysis=analysis(
                    unverified_impacts=[
                        rule("WATER_TO_ELECTRICAL_EXPOSURE", "ELECTRICITY", "UNVERIFIED")
                    ]
                )
            )
        ),
        "human_safety",
    )
    assert unverified["status"] == "PARTIAL" and unverified["value"] == 0.0
    conflict = {
        "description": "Repair vs electrical safety",
        "options": [{"protects": ["LIFE_SAFETY"], "compromises": ["INCIDENT_CONTAINMENT"]}],
    }
    from_decision = evaluate(
        evidence(analysis=analysis(), decision={"conflicts": [conflict]}, decision_id=uuid.uuid4())
    )
    safety = factor(from_decision, "human_safety")
    assert safety["value"] == 0.75 and "AGENT_DECISION" in safety["sources"]
    assert from_decision["source_decision_id"] is not None


def test_malformed_stored_results_become_unknown_never_errors() -> None:
    broken = analysis(
        risk="not an object",
        potential_impacts="garbage",
        confirmed_impacts=[
            {"department": "ELECTRICITY", "status": "SIDEWAYS", "source": "RULE", "impact_id": "X"}
        ],
        sources_used=["not", "a", "dict"],
        confidence_level=42,
    )
    result = evaluate(
        evidence(analysis=broken, decision={"conflicts": "?", "overlapping_activities": 7})
    )
    assert factor(result, "cross_department")["status"] == "UNKNOWN"
    assert "could not be read" in factor(result, "cross_department")["unknown_reason"]
    assert factor(result, "infrastructure_dependencies")["status"] == "UNKNOWN"
    assert factor(result, "human_safety")["status"] == "KNOWN"
    PrioritisedIncident.model_validate({**priority_rules.rank([result])[0]})


# ------------------------------------------------------------------- confidence


def test_confidence_reflects_verification_freshness_and_staleness() -> None:
    unverified = evaluate(evidence(analysis=analysis(confidence_level="HIGH")))
    assert unverified["confidence"]["level"] is ConfidenceLevel.MEDIUM
    assert any("Capped at MEDIUM" in r for r in unverified["confidence"]["reasons"])
    verified = evaluate(evidence(status="VERIFIED", analysis=analysis(confidence_level="HIGH")))
    assert verified["confidence"]["level"] is ConfidenceLevel.HIGH
    stale = evaluate(
        evidence(
            status="VERIFIED",
            updated_at=NOW - timedelta(days=10),
            analysis=analysis(confidence_level="HIGH"),
            analysis_stale=True,
        )
    )
    assert stale["confidence"]["factors"]["analysis_quality"]["value"] == 0.5
    assert stale["confidence"]["factors"]["data_freshness"]["value"] == 0.2
    assert stale["needs_assessment"] is True
    # Reliability never changes the score itself.
    assert stale["score"] == verified["score"]


# --------------------------------------------------------------------- configuration


def test_weights_are_configurable_and_change_the_ranking() -> None:
    safety_case = evidence(
        "INC-SAFETY", severity="LOW", analysis=analysis(detected_category="ROAD_DAMAGE")
    )
    severe_case = evidence(
        "INC-SEVERE", severity="CRITICAL", situation="CONTAINED", analysis=analysis()
    )
    default = priority_rules.rank([evaluate(safety_case), evaluate(severe_case)])
    assert default[0]["incident"]["incident_number"] == "INC-SEVERE"
    safety_first = PriorityConfig.from_overrides(weights={"human_safety": 80, "severity": 5})
    reordered = priority_rules.rank(
        [evaluate(safety_case, safety_first), evaluate(severe_case, safety_first)]
    )
    assert safety_first.fingerprint != CONFIG.fingerprint
    assert reordered[0]["incident"]["incident_number"] == "INC-SEVERE"  # still raised to HIGH
    assert reordered[1]["score"] > default[1]["score"]
    weights = factor(reordered[1], "human_safety")
    assert weights["weight"] == 80


@pytest.mark.parametrize(
    ("weights", "thresholds"),
    [
        ({"popularity": 10}, None),
        ({"severity": -1}, None),
        ({name: 0 for name in priority_rules.DEFAULT_WEIGHTS}, None),
        (None, {"critical": 30, "high": 40, "medium": 20}),
        (None, {"critical": 120}),
        (None, {"urgent": 50}),
    ],
)
def test_invalid_configuration_is_rejected(
    weights: dict[str, float] | None, thresholds: dict[str, float] | None
) -> None:
    with pytest.raises(ValueError):
        PriorityConfig.from_overrides(weights, thresholds)


def test_app_uses_configured_weights_and_refuses_invalid_ones() -> None:
    app = create_app(make_settings(PRIORITY_WEIGHTS={"human_safety": 40}))
    assert app.state.decision_agent.priority_config.weights["human_safety"] == 40
    assert app.state.decision_agent.priority_config.weights["severity"] == 15
    with pytest.raises(ValueError):
        create_app(make_settings(PRIORITY_THRESHOLDS={"high": 99}))


# ---------------------------------------------------------------------------- ranking


def test_ranking_order_and_reasons() -> None:
    items = [
        evaluate(evidence("INC-LOW", severity="LOW", situation="CONTAINED", analysis=analysis())),
        evaluate(
            evidence(
                "INC-CRIT",
                severity="CRITICAL",
                situation="ESCALATING",
                report_text="Live wire in the water",
            )
        ),
        evaluate(evidence("INC-OLDER", severity="MEDIUM", reported_at=NOW - timedelta(hours=5))),
        evaluate(evidence("INC-NEWER", severity="MEDIUM", reported_at=NOW - timedelta(hours=1))),
    ]
    ranked = priority_rules.rank(items)
    assert [r["incident"]["incident_number"] for r in ranked] == [
        "INC-CRIT",
        "INC-OLDER",
        "INC-NEWER",
        "INC-LOW",
    ]
    assert [r["rank"] for r in ranked] == [1, 2, 3, 4]
    assert (
        "Above INC-OLDER (#2): it has a higher priority level (CRITICAL vs MEDIUM)"
        in (ranked[0]["ranking_reason"])
    )
    # Same level and scores: the one waiting longer comes first.
    assert "reported earlier" in ranked[1]["ranking_reason"]
    assert (
        "Below INC-OLDER (#2), which has the same level and scores" in ranked[2]["ranking_reason"]
    )
    assert ranked[3]["ranking_reason"].startswith("Ranked 4 of 4.")
    assert priority_rules.level_counts(ranked) == {"CRITICAL": 1, "HIGH": 0, "MEDIUM": 2, "LOW": 1}
    for entry in ranked:
        assert "not a probability" in entry["reasoning"][0]
        PrioritisedIncident.model_validate(entry)


def test_reasoning_names_contributions_rules_unknowns_and_duplicates() -> None:
    entry = priority_rules.rank(
        [evaluate(evidence(severity="CRITICAL", duplicates=["INC-000009"]))]
    )[0]
    text = "\n".join(entry["reasoning"])
    assert "Main contributions: Incident severity 15 of 15" in text
    assert "Raised from MEDIUM to HIGH by safety rule CRITICAL_SEVERITY" in text
    assert "Not counted (unknown or unverified, never estimated)" in text
    assert "Affected population: No population data source" in text
    assert "could reach" in text
    assert "Possible duplicate report of INC-000009" in text


def test_score_is_never_called_a_probability() -> None:
    assert "not a probability" in priority_rules.SCORE_NOTE
    assert "calibrated" in priority_rules.SCORE_NOTE
    assert "not a probability" in priority_rules.CONFIDENCE_NOTE


# --------------------------------------------------------- evidence from stored records


def stored_analysis(incident_id: uuid.UUID, **overrides: Any) -> SimpleNamespace:
    from tests.test_multi_incident import complete_result

    values = {
        "id": uuid.uuid4(),
        "incident_id": incident_id,
        "analysis_result": complete_result(),
        "analysis_status": "COMPLETED",
        "review_status": "PENDING_REVIEW",
        "created_at": NOW,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def stored_decision(**overrides: Any) -> SimpleNamespace:
    values = {
        "id": uuid.uuid4(),
        "created_at": NOW,
        "review_status": "PENDING",
        "risk_level": "HIGH",
        "immediate_review_required": False,
        "decision_result": {"conflicts": [], "recommended_actions": []},
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def build_evidence(incident: Any, related: Related) -> PriorityEvidence:
    item = multi_incident_service.assemble([(incident, None)], related, now=NOW)[0]
    return prioritisation.evidence_for(incident, item, related, places_dataset=True)


def test_usable_analysis_and_current_decision_are_used() -> None:
    incident = fake_incident(id=uuid.uuid4())
    row, decision = stored_analysis(incident.id), stored_decision()
    ev = build_evidence(
        incident, Related(analyses={incident.id: row}, decisions={incident.id: decision})
    )
    assert ev.analysis is row.analysis_result and ev.analysis_id == row.id
    assert ev.decision_id == decision.id
    assert ev.analysis_notes == []
    assert ev.department == "WATER" and ev.severity == "HIGH"


def test_rejected_incomplete_or_outdated_records_are_not_used() -> None:
    incident = fake_incident(id=uuid.uuid4())
    rejected = build_evidence(
        incident,
        Related(
            analyses={incident.id: stored_analysis(incident.id, review_status="REJECTED")},
            decisions={incident.id: stored_decision(review_status="REJECTED")},
        ),
    )
    assert rejected.analysis is None and rejected.decision is None
    assert any("rejected the latest analysis" in n for n in rejected.analysis_notes)
    assert any("rejected the central agent" in n for n in rejected.analysis_notes)

    incomplete = build_evidence(
        incident,
        Related(analyses={incident.id: stored_analysis(incident.id, analysis_result={"x": 1})}),
    )
    assert incomplete.analysis is None
    assert incomplete.analysis_state == "INCOMPLETE"
    assert "incomplete" in incomplete.analysis_notes[0]

    outdated = build_evidence(
        incident,
        Related(decisions={incident.id: stored_decision(created_at=NOW - timedelta(days=1))}),
    )
    assert outdated.decision is None
    assert any("predates" in n for n in outdated.analysis_notes)


# ---------------------------------------------------------------- service and storage


class Result(list[Any]):
    def all(self) -> list[Any]:
        return list(self)

    def first(self) -> Any:
        return self[0] if self else None

    def unique(self) -> "Result":
        return self


class Recorder:
    """A session that records what is stored. Queries find nothing (no earlier entries,
    overrides, escalations or administrators) unless a test patches the reader."""

    def __init__(self, count: int = 0) -> None:
        self.added: list[Any] = []
        self.commits = 0
        self.flushes = 0
        self.count = count

    def add(self, row: Any) -> None:
        self.added.append(row)

    def commit(self) -> None:
        self.commits += 1

    def flush(self) -> None:
        self.flushes += 1

    def scalar(self, statement: Any) -> int:
        return self.count

    def scalars(self, statement: Any) -> Result:
        return Result()

    def execute(self, statement: Any) -> Result:
        return Result()

    def of(self, kind: type) -> list[Any]:
        return [row for row in self.added if isinstance(row, kind)]


SCENARIO = [
    evidence("INC-000010", severity="LOW", situation="CONTAINED", analysis=analysis()),
    evidence("INC-000011", severity="CRITICAL", report_text="Gas leak, people trapped"),
    evidence("INC-000012", severity="MEDIUM"),
]


def run(monkeypatch: pytest.MonkeyPatch, role: RoleCode = RoleCode.CENTRAL_ADMIN) -> Recorder:
    monkeypatch.setattr(prioritisation, "gather", lambda *a, **k: list(SCENARIO))
    session = Recorder()
    prioritisation.prioritise(
        session,  # type: ignore[arg-type]
        make_user(role),
        IncidentFilters.build(lifecycle=IncidentLifecycle.UNRESOLVED),
        config=CONFIG,
        now=NOW,
    )
    return session


def test_run_is_stored_with_every_factor_and_audited(monkeypatch: pytest.MonkeyPatch) -> None:
    session = run(monkeypatch)
    (stored_run,) = session.of(PriorityRun)
    rows = session.of(IncidentPriority)
    assert session.commits == 1
    assert stored_run.incident_count == 3 and stored_run.visibility == "CITY"
    assert stored_run.filtered is False
    assert stored_run.config["weights"] == priority_rules.DEFAULT_WEIGHTS
    assert stored_run.config_fingerprint == CONFIG.fingerprint
    assert stored_run.level_counts == {"CRITICAL": 1, "HIGH": 0, "MEDIUM": 1, "LOW": 1}
    assert [r.rank for r in rows] == [1, 2, 3]
    assert rows[0].result["incident"]["incident_number"] == "INC-000011"
    assert rows[0].priority_level is P.CRITICAL
    assert {f["factor"] for f in rows[0].result["factors"]} == set(priority_rules.DEFAULT_WEIGHTS)
    assert all(r.run_id == stored_run.id for r in rows)
    assert rows[2].source_analysis_id == SCENARIO[0].analysis_id
    (audit,) = [a for a in session.of(AuditLog) if a.action == "INCIDENTS_PRIORITISED"]
    assert audit.new_values["executed"] is False
    assert audit.new_values["run_id"] == str(stored_run.id)
    assert audit.new_values["priority_changes"] == 3  # first prioritisation of all three
    assert len(audit.new_values["escalations"]) == 1  # the gas leak with people trapped


def test_department_admin_runs_within_their_visibility(monkeypatch: pytest.MonkeyPatch) -> None:
    session = run(monkeypatch, RoleCode.DEPARTMENT_ADMIN)
    assert session.of(PriorityRun)[0].visibility.startswith("DEPARTMENT:")


def test_field_workers_cannot_prioritise() -> None:
    with pytest.raises(PermissionDeniedError):
        prioritisation.prioritise(
            None,  # type: ignore[arg-type]
            make_user(RoleCode.FIELD_WORKER),
            IncidentFilters(),
            config=CONFIG,
        )


def test_too_many_incidents_asks_for_narrower_filters() -> None:
    with pytest.raises(UnprocessableError) as caught:
        prioritisation.gather(
            Recorder(count=prioritisation.MAX_INCIDENTS + 1),  # type: ignore[arg-type]
            make_user(RoleCode.CENTRAL_ADMIN),
            IncidentFilters(),
            now=NOW,
        )
    assert caught.value.code == "too_many_incidents"


def test_latest_run_when_none_exists() -> None:
    class Empty:
        def scalars(self, statement: Any) -> Any:
            return SimpleNamespace(first=lambda: None)

    with pytest.raises(NotFoundError) as caught:
        prioritisation.latest_run(Empty(), make_user(RoleCode.CENTRAL_ADMIN))  # type: ignore[arg-type]
    assert caught.value.code == "not_prioritised"


# ------------------------------------------------------------------------- endpoints

RUN_ID = uuid.uuid4()
CALLS = [
    ("POST", "/api/v1/decision-agent/prioritisations"),
    ("GET", "/api/v1/decision-agent/prioritisations"),
    ("GET", "/api/v1/decision-agent/prioritisations/latest"),
    ("GET", f"/api/v1/decision-agent/prioritisations/{RUN_ID}"),
    ("GET", f"/api/v1/decision-agent/incidents/{RUN_ID}/priority"),
]


@pytest.mark.parametrize(("method", "path"), CALLS)
def test_requires_authentication(client: TestClient, method: str, path: str) -> None:
    assert client.request(method, path).status_code == 401


@pytest.mark.parametrize(("method", "path"), CALLS)
def test_field_workers_are_refused(
    app: FastAPI, client: TestClient, method: str, path: str
) -> None:
    app.dependency_overrides[get_current_user] = lambda: make_user(RoleCode.FIELD_WORKER)
    app.dependency_overrides[get_db] = lambda: None
    response = client.request(method, path)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


def as_admin(app: FastAPI, session: Any) -> None:
    app.dependency_overrides[get_current_user] = lambda: make_user(RoleCode.CENTRAL_ADMIN)
    app.dependency_overrides[get_db] = lambda: session


def stored_items(monkeypatch: pytest.MonkeyPatch, session: Recorder) -> None:
    def items(_: Any, run_row: Any, **kw: Any) -> tuple[list[Any], int]:
        rows = [r for r in session.of(IncidentPriority) if r.run_id == run_row.id]
        if kw.get("levels"):
            rows = [r for r in rows if r.priority_level in kw["levels"]]
        return rows[kw["offset"] : kw["offset"] + kw["limit"]], len(rows)

    monkeypatch.setattr(prioritisation, "run_items", items)


def test_prioritise_endpoint_runs_the_central_agent(
    app: FastAPI, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = Recorder()
    as_admin(app, session)
    monkeypatch.setattr(prioritisation, "gather", lambda *a, **k: list(SCENARIO))
    stored_items(monkeypatch, session)
    response = client.post("/api/v1/decision-agent/prioritisations", params={"limit": 2})
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["agent"]["name"] == "UrbanATCDecisionAgent"
    assert "not a probability" in body["score_note"]
    assert body["incident_count"] == 3 and body["total"] == 3 and len(body["items"]) == 2
    assert body["items"][0]["priority_level"] == "CRITICAL"
    assert body["items"][0]["rank"] == 1
    assert body["config"]["weights"]["human_safety"] == 25
    assert body["filters"]["lifecycle"] == "UNRESOLVED"
    assert body["notes"]
    first = body["items"][0]
    assert {f["status"] for f in first["factors"]} >= {"KNOWN", "UNKNOWN"}
    assert first["reasoning"] and first["ranking_reason"]


def test_read_endpoints_return_stored_runs(
    app: FastAPI, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = run(monkeypatch)
    stored_run = session.of(PriorityRun)[0]
    as_admin(app, None)
    stored_items(monkeypatch, session)
    monkeypatch.setattr(prioritisation, "latest_run", lambda *a: stored_run)
    monkeypatch.setattr(prioritisation, "get_run", lambda *a: stored_run)
    latest = client.get("/api/v1/decision-agent/prioritisations/latest", params={"level": "LOW"})
    assert latest.status_code == 200, latest.text
    assert [i["priority_level"] for i in latest.json()["items"]] == ["LOW"]
    assert latest.json()["total"] == 1
    one = client.get(f"/api/v1/decision-agent/prioritisations/{stored_run.id}")
    assert one.json()["run_id"] == str(stored_run.id) and len(one.json()["items"]) == 3

    row = session.of(IncidentPriority)[0]
    row.run = stored_run
    monkeypatch.setattr(prioritisation, "incident_priority", lambda *a: row)
    entry = client.get(f"/api/v1/decision-agent/incidents/{row.incident_id}/priority")
    assert entry.status_code == 200, entry.text
    assert entry.json()["rank"] == 1 and entry.json()["run"]["run_id"] == str(stored_run.id)

    monkeypatch.setattr(prioritisation, "history", lambda *a, **k: ([stored_run], 1))
    history = client.get("/api/v1/decision-agent/prioritisations")
    assert history.json()["items"][0]["level_counts"]["CRITICAL"] == 1


@pytest.mark.parametrize(
    ("method", "path", "params", "code"),
    [
        (
            "POST",
            "/prioritisations",
            {"lifecycle": "CLOSED", "status": "REPORTED"},
            "status_outside_lifecycle",
        ),
        ("POST", "/prioritisations", {"limit": 0}, "validation_error"),
        ("GET", "/prioritisations/latest", {"level": "URGENT"}, "validation_error"),
        ("GET", "/prioritisations/not-a-uuid", {}, "validation_error"),
    ],
)
def test_invalid_requests(
    app: FastAPI, client: TestClient, method: str, path: str, params: dict[str, Any], code: str
) -> None:
    as_admin(app, None)
    response = client.request(method, f"/api/v1/decision-agent{path}", params=params)
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == code


def test_prioritisation_is_part_of_the_single_central_agent() -> None:
    app = create_app(make_settings())
    agent = app.state.decision_agent
    state = app.state._state  # noqa: SLF001
    assert [v for v in state.values() if type(v).__name__.endswith("Agent")] == [agent]
    assert callable(agent.prioritise_incidents)
