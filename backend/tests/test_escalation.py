"""Emergency escalation and priority explanation: the deterministic escalation rules in
emergency, non-emergency and uncertain-data scenarios; human safety in the ranking; data
issues; stored escalations, notifications, overrides, priority changes and their audit; the
automatic check after analysis; the explanation (with a mocked Gemini, never a live call) and
the API. No database: sessions are faked and readers monkeypatched. The SQL is covered by
tests/integration/test_escalation.py."""

import json
import uuid
from datetime import timedelta
from functools import partial
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from fastapi import BackgroundTasks, FastAPI
from fastapi.testclient import TestClient

from app.api.v1.endpoints import intelligence as intelligence_endpoint
from app.auth.dependencies import get_current_user
from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError
from app.db.session import get_db
from app.intelligence import (
    decision_explainer,
    escalation,
    escalation_rules,
    prioritisation,
    priority_explanation,
    priority_rules,
    service,
)
from app.intelligence.decision_explainer import GeminiDecisionExplainer, PriorityNarrative
from app.intelligence.escalation import Candidate
from app.intelligence.gemini import InterpreterUnavailableError
from app.models import (
    AuditLog,
    EscalationEvent,
    IncidentPriority,
    Notification,
    PriorityChange,
    PriorityOverride,
    PriorityRun,
)
from app.models.enums import (
    EscalationLevel,
    EscalationStatus,
    EscalationTrigger,
    NotificationType,
    PriorityChangeType,
    PriorityLevel,
    RoleCode,
)
from app.schemas.prioritisation import PrioritisedIncident
from tests.auth_helpers import ELECTRICITY_ID, WATER_ID, make_user
from tests.test_intelligence_automatic import FakeSession, fake_incident, fake_request
from tests.test_prioritisation import (
    CONFIG,
    NOW,
    SCENARIO,
    Recorder,
    analysis,
    evidence,
    place,
    rule,
    run,
)

P = PriorityLevel
E = EscalationLevel


def assess(ev: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    item = prioritisation.assess(ev, CONFIG, NOW)
    return item, item["escalation"]


def rule_ids(assessment: dict[str, Any]) -> list[str]:
    return [r["rule_id"] for r in assessment["rules"]]


def conflict_decision() -> dict[str, Any]:
    return {
        "conflicts": [
            {
                "description": "Restore water or keep the area de-energised",
                "options": [{"option_id": "O1", "protects": ["LIFE_SAFETY"]}],
            }
        ]
    }


# ------------------------------------------------------------------ emergency scenarios


def test_reported_life_threat_is_an_emergency_even_unverified_and_unanalysed() -> None:
    item, result = assess(
        evidence(severity="MEDIUM", report_text="Live wire in the water, a child was injured")
    )
    assert result["escalate"] and result["level"] is E.EMERGENCY
    assert rule_ids(result)[0] == "LIFE_THREAT_REPORTED"  # human safety first
    assert result["human_safety_risk"] is True
    (first,) = [r for r in result["rules"] if r["rule_id"] == "LIFE_THREAT_REPORTED"]
    assert first["basis"] == "REPORT"
    assert "live wire" in first["evidence"][0] and "injur" in first["evidence"][0]
    assert any("not verified it yet" in c for c in result["caveats"])
    assert P(item["priority_level"]) in (P.HIGH, P.CRITICAL)  # never left below HIGH


def test_life_safety_hazard_backed_by_real_data_is_an_emergency_and_at_least_high() -> None:
    hazard = analysis(potential_impacts=[rule("WATER_TO_ELECTRICAL_EXPOSURE", "ELECTRICITY")])
    item, result = assess(evidence(severity="LOW", situation="CONTAINED", analysis=hazard))
    assert result["level"] is E.EMERGENCY
    assert rule_ids(result) == ["LIFE_SAFETY_HAZARD"]
    assert result["rules"][0]["basis"] == "RECORDED_DATA"
    assert item["priority_level"] is P.HIGH
    raised = {r["rule_id"]: r["effect"] for r in item["rules_applied"]}
    assert raised["LIFE_SAFETY_RISK"] == "RAISED"


def test_life_safety_conflict_in_the_agent_decision_is_an_emergency() -> None:
    _, result = assess(evidence(severity="LOW", analysis=analysis(), decision=conflict_decision()))
    assert result["level"] is E.EMERGENCY
    assert "central agent weighs life safety" in result["rules"][0]["evidence"][0]


def test_critical_incidents_are_escalated_urgent_and_the_highest_level_wins() -> None:
    _, severe = assess(evidence(severity="CRITICAL", analysis=analysis()))
    assert severe["level"] is E.URGENT
    assert "CRITICAL_SEVERITY_REPORTED" in rule_ids(severe)
    assert severe["human_safety_risk"] is False

    item, both = assess(
        evidence(severity="CRITICAL", situation="ESCALATING", report_text="Gas leak, fire")
    )
    assert item["priority_level"] is P.CRITICAL
    assert both["level"] is E.EMERGENCY  # EMERGENCY outranks URGENT
    assert rule_ids(both)[:1] == ["LIFE_THREAT_REPORTED"]
    assert {"CRITICAL_PRIORITY", "CRITICAL_SEVERITY_REPORTED"} <= set(rule_ids(both))


def test_immediate_review_and_a_hospital_at_risk_are_urgent() -> None:
    _, review = assess(evidence(analysis=analysis(requires_immediate_human_review=True)))
    assert rule_ids(review) == ["IMMEDIATE_REVIEW_REQUIRED"] and review["level"] is E.URGENT

    near = analysis(potential_impacts=[place("HOSPITAL", 120)])
    item, hospital = assess(evidence(severity="CRITICAL", situation="ESCALATING", analysis=near))
    assert item["priority_level"] in (P.HIGH, P.CRITICAL)
    assert "CRITICAL_FACILITY_AT_RISK" in rule_ids(hospital)


# -------------------------------------------------------------- non-emergency scenarios


def test_minor_incidents_are_not_escalated() -> None:
    _, minor = assess(evidence(severity="LOW", situation="CONTAINED", analysis=analysis()))
    assert minor == {
        **minor,
        "escalate": False,
        "level": None,
        "rules": [],
        "human_safety_risk": False,
    }
    # Medium severity, no emergency words: unknown safety holds the priority at MEDIUM but is
    # no emergency.
    _, medium = assess(evidence(severity="MEDIUM"))
    assert medium["escalate"] is False


def test_a_hospital_nearby_alone_does_not_escalate_a_low_priority() -> None:
    near = analysis(potential_impacts=[place("HOSPITAL", 50)])
    item, result = assess(evidence(severity="LOW", situation="CONTAINED", analysis=near))
    assert P(item["priority_level"]) in (P.LOW, P.MEDIUM)
    assert result["escalate"] is False


# ---------------------------------------------------------------- uncertain-data scenarios


def test_a_serious_report_whose_safety_cannot_be_assessed_is_escalated() -> None:
    failed = evidence(
        severity="HIGH", analysis_state="FAILED", analysis_notes=["The analysis failed."]
    )
    _, result = assess(failed)
    assert rule_ids(result) == ["SAFETY_UNASSESSED"]
    assert result["level"] is E.URGENT
    assert result["rules"][0]["basis"] == "MISSING_DATA"


def test_an_analysis_in_progress_is_waited_for_but_never_hides_reported_danger() -> None:
    _, pending = assess(evidence(severity="HIGH", analysis_state="PENDING"))
    assert pending["escalate"] is False  # checked again when the analysis finishes
    _, danger = assess(evidence(analysis_state="PENDING", report_text="Smoke from the transformer"))
    assert danger["level"] is E.EMERGENCY
    assert any("still in progress" in c for c in danger["caveats"])


def test_unverified_or_simulated_life_safety_data_never_escalates_on_its_own() -> None:
    unverified = analysis(
        unverified_impacts=[rule("WATER_TO_ELECTRICAL_EXPOSURE", "ELECTRICITY", "UNVERIFIED")]
    )
    item, result = assess(evidence(severity="LOW", situation="CONTAINED", analysis=unverified))
    assert result["escalate"] is False
    assert any("unverified or simulated data only" in c for c in result["caveats"])
    assert "LIFE_SAFETY_RISK" not in {r["rule_id"] for r in item["rules_applied"]}


def test_a_rejected_analysis_never_suppresses_an_escalation() -> None:
    rejected = {
        "severity": "HIGH",
        "analysis_state": "COMPLETED",
        "analysis": None,
        "analysis_notes": ["An administrator rejected the latest analysis; it is not used."],
    }
    _, danger = assess(
        evidence(**rejected, report_text="Electrocution risk: cable lying in the water")
    )
    assert danger["level"] is E.EMERGENCY and rule_ids(danger) == ["LIFE_THREAT_REPORTED"]
    _, unknown = assess(evidence(**rejected))
    assert rule_ids(unknown) == ["SAFETY_UNASSESSED"]


def test_malformed_records_never_break_the_rules() -> None:
    broken = evidence(
        analysis={"risk": "not a dict", "potential_impacts": "nope", "sources_used": None},
        decision={"conflicts": "nope"},
    )
    _, result = assess(broken)
    assert isinstance(result["escalate"], bool)


def test_only_new_findings_create_a_new_escalation() -> None:
    _, result = assess(evidence(severity="CRITICAL", analysis=analysis()))
    stored = result["rules"]
    assert escalation_rules.is_new(result, None, None)
    assert not escalation_rules.is_new(result, "URGENT", stored)  # the same again
    assert not escalation_rules.is_new(result, "EMERGENCY", [*stored, {"rule_id": "X"}])
    assert escalation_rules.is_new(result, "URGENT", [])  # a rule not escalated before
    _, worse = assess(evidence(severity="CRITICAL", report_text="fire"))
    assert escalation_rules.is_new(worse, "URGENT", worse["rules"])  # level rose
    _, calm = assess(evidence(severity="LOW", situation="CONTAINED", analysis=analysis()))
    assert not escalation_rules.is_new(calm, None, None)


def test_escalation_rules_use_no_ai() -> None:
    import inspect

    for module in (escalation_rules, priority_rules):
        imported = {v.__name__ for v in vars(module).values() if inspect.ismodule(v)}
        assert not any("gemini" in name or "explainer" in name for name in imported), imported


# -------------------------------------------------------- ranking and data issues


def test_human_safety_ranks_first_within_a_level() -> None:
    hazard = evidence(
        "INC-SAFETY", severity="LOW", situation="CONTAINED", report_text="Smoke at the pump"
    )
    bigger = evidence(
        "INC-SCORE",
        severity="CRITICAL",
        situation="ESCALATING",
        analysis=analysis(potential_impacts=[place("HOSPITAL", 900)]),
    )
    items = [prioritisation.assess(ev, CONFIG, NOW) for ev in (bigger, hazard)]
    assert items[0]["score"] > items[1]["score"]
    assert {i["priority_level"] for i in items} == {P.HIGH}
    ranked = priority_rules.rank(items)
    assert [r["incident"]["incident_number"] for r in ranked] == ["INC-SAFETY", "INC-SCORE"]
    assert "higher human-safety risk" in ranked[0]["ranking_reason"]


def test_an_override_ranks_the_incident_and_keeps_the_computed_level() -> None:
    items = [prioritisation.assess(ev, CONFIG, NOW) for ev in SCENARIO]
    critical = next(i for i in items if i["priority_level"] is P.CRITICAL)
    critical["override"] = {
        "override_id": uuid.uuid4(),
        "priority_level": P.LOW,
        "reason": "Duplicate of INC-000001, handled there.",
        "overridden_by": uuid.uuid4(),
        "overridden_by_role": RoleCode.CENTRAL_ADMIN,
        "created_at": NOW,
    }
    critical["effective_level"] = P.LOW
    ranked = priority_rules.rank(items)
    numbers = [r["incident"]["incident_number"] for r in ranked]
    # Below the MEDIUM incident; still above the other LOW one: human safety first.
    assert numbers == ["INC-000012", "INC-000011", "INC-000010"]
    assert "higher human-safety risk" in critical["ranking_reason"]
    assert critical["priority_level"] is P.CRITICAL
    assert any("overridden by an administrator" in line for line in critical["reasoning"])
    assert priority_rules.level_counts(ranked)["CRITICAL"] == 0
    PrioritisedIncident.model_validate(critical)


def issues(item: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    return {(i["kind"], i["subject"]): i for i in item["data_issues"]}


def test_data_issues_name_what_is_missing_outdated_or_unreliable() -> None:
    unanalysed = prioritisation.assess(
        evidence(analysis_notes=["Not analysed yet."], updated_at=NOW - timedelta(days=9)),
        CONFIG,
        NOW,
    )
    found = issues(unanalysed)
    assert ("UNRELIABLE", "Incident report") in found  # not verified
    assert ("OUTDATED", "Incident report") in found  # 9 days old
    population = found[("MISSING", "Affected population")]
    assert population["affects"] == ["affected_population"]
    assert population["points_at_stake"] == 10.0

    stale = prioritisation.assess(
        evidence(
            status="VERIFIED",
            analysis=analysis(
                confidence_level="LOW",
                potential_impacts=[place("HOSPITAL", 80, simulated=True)],
            ),
            analysis_stale=True,
        ),
        CONFIG,
        NOW,
    )
    found = issues(stale)
    assert ("OUTDATED", "Incident analysis") in found
    assert ("UNRELIABLE", "Incident analysis") in found  # LOW confidence
    assert ("UNRELIABLE", "Critical facility impact") in found  # simulated record
    assert ("UNRELIABLE", "Incident report") not in found  # verified


def test_gathered_records_explain_why_they_were_not_used() -> None:
    from tests.test_prioritisation import build_evidence, stored_analysis, stored_decision

    incident = fake_incident(id=uuid.uuid4())
    from app.services.multi_incident_service import Related

    ev = build_evidence(
        incident,
        Related(
            analyses={incident.id: stored_analysis(incident.id, review_status="REJECTED")},
            decisions={incident.id: stored_decision(created_at=NOW - timedelta(days=1))},
        ),
    )
    kinds = {(i["kind"], i["subject"]) for i in ev.data_issues}
    assert ("UNRELIABLE", "Incident analysis") in kinds
    assert ev.department_id == incident.department_id


# ------------------------------------------------------------------ storing escalations


def candidate(ev: Any, entry_id: uuid.UUID | None = None) -> Candidate:
    item = prioritisation.assess(ev, CONFIG, NOW)
    return Candidate(ev, item["escalation"], item, entry_id)


def stored_escalation(**overrides: Any) -> EscalationEvent:
    values: dict[str, Any] = {
        "id": uuid.uuid4(),
        "incident_id": uuid.uuid4(),
        "level": E.URGENT,
        "status": EscalationStatus.OPEN,
        "trigger": EscalationTrigger.PRIORITISATION,
        "rules": [escalation_rules._rule("CRITICAL_SEVERITY_REPORTED", ["severity=CRITICAL"])],
        "priority_level": P.HIGH,
        "score": 45.0,
        "visibility": "CITY",
        "detail": {"caveats": ["c"], "data_issues": [], "notified": 2},
        "created_at": NOW - timedelta(hours=1),
    }
    values.update(overrides)
    return EscalationEvent(**values)


@pytest.fixture
def admins(monkeypatch: pytest.MonkeyPatch) -> list[uuid.UUID]:
    people = [uuid.uuid4(), uuid.uuid4()]
    monkeypatch.setattr(escalation, "recipients", lambda session, department_id: people)
    return people


def test_a_new_escalation_is_stored_notified_and_audited(admins: list[uuid.UUID]) -> None:
    session = Recorder()
    ev = evidence("INC-000077", report_text="Gas leak near the school", department_id=WATER_ID)
    entry_id = uuid.uuid4()
    (row,) = escalation.record_escalations(
        session,  # type: ignore[arg-type]
        [candidate(ev, entry_id), candidate(evidence(severity="LOW", analysis=analysis()))],
        trigger=EscalationTrigger.PRIORITISATION,
        visibility="CITY",
        now=NOW,
    )
    assert row.level is E.EMERGENCY and row.status is EscalationStatus.OPEN
    assert row.incident_id == ev.incident_id and row.incident_priority_id == entry_id
    assert row.detail["human_safety_risk"] is True and row.detail["notified"] == 2
    assert row.previous_escalation_id is None
    notes = session.of(Notification)
    assert [n.recipient_id for n in notes] == admins
    assert all(n.notification_type is NotificationType.EMERGENCY_ESCALATION for n in notes)
    assert notes[0].related_entity_id == ev.incident_id
    assert notes[0].title.startswith("EMERGENCY: INC-000077")
    assert "nothing has been done automatically" in notes[0].message
    (audit,) = session.of(AuditLog)
    assert audit.action == "INCIDENT_ESCALATED" and audit.actor_id is None
    assert audit.new_values["executed"] is False
    assert audit.new_values["rules"] == ["LIFE_THREAT_REPORTED"]


def test_the_same_findings_are_not_escalated_twice(
    monkeypatch: pytest.MonkeyPatch, admins: list[uuid.UUID]
) -> None:
    ev = evidence(severity="CRITICAL", analysis=analysis())
    c = candidate(ev)
    previous = stored_escalation(
        incident_id=ev.incident_id,
        status=EscalationStatus.ACKNOWLEDGED,
        rules=c.assessment["rules"],
    )
    monkeypatch.setattr(escalation, "latest_escalations", lambda s, ids: {ev.incident_id: previous})
    session = Recorder()
    created = escalation.record_escalations(
        session,  # type: ignore[arg-type]
        [c],
        trigger=EscalationTrigger.ANALYSIS,
        visibility="CITY",
        now=NOW,
    )
    assert created == [] and session.added == []


def test_a_more_serious_finding_supersedes_the_open_escalation(
    monkeypatch: pytest.MonkeyPatch, admins: list[uuid.UUID]
) -> None:
    ev = evidence(severity="CRITICAL", report_text="fire in the substation")
    previous = stored_escalation(incident_id=ev.incident_id)
    monkeypatch.setattr(escalation, "latest_escalations", lambda s, ids: {ev.incident_id: previous})
    session = Recorder()
    (row,) = escalation.record_escalations(
        session,  # type: ignore[arg-type]
        [candidate(ev)],
        trigger=EscalationTrigger.PRIORITISATION,
        visibility="CITY",
        now=NOW,
    )
    assert previous.status is EscalationStatus.SUPERSEDED
    assert session.flushes == 1  # before the new OPEN row (one open per incident)
    assert row.previous_escalation_id == previous.id and row.level is E.EMERGENCY
    assert session.of(AuditLog)[0].new_values["superseded_escalation_id"] == str(previous.id)


def test_a_prioritisation_stores_changes_and_escalations_in_one_commit(
    monkeypatch: pytest.MonkeyPatch, admins: list[uuid.UUID]
) -> None:
    session = run(monkeypatch)
    entries = {r.result["incident"]["incident_number"]: r for r in session.of(IncidentPriority)}
    assert session.commits == 1
    (escalated,) = session.of(EscalationEvent)
    assert escalated.incident_priority_id == entries["INC-000011"].id
    assert escalated.trigger is EscalationTrigger.PRIORITISATION
    changes = session.of(PriorityChange)
    assert len(changes) == 3 and all(c.change_type is PriorityChangeType.COMPUTED for c in changes)
    assert all(c.from_level is None and c.visibility == "CITY" for c in changes)
    assert all(e.effective_level == e.priority_level for e in entries.values())
    assert entries["INC-000011"].result["escalation"]["level"] == "EMERGENCY"


def test_computed_changes_record_only_new_levels_with_their_reasons() -> None:
    items = priority_rules.rank([prioritisation.assess(ev, CONFIG, NOW) for ev in SCENARIO])
    stored = [(i, uuid.uuid4()) for i in items]
    critical, medium, low = items
    previous = {
        critical["incident"]["incident_id"]: SimpleNamespace(
            priority_level=P.HIGH,
            score=40.0,
            run_id=uuid.uuid4(),
            result={
                "priority_level": "HIGH",
                "score": 40.0,
                "factors": [{"factor": "human_safety", "points": 0.0}],
                "rules_applied": [],
            },
        ),
        medium["incident"]["incident_id"]: SimpleNamespace(
            priority_level=medium["priority_level"], score=medium["score"], run_id=None, result={}
        ),
    }
    changes = escalation.computed_changes(
        previous,  # type: ignore[arg-type]
        stored,
        run_id=uuid.uuid4(),
        visibility="CITY",
        now=NOW,
    )
    by_incident = {c.incident_id: c for c in changes}
    assert medium["incident"]["incident_id"] not in by_incident  # unchanged level
    raised = by_incident[critical["incident"]["incident_id"]]
    assert raised.from_level is P.HIGH and raised.to_level is P.CRITICAL
    assert raised.detail["factor_changes"][0]["factor"] == "human_safety"
    assert "LIFE_THREAT" in raised.detail["rules_added"]
    assert raised.reason.startswith("HIGH to CRITICAL")
    first = by_incident[low["incident"]["incident_id"]]
    assert first.from_level is None and first.reason.startswith("First prioritisation")


# ---------------------------------------------------------------------------- overrides


@pytest.fixture
def incident(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    row = fake_incident(id=uuid.uuid4(), reported_by=uuid.uuid4())
    monkeypatch.setattr(escalation.incident_service, "get_visible", lambda s, u, i: row)
    return row


def active_override(incident_id: uuid.UUID, role: RoleCode, level: P = P.HIGH) -> PriorityOverride:
    return PriorityOverride(
        id=uuid.uuid4(),
        incident_id=incident_id,
        priority_level=level,
        reason="Earlier override reason.",
        overridden_by=uuid.uuid4(),
        overridden_by_role=role,
        created_at=NOW - timedelta(hours=1),
    )


def override(user: Any, incident: Any, level: P = P.LOW, session: Any = None) -> Any:
    return escalation.set_override(
        session or Recorder(),
        user,
        incident.id,
        level,
        "Confirmed duplicate of INC-000001 on site.",
        now=NOW,
    )


def test_an_override_is_stored_with_its_reason_and_audited(
    monkeypatch: pytest.MonkeyPatch, incident: SimpleNamespace
) -> None:
    user = make_user(RoleCode.DEPARTMENT_ADMIN)
    previous = active_override(incident.id, RoleCode.DEPARTMENT_ADMIN)
    monkeypatch.setattr(escalation, "active_overrides", lambda s, ids: {incident.id: previous})
    entry = SimpleNamespace(id=uuid.uuid4(), priority_level=P.CRITICAL, score=71.0, run_id=None)
    monkeypatch.setattr(escalation, "latest_entry", lambda s, v, i: entry)
    session = Recorder()
    row = override(user, incident, session=session)
    assert row.priority_level is P.LOW and row.computed_level is P.CRITICAL
    assert row.overridden_by == user.user_id and row.overridden_by_role is RoleCode.DEPARTMENT_ADMIN
    assert row.incident_priority_id == entry.id
    assert previous.cleared_at == NOW and previous.clear_reason == escalation.REPLACED
    (change,) = session.of(PriorityChange)
    assert change.change_type is PriorityChangeType.OVERRIDE_SET
    assert (change.from_level, change.to_level) == (P.HIGH, P.LOW)
    assert change.reason.startswith("Confirmed duplicate") and change.visibility is None
    (audit,) = session.of(AuditLog)
    assert audit.action == "PRIORITY_OVERRIDDEN" and audit.actor_id == user.user_id
    assert audit.new_values["reason"].startswith("Confirmed duplicate")
    assert session.commits == 1


def test_overrides_are_only_for_authorised_administrators(
    monkeypatch: pytest.MonkeyPatch, incident: SimpleNamespace
) -> None:
    with pytest.raises(PermissionDeniedError):  # another department
        override(make_user(RoleCode.DEPARTMENT_ADMIN, department_id=ELECTRICITY_ID), incident)
    with pytest.raises(PermissionDeniedError):
        override(make_user(RoleCode.FIELD_WORKER), incident)
    with pytest.raises(PermissionDeniedError) as own:
        override(make_user(RoleCode.CENTRAL_ADMIN, user_id=incident.reported_by), incident)
    assert own.value.code == "own_submission"

    central = active_override(incident.id, RoleCode.CENTRAL_ADMIN)
    monkeypatch.setattr(escalation, "active_overrides", lambda s, ids: {incident.id: central})
    with pytest.raises(PermissionDeniedError) as outranked:
        override(make_user(RoleCode.DEPARTMENT_ADMIN), incident)
    assert outranked.value.code == "central_override"
    assert override(make_user(RoleCode.CENTRAL_ADMIN), incident).priority_level is P.LOW


def test_closed_incidents_cannot_be_overridden(incident: SimpleNamespace) -> None:
    incident.status = "RESOLVED"
    with pytest.raises(ConflictError) as caught:
        override(make_user(RoleCode.CENTRAL_ADMIN), incident)
    assert caught.value.code == "incident_closed"


def test_an_open_emergency_must_be_acknowledged_before_lowering_below_high(
    monkeypatch: pytest.MonkeyPatch, incident: SimpleNamespace
) -> None:
    open_emergency = stored_escalation(incident_id=incident.id, level=E.EMERGENCY)
    monkeypatch.setattr(
        escalation, "latest_escalations", lambda s, ids: {incident.id: open_emergency}
    )
    admin = make_user(RoleCode.CENTRAL_ADMIN)
    with pytest.raises(ConflictError) as caught:
        override(admin, incident, P.MEDIUM)
    assert caught.value.code == "escalation_open"
    assert override(admin, incident, P.HIGH).priority_level is P.HIGH  # not lowering
    open_emergency.status = EscalationStatus.ACKNOWLEDGED
    assert override(admin, incident, P.LOW).priority_level is P.LOW
    assert open_emergency.status is EscalationStatus.ACKNOWLEDGED  # never closed by it


def test_clearing_an_override_needs_one_and_is_recorded(
    monkeypatch: pytest.MonkeyPatch, incident: SimpleNamespace
) -> None:
    admin = make_user(RoleCode.CENTRAL_ADMIN)
    with pytest.raises(NotFoundError) as none:
        escalation.clear_override(Recorder(), admin, incident.id, "No longer needed now.")  # type: ignore[arg-type]
    assert none.value.code == "no_override"
    active = active_override(incident.id, RoleCode.DEPARTMENT_ADMIN, P.LOW)
    monkeypatch.setattr(escalation, "active_overrides", lambda s, ids: {incident.id: active})
    session = Recorder()
    row = escalation.clear_override(
        session,  # type: ignore[arg-type]
        admin,
        incident.id,
        "Site visit shows it is serious.",
        now=NOW,
    )
    assert row is active and row.cleared_by == admin.user_id and row.cleared_at == NOW
    (change,) = session.of(PriorityChange)
    assert change.change_type is PriorityChangeType.OVERRIDE_CLEARED
    assert change.from_level is P.LOW and change.to_level is None  # never prioritised here
    assert session.of(AuditLog)[0].action == "PRIORITY_OVERRIDE_CLEARED"


# ----------------------------------------------------------------------- acknowledging


class Session(Recorder):
    def __init__(self, row: Any) -> None:
        super().__init__()
        self.row = row

    def get(self, kind: type, key: Any, **kwargs: Any) -> Any:
        assert kwargs.get("with_for_update") is True
        return self.row if self.row is not None and self.row.id == key else None


def test_acknowledging_an_escalation(incident: SimpleNamespace) -> None:
    row = stored_escalation(incident_id=incident.id, level=E.EMERGENCY)
    admin = make_user(RoleCode.DEPARTMENT_ADMIN)
    session = Session(row)
    escalation.acknowledge(session, admin, row.id, "Crew on site.", now=NOW)  # type: ignore[arg-type]
    assert row.status is EscalationStatus.ACKNOWLEDGED
    assert (row.acknowledged_by, row.acknowledged_at) == (admin.user_id, NOW)
    assert row.acknowledgement_note == "Crew on site."
    (audit,) = session.of(AuditLog)
    assert audit.action == "ESCALATION_ACKNOWLEDGED"
    with pytest.raises(ConflictError) as again:
        escalation.acknowledge(session, admin, row.id, None, now=NOW)  # type: ignore[arg-type]
    assert again.value.code == "escalation_not_open"
    with pytest.raises(NotFoundError):
        escalation.acknowledge(session, admin, uuid.uuid4(), None)  # type: ignore[arg-type]
    with pytest.raises(PermissionDeniedError):
        escalation.acknowledge(session, make_user(RoleCode.FIELD_WORKER), row.id, None)  # type: ignore[arg-type]


def test_evidence_outside_the_callers_visibility_is_withheld() -> None:
    row = stored_escalation(
        rules=[escalation_rules._rule("LIFE_SAFETY_HAZARD", ["Restricted feeder F-12"])]
    )
    department = escalation.escalation_out(row, make_user(RoleCode.DEPARTMENT_ADMIN))
    assert department["evidence_hidden"] is True
    assert department["rules"][0]["evidence"] == [] and department["caveats"] == []
    assert department["rules"][0]["rule_id"] == "LIFE_SAFETY_HAZARD"
    city = escalation.escalation_out(row, make_user(RoleCode.CENTRAL_ADMIN))
    assert city["rules"][0]["evidence"] == ["Restricted feeder F-12"]


# --------------------------------------------------------- the check right after analysis


def test_an_incident_is_checked_at_once_as_its_department_sees_it(
    monkeypatch: pytest.MonkeyPatch, admins: list[uuid.UUID]
) -> None:
    row = fake_incident(id=uuid.uuid4(), description="A worker was injured by a live wire.")
    monkeypatch.setattr(prioritisation.incident_service, "load", lambda s, i: row)
    seen: list[Any] = []

    def gathered(session: Any, viewer: Any, incidents: list[Any], *, now: Any) -> list[Any]:
        seen.append(viewer)
        return [evidence(incident_id=row.id, report_text=row.description)]

    monkeypatch.setattr(prioritisation, "_evidence", gathered)
    session = Recorder()
    (created,) = prioritisation.check_incident(
        session,  # type: ignore[arg-type]
        row.id,
        config=CONFIG,
        trigger=EscalationTrigger.ANALYSIS,
        now=NOW,
    )
    assert seen[0].department_id == row.department_id
    assert created.visibility == f"DEPARTMENT:{row.department_id}"
    assert created.trigger is EscalationTrigger.ANALYSIS and created.level is E.EMERGENCY
    assert created.incident_priority_id is None
    assert session.commits == 1

    row.status = "CLOSED"
    closed = prioritisation.check_incident(
        Recorder(),  # type: ignore[arg-type]
        row.id,
        config=CONFIG,
        trigger=EscalationTrigger.ANALYSIS,
    )
    assert closed == []


def test_the_check_follows_every_automatic_analysis_even_a_failed_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service.incident_service, "load", lambda s, i: fake_incident())
    checked: list[uuid.UUID] = []
    for outcome in ("stored", RuntimeError("PostGIS down")):

        def fake_run(*args: Any, outcome: Any = outcome, **kwargs: Any) -> Any:
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

        monkeypatch.setattr(service, "_run", fake_run)
        service.run_scheduled(
            lambda: FakeSession([]),
            uuid.uuid4(),
            interpreter=None,
            load_dependencies=list,
            followup=lambda session, incident_id: checked.append(incident_id),
        )
    assert len(checked) == 2

    def broken(session: Any, incident_id: Any) -> None:
        raise RuntimeError("escalation check failed")

    service.run_followup(lambda: FakeSession([]), uuid.uuid4(), broken)  # never raises


def test_submission_queues_the_escalation_check(monkeypatch: pytest.MonkeyPatch) -> None:
    agent = SimpleNamespace(check_escalation=lambda *a, **k: None)
    request = fake_request()
    request.app.state.decision_agent = agent
    background = BackgroundTasks()
    monkeypatch.setattr(service, "mark_scheduled", lambda session, incident_id: None)
    queued = intelligence_endpoint.schedule_analysis(
        request,  # type: ignore[arg-type]
        background,
        FakeSession([]),  # type: ignore[arg-type]
        uuid.uuid4(),
    )
    assert queued is True
    followup = background.tasks[0].kwargs["followup"]
    assert isinstance(followup, partial)
    assert followup.keywords == {"trigger": EscalationTrigger.ANALYSIS}

    off = fake_request(auto=False)
    off.app.state.decision_agent = agent
    background = BackgroundTasks()
    incident_id = uuid.uuid4()
    queued = intelligence_endpoint.schedule_analysis(
        off,  # type: ignore[arg-type]
        background,
        FakeSession([]),  # type: ignore[arg-type]
        incident_id,
    )
    assert queued is False
    (task,) = background.tasks
    assert task.func is service.run_followup
    assert task.args[1] == incident_id
    assert task.args[2].keywords == {"trigger": EscalationTrigger.SUBMISSION}


# ------------------------------------------------------------------------- explanation


class FakeExplainer:
    model_name = "gemini-test"

    def __init__(self, outcome: Any = None) -> None:
        self.outcome = outcome
        self.calls: list[dict[str, Any]] = []

    def explain_priority(self, facts: dict[str, Any]) -> PriorityNarrative:
        self.calls.append(facts)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome or PriorityNarrative(
            summary="CRITICAL priority: a gas leak with people trapped was reported.",
            key_points=["Human safety comes first."],
            data_cautions=["The report is not verified yet."],
        )


def stored_entry(monkeypatch: pytest.MonkeyPatch, number: str = "INC-000011") -> Any:
    session = run(monkeypatch)
    stored_run = session.of(PriorityRun)[0]
    row = next(
        r for r in session.of(IncidentPriority) if r.result["incident"]["incident_number"] == number
    )
    row.run = stored_run
    row.ai_explanation = None
    return row


def test_priority_facts_for_gemini_hold_only_the_recorded_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    row = stored_entry(monkeypatch)
    facts = decision_explainer.priority_facts(row.result)
    text = json.dumps(facts)
    assert facts["computed_level"] == "CRITICAL"
    assert facts["escalation"]["escalated"] is True
    assert "not a probability" in facts["score_meaning"]
    assert "override" not in text and "coordinates" not in text and "reported_by" not in text


def test_ai_explanation_is_validated_and_never_required(monkeypatch: pytest.MonkeyPatch) -> None:
    facts = decision_explainer.priority_facts(stored_entry(monkeypatch).result)
    ok = decision_explainer.explain_priority(FakeExplainer(), facts)
    assert ok["status"] == "SUCCEEDED" and ok["label"].startswith("AI-generated")
    assert decision_explainer.explain_priority(None, facts)["status"] == "NOT_CONFIGURED"
    down = FakeExplainer(InterpreterUnavailableError("Gemini did not answer in time."))
    assert decision_explainer.explain_priority(down, facts)["status"] == "UNAVAILABLE"
    crashed = FakeExplainer(RuntimeError("boom"))
    assert decision_explainer.explain_priority(crashed, facts)["status"] == "UNAVAILABLE"
    invented = FakeExplainer(PriorityNarrative(summary="This is LOW priority."))
    rejected = decision_explainer.explain_priority(invented, facts)
    assert rejected["status"] == "INVALID_RESPONSE" and "LOW" in rejected["error"]
    odds = FakeExplainer(PriorityNarrative(summary="There is a 70% chance of injury."))
    assert decision_explainer.explain_priority(odds, facts)["status"] == "INVALID_RESPONSE"


def test_gemini_priority_explanation_round_trip_is_validated() -> None:
    narrative = {"summary": "HIGH priority because of the report.", "key_points": ["a"] * 9}

    def handler(request: httpx.Request) -> httpx.Response:
        assert "deterministic rules have" in request.content.decode().lower()
        text = json.dumps(narrative)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})

    explainer = GeminiDecisionExplainer(
        api_key="k",
        model="gemini-test",
        base_url="https://gemini.example/v1beta",
        timeout=5,
        transport=httpx.MockTransport(handler),
    )
    result = explainer.explain_priority({"computed_level": "HIGH"})
    assert result.summary.startswith("HIGH") and result.key_points == ["a"]  # capped, deduped


def test_the_explanation_shows_factors_issues_override_and_escalation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    row = stored_entry(monkeypatch)
    block = {
        "override_id": uuid.uuid4(),
        "priority_level": P.HIGH,
        "reason": "Fire service already on site.",
        "overridden_by": uuid.uuid4(),
        "overridden_by_role": RoleCode.CENTRAL_ADMIN,
        "created_at": NOW,
    }
    content = priority_explanation.build(
        row.result,
        run_created_at=NOW,
        incident_status="UNDER_REVIEW",
        incident_updated_at=NOW + timedelta(hours=1),
        override=block,
        escalation=escalation.escalation_out(
            stored_escalation(level=E.EMERGENCY), make_user(RoleCode.CENTRAL_ADMIN)
        ),
        ai=decision_explainer.not_requested(None),
        now=NOW + timedelta(days=2),
    )
    assert content["computed_level"] == "CRITICAL" and content["effective_level"] == "HIGH"
    points = [f["points"] for f in content["contributions"]]
    assert points == sorted(points, reverse=True)
    assert abs(sum(f["share_of_score"] for f in content["contributions"]) - 100) < 1
    subjects = [(i["kind"], i["subject"]) for i in content["data_issues"]]
    assert subjects[:2] == [("OUTDATED", "This priority"), ("OUTDATED", "This priority")]
    assert ("MISSING", "Affected population") in subjects
    assert content["data_issue_counts"]["MISSING"] >= 1
    text = "\n".join(content["summary"])
    assert "HIGH priority by an administrator's override (computed: CRITICAL)" in text
    assert "not a probability" in text
    assert "Escalation rules met (EMERGENCY" in text
    assert "Override reason: Fire service already on site." in text

    legacy = {k: v for k, v in row.result.items() if k not in ("data_issues", "escalation")}
    old = priority_explanation.build(
        legacy,
        run_created_at=NOW,
        incident_status="REPORTED",
        incident_updated_at=NOW,
        override=None,
        escalation=None,
        ai=decision_explainer.not_requested(None),
        now=NOW,
    )
    assert old["escalation_assessment"] is None and old["data_issues"]
    assert priority_explanation.LEGACY in old["summary"]


def explain_setup(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch, explainer: Any
) -> tuple[Any, Recorder]:
    row = stored_entry(monkeypatch)
    monkeypatch.setattr(prioritisation, "incident_priority", lambda *a: row)
    monkeypatch.setattr(
        prioritisation.incident_service,
        "get_visible",
        lambda *a: fake_incident(id=row.incident_id, updated_at=NOW - timedelta(hours=3)),
    )
    monkeypatch.setattr(escalation, "active_overrides", lambda s, ids: {})
    monkeypatch.setattr(escalation, "latest_escalations", lambda s, ids: {})
    session = Recorder()
    app.dependency_overrides[get_current_user] = lambda: make_user(RoleCode.CENTRAL_ADMIN)
    app.dependency_overrides[get_db] = lambda: session
    app.state.decision_agent.explainer = explainer
    return row, session


def test_explanation_endpoint_uses_the_central_agent_and_keeps_its_ai_explanation(
    app: FastAPI, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    explainer = FakeExplainer()
    row, session = explain_setup(app, monkeypatch, explainer)
    url = f"/api/v1/decision-agent/incidents/{row.incident_id}/priority-explanation"
    first = client.get(url)
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["computed_level"] == "CRITICAL" and body["effective_level"] == "CRITICAL"
    assert body["escalation_assessment"]["level"] == "EMERGENCY"
    assert body["escalation_assessment"]["rules"][0]["rule_id"] == "LIFE_THREAT_REPORTED"
    assert body["ai_explanation"]["status"] == "SUCCEEDED"
    assert body["ai_explanation"]["cached"] is False
    assert body["run"]["run_id"] == str(row.run.id)
    assert "not a probability" in body["score_note"]
    assert {i["kind"] for i in body["data_issues"]} >= {"MISSING", "UNRELIABLE"}
    assert row.ai_explanation["status"] == "SUCCEEDED" and session.commits >= 1

    app.state.decision_agent.explainer = FakeExplainer(RuntimeError("must not be called"))
    again = client.get(url).json()["ai_explanation"]
    assert again["status"] == "SUCCEEDED" and again["cached"] is True
    assert len(explainer.calls) == 1


def test_explanation_without_ai_or_without_gemini(
    app: FastAPI, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    explainer = FakeExplainer()
    row, _ = explain_setup(app, monkeypatch, explainer)
    url = f"/api/v1/decision-agent/incidents/{row.incident_id}/priority-explanation"
    skipped = client.get(url, params={"include_ai": "false"}).json()
    assert skipped["ai_explanation"]["status"] == "NOT_REQUESTED" and explainer.calls == []
    assert skipped["summary"][0].startswith("CRITICAL priority")
    app.state.decision_agent.explainer = None
    unconfigured = client.get(url).json()["ai_explanation"]
    assert unconfigured["status"] == "NOT_CONFIGURED" and row.ai_explanation is None


# ------------------------------------------------------------------------------- the API

ID = uuid.uuid4()
CALLS = [
    ("GET", "/emergencies", None),
    ("POST", f"/escalations/{ID}/acknowledge", {}),
    ("GET", f"/incidents/{ID}/priority-explanation", None),
    ("POST", f"/incidents/{ID}/priority-override", {"priority_level": "LOW", "reason": "x" * 12}),
    ("POST", f"/incidents/{ID}/priority-override/clear", {"reason": "x" * 12}),
    ("GET", f"/incidents/{ID}/priority-history", None),
]


@pytest.mark.parametrize(("method", "path", "body"), CALLS)
def test_new_endpoints_require_authentication(
    client: TestClient, method: str, path: str, body: Any
) -> None:
    response = client.request(method, f"/api/v1/decision-agent{path}", json=body)
    assert response.status_code == 401


@pytest.mark.parametrize(("method", "path", "body"), CALLS)
def test_new_endpoints_refuse_field_workers(
    app: FastAPI, client: TestClient, method: str, path: str, body: Any
) -> None:
    app.dependency_overrides[get_current_user] = lambda: make_user(RoleCode.FIELD_WORKER)
    app.dependency_overrides[get_db] = lambda: None
    response = client.request(method, f"/api/v1/decision-agent{path}", json=body)
    assert response.status_code == 403


def as_admin(app: FastAPI, role: RoleCode = RoleCode.CENTRAL_ADMIN) -> Any:
    user = make_user(role)
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: None
    return user


@pytest.mark.parametrize(
    "body",
    [
        {"priority_level": "LOW"},  # no reason
        {"priority_level": "LOW", "reason": "   too short   "},
        {"priority_level": "URGENT", "reason": "A perfectly good reason."},
        {"priority_level": "LOW", "reason": "A perfectly good reason.", "extra": 1},
    ],
)
def test_an_override_needs_a_valid_level_and_a_reason(
    app: FastAPI, client: TestClient, body: dict[str, Any]
) -> None:
    as_admin(app)
    response = client.post(f"/api/v1/decision-agent/incidents/{ID}/priority-override", json=body)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_override_endpoints(
    app: FastAPI, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = as_admin(app)
    row = active_override(ID, RoleCode.CENTRAL_ADMIN, P.MEDIUM)
    calls: list[Any] = []

    def fake_set(session: Any, who: Any, incident_id: Any, level: Any, reason: str) -> Any:
        calls.append((who, incident_id, level, reason))
        return row

    monkeypatch.setattr(escalation, "set_override", fake_set)
    response = client.post(
        f"/api/v1/decision-agent/incidents/{ID}/priority-override",
        json={"priority_level": "MEDIUM", "reason": "  Handled with INC-000001.  "},
    )
    assert response.status_code == 201, response.text
    assert response.json()["active"] is True and response.json()["priority_level"] == "MEDIUM"
    assert calls == [(user, ID, P.MEDIUM, "Handled with INC-000001.")]

    def conflict(*a: Any) -> None:
        raise ConflictError("Acknowledge first.", code="escalation_open")

    monkeypatch.setattr(escalation, "set_override", conflict)
    blocked = client.post(
        f"/api/v1/decision-agent/incidents/{ID}/priority-override",
        json={"priority_level": "LOW", "reason": "Handled with INC-000001."},
    )
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "escalation_open"

    row.cleared_at, row.cleared_by, row.clear_reason = NOW, user.user_id, "Not needed anymore."
    monkeypatch.setattr(escalation, "clear_override", lambda *a: row)
    cleared = client.post(
        f"/api/v1/decision-agent/incidents/{ID}/priority-override/clear",
        json={"reason": "Not needed anymore."},
    )
    assert cleared.status_code == 200 and cleared.json()["active"] is False


def test_emergencies_endpoint_lists_escalations_human_safety_first(
    app: FastAPI, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    as_admin(app, RoleCode.DEPARTMENT_ADMIN)
    incident = fake_incident(id=uuid.uuid4())
    stored = stored_escalation(incident_id=incident.id, level=E.EMERGENCY, visibility="CITY")
    row = SimpleNamespace(
        **{c.key: getattr(stored, c.key) for c in EscalationEvent.__table__.columns},
        incident=incident,
    )
    seen: dict[str, Any] = {}

    def listed(session: Any, user: Any, **kwargs: Any) -> Any:
        seen.update(kwargs)
        return [row], 1, {"EMERGENCY": 1, "URGENT": 0}

    monkeypatch.setattr(escalation, "emergencies", listed)
    monkeypatch.setattr(escalation, "active_overrides", lambda s, ids: {})
    response = client.get("/api/v1/decision-agent/emergencies")
    assert response.status_code == 200, response.text
    body = response.json()
    assert seen["statuses"] == [EscalationStatus.OPEN] and seen["levels"] is None
    assert body["open_counts"] == {"EMERGENCY": 1, "URGENT": 0}
    (item,) = body["items"]
    assert item["incident"]["incident_number"] == incident.incident_number
    assert item["escalation"]["level"] == "EMERGENCY"
    assert item["escalation"]["evidence_hidden"] is True  # built from city-wide records
    assert set(body["rules"]) == set(escalation_rules.RULES)

    client.get("/api/v1/decision-agent/emergencies", params={"status": "ACKNOWLEDGED"})
    assert seen["statuses"] == [EscalationStatus.ACKNOWLEDGED]
    bad = client.get("/api/v1/decision-agent/emergencies", params={"level": "CRITICAL"})
    assert bad.status_code == 422


def test_acknowledge_endpoint(
    app: FastAPI, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = as_admin(app)
    row = stored_escalation()
    notes: list[Any] = []

    def acknowledged(session: Any, who: Any, escalation_id: Any, note: Any) -> Any:
        notes.append(note)
        row.status, row.acknowledged_by, row.acknowledged_at = (
            EscalationStatus.ACKNOWLEDGED,
            who.user_id,
            NOW,
        )
        return row

    monkeypatch.setattr(escalation, "acknowledge", acknowledged)
    url = f"/api/v1/decision-agent/escalations/{row.id}/acknowledge"
    response = client.post(url, json={"note": "Crew dispatched by phone."})
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "ACKNOWLEDGED"
    assert response.json()["acknowledged_by"] == str(user.user_id)
    assert client.post(url).status_code == 200  # the note is optional
    assert notes == ["Crew dispatched by phone.", None]


def test_history_endpoint(
    app: FastAPI, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    as_admin(app)
    incident = fake_incident(id=uuid.uuid4())
    active = active_override(incident.id, RoleCode.CENTRAL_ADMIN, P.LOW)
    change = PriorityChange(
        id=uuid.uuid4(),
        incident_id=incident.id,
        change_type=PriorityChangeType.OVERRIDE_SET,
        from_level=P.CRITICAL,
        to_level=P.LOW,
        reason=active.reason,
        detail={"computed_level": "CRITICAL"},
        override_id=active.id,
        changed_by=active.overridden_by,
        created_at=NOW,
    )
    entry = SimpleNamespace(
        priority_level=P.CRITICAL, score=70.0, run=SimpleNamespace(created_at=NOW)
    )
    monkeypatch.setattr(
        escalation,
        "history",
        lambda *a, **k: escalation.History(
            incident=incident,  # type: ignore[arg-type]
            changes=[change],
            total=1,
            overrides=[active],
            escalations=[stored_escalation(incident_id=incident.id)],
            entry=entry,  # type: ignore[arg-type]
        ),
    )
    response = client.get(f"/api/v1/decision-agent/incidents/{incident.id}/priority-history")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["current"]["computed_level"] == "CRITICAL"
    assert body["current"]["effective_level"] == "LOW"
    assert body["changes"][0]["change_type"] == "OVERRIDE_SET"
    assert body["overrides"][0]["reason"] == active.reason
    assert body["escalations"][0]["status"] == "OPEN"
