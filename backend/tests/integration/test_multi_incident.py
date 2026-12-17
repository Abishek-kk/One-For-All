"""Multi-incident management against real PostgreSQL + PostGIS (Firebase mocked): filters,
one entry per incident, analysis states, possible duplicates and access scope."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.firebase import VerifiedToken
from app.core.config import Settings
from app.db.session import get_db
from app.intelligence import service as intelligence
from app.main import create_app
from app.models import AgentDecision, AuditLog, Incident, IncidentAnalysis, User
from app.models.enums import DecisionType, EntityType
from tests.auth_helpers import FakeTokenVerifier
from tests.integration.test_urban_state import department_id, people  # noqa: F401
from tests.test_multi_incident import complete_result

pytestmark = pytest.mark.integration

NOW = datetime.now(UTC)
LON, LAT = 80.2500, 13.0600
# About 30 m and 1.1 km north of (LON, LAT).
NEAR_LAT, FAR_LAT = LAT + 0.00027, LAT + 0.01


@pytest.fixture
def api(session: Session, db_settings: Settings, people: dict[str, User]) -> Iterator[TestClient]:  # noqa: F811
    app = create_app(db_settings)
    app.state.token_verifier = FakeTokenVerifier(
        {k: VerifiedToken(uid=f"uid-p7-{k}", email=None, email_verified=False) for k in people}
    )
    app.dependency_overrides[get_db] = lambda: session
    with TestClient(app) as client:
        yield client


@pytest.fixture
def scene(session: Session, people: dict[str, User]) -> dict[str, Incident]:  # noqa: F811
    water = department_id(session, "WATER")
    power = department_id(session, "ELECTRICITY")

    def incident(
        title: str, reporter: str, lat: float, *, dept: Any = water, **kw: Any
    ) -> Incident:
        row = Incident(
            title=title,
            description="d",
            incident_type="WATER_PIPELINE_LEAKAGE",
            department_id=dept,
            reported_by=people[reporter].id,
            severity=kw.pop("severity", "HIGH"),
            location=f"SRID=4326;POINT({LON} {lat})",
            **kw,
        )
        session.add(row)
        return row

    rows = {
        "leak": incident(
            "Main burst", "worker", LAT, severity="CRITICAL", reported_at=NOW - timedelta(hours=1)
        ),
        # The same leak reported again 30 minutes later, 30 m away: a possible duplicate.
        "leak_again": incident(
            "Water on the road", "other_worker", NEAR_LAT, reported_at=NOW - timedelta(minutes=30)
        ),
        "verified": incident(
            "Low pressure", "other_worker", FAR_LAT, status="VERIFIED", severity="MEDIUM"
        ),
        # Same place as the leak but ten days earlier: not a duplicate.
        "old": incident("Old leak", "worker", LAT, reported_at=NOW - timedelta(days=10)),
        "resolved": incident(
            "Fixed leak",
            "worker",
            LAT,
            status="RESOLVED",
            reported_at=NOW - timedelta(hours=2),
            resolved_at=NOW - timedelta(hours=1),
        ),
        # Another department at the same place: never a duplicate of a water incident.
        "outage": incident("Feeder trip", "power_admin", LAT, dept=power),
        "running": incident("Hydrant leak", "worker", FAR_LAT + 0.01, severity="LOW"),
    }
    session.flush()

    def analysis(row: Incident, result: Any, visibility: str, **kw: Any) -> IncidentAnalysis:
        record = IncidentAnalysis(
            incident_id=row.id,
            analysis_result=result,
            model_name="RULE_BASED_ONLY",
            analysis_status="COMPLETED_WITHOUT_AI",
            input_fingerprint="0" * 64,
            visibility=visibility,
            **kw,
        )
        session.add(record)
        return record

    analysis(rows["leak"], complete_result(), "CITY")
    analysis(rows["leak_again"], {"risk_level": "HIGH"}, f"DEPARTMENT:{water}")
    # Two analyses: only the newest one is listed, and the incident still appears once.
    analysis(
        rows["verified"],
        complete_result(risk_level="LOW"),
        "CITY",
        created_at=NOW - timedelta(hours=2),
    )
    rows_latest = analysis(rows["verified"], complete_result(risk_level="MEDIUM"), "CITY")
    session.add(
        AuditLog(
            actor_id=None,
            action=intelligence.SCHEDULED,
            entity_type=EntityType.INCIDENT,
            entity_id=rows["running"].id,
        )
    )
    # Two decisions: only the newest (created now, by default) is listed.
    for risk, older in (("LOW", {"created_at": NOW - timedelta(minutes=10)}), ("HIGH", {})):
        session.add(
            AgentDecision(
                decision_type=DecisionType.INCIDENT_RESPONSE,
                incident_id=rows["leak"].id,
                decision_result={"recommended_actions": [{}, {}]},
                risk_level=risk,
                immediate_review_required=risk == "HIGH",
                model_name="RULE_BASED_ONLY",
                ai_status="NOT_CONFIGURED",
                visibility="CITY",
                review_status="PENDING",
                **older,
            )
        )
    session.flush()
    rows["latest_analysis_id"] = rows_latest.id  # type: ignore[assignment]
    return rows


def listing(api: TestClient, who: str, **params: Any) -> Any:
    response = api.get(
        "/api/v1/decision-agent/incidents",
        params=params,
        headers={"Authorization": f"Bearer {who}"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def ids(body: dict[str, Any]) -> list[str]:
    return [item["incident"]["id"] for item in body["items"]]


def test_default_list_is_every_unresolved_incident_once(
    api: TestClient, scene: dict[str, Any]
) -> None:
    body = listing(api, "central")
    unresolved = {"leak", "leak_again", "verified", "old", "outage", "running"}
    assert set(ids(body)) == {str(scene[k].id) for k in unresolved}
    assert len(ids(body)) == len(set(ids(body))) == body["total"] == 6
    assert body["summary"]["by_lifecycle"] == {"ACTIVE": 1, "PENDING": 5}
    assert body["summary"]["by_department"] == {"ELECTRICITY": 1, "WATER": 5}
    # Newest first by default.
    reported = [datetime.fromisoformat(item["incident"]["reported_at"]) for item in body["items"]]
    assert reported == sorted(reported, reverse=True)


def test_analysis_states_and_latest_records(api: TestClient, scene: dict[str, Any]) -> None:
    items = {item["incident"]["id"]: item for item in listing(api, "central")["items"]}
    leak = items[str(scene["leak"].id)]
    assert leak["analysis_state"] == "COMPLETED" and leak["ready_for_decision"] is True
    assert leak["latest_decision"]["risk_level"] == "HIGH"  # the newest of two
    assert leak["latest_decision"]["actions"] == 2

    broken = items[str(scene["leak_again"].id)]
    assert broken["analysis_state"] == "INCOMPLETE"
    assert broken["analysis_issues"] and broken["ready_for_decision"] is False

    verified = items[str(scene["verified"].id)]
    assert verified["analysis"]["analysis_id"] == str(scene["latest_analysis_id"])
    assert verified["analysis"]["risk_level"] == "MEDIUM"
    assert verified["lifecycle"] == "ACTIVE"

    assert items[str(scene["running"].id)]["analysis_state"] == "PENDING"
    assert items[str(scene["old"].id)]["analysis_state"] == "NOT_ANALYSED"
    assert items[str(scene["old"].id)]["analysis"] is None


def test_possible_duplicates_are_flagged_not_merged(api: TestClient, scene: dict[str, Any]) -> None:
    items = {item["incident"]["id"]: item for item in listing(api, "central")["items"]}
    leak, again = items[str(scene["leak"].id)], items[str(scene["leak_again"].id)]
    assert [d["incident_id"] for d in leak["possible_duplicates"]] == [str(scene["leak_again"].id)]
    assert [d["incident_id"] for d in again["possible_duplicates"]] == [str(scene["leak"].id)]
    assert 20 < leak["possible_duplicates"][0]["distance_m"] < 40
    # Ten days apart, another department, or closed: not flagged.
    assert items[str(scene["old"].id)]["possible_duplicates"] == []
    assert items[str(scene["outage"].id)]["possible_duplicates"] == []


def test_department_admin_sees_only_their_department_and_visible_analyses(
    api: TestClient, scene: dict[str, Any]
) -> None:
    body = listing(api, "water_admin")
    assert str(scene["outage"].id) not in ids(body)
    assert body["total"] == 5
    items = {item["incident"]["id"]: item for item in body["items"]}
    # The leak's analysis and decision were built from city-wide data.
    assert items[str(scene["leak"].id)]["analysis_state"] == "RESTRICTED"
    assert items[str(scene["leak"].id)]["latest_decision"] is None
    assert items[str(scene["leak_again"].id)]["analysis_state"] == "INCOMPLETE"
    assert listing(api, "power_admin")["total"] == 1


def test_filters(api: TestClient, scene: dict[str, Any]) -> None:
    def only(**params: Any) -> set[str]:
        return set(ids(listing(api, "central", limit=200, **params)))

    def of(*keys: str) -> set[str]:
        return {str(scene[k].id) for k in keys}

    assert only(department="ELECTRICITY") == of("outage")
    assert only(status="VERIFIED") == of("verified")
    assert only(lifecycle="ACTIVE") == of("verified")
    assert only(lifecycle="CLOSED") == of("resolved")
    assert only(lifecycle="ALL") == of(
        "leak", "leak_again", "verified", "old", "resolved", "outage", "running"
    )
    assert only(severity="CRITICAL") == of("leak")
    old_day = (NOW - timedelta(days=10)).date().isoformat()
    assert only(reported_from=old_day, reported_to=old_day) == of("old")
    assert str(scene["old"].id) not in only(reported_from=(NOW - timedelta(days=1)).isoformat())
    near = only(latitude=LAT, longitude=LON, radius_m=100)
    assert near == of("leak", "leak_again", "old", "outage")
    box = f"{LON - 0.001},{FAR_LAT - 0.001},{LON + 0.001},{FAR_LAT + 0.001}"
    assert only(bbox=box) == of("verified")


def test_sorting_and_paging(api: TestClient, scene: dict[str, Any]) -> None:
    by_distance = listing(
        api, "central", latitude=NEAR_LAT, longitude=LON, radius_m=5000, sort="distance"
    )
    assert by_distance["items"][0]["incident"]["id"] == str(scene["leak_again"].id)
    distances = [item["distance_m"] for item in by_distance["items"]]
    assert distances == sorted(distances) and distances[0] < 1
    by_severity = listing(api, "central", sort="severity")
    assert by_severity["items"][0]["incident"]["severity"] == "CRITICAL"
    assert by_severity["items"][-1]["incident"]["severity"] == "LOW"
    first, second = listing(api, "central", limit=4), listing(api, "central", limit=4, offset=4)
    assert first["total"] == second["total"] == 6
    assert not set(ids(first)) & set(ids(second))
    assert len(ids(first)) + len(ids(second)) == 6


def test_incident_list_shares_the_filters_and_field_workers_see_their_own(
    api: TestClient, scene: dict[str, Any]
) -> None:
    def get(who: str, **params: Any) -> Any:
        response = api.get(
            "/api/v1/incidents", params=params, headers={"Authorization": f"Bearer {who}"}
        )
        assert response.status_code == 200, response.text
        return response.json()

    mine = get("worker", lifecycle="UNRESOLVED")
    assert {i["id"] for i in mine["items"]} == {
        str(scene[k].id) for k in ("leak", "old", "running")
    }
    assert get("worker")["total"] == 4  # every status, including the resolved one
    assert get("central", department="WATER", severity="CRITICAL")["total"] == 1
    refused = api.get(
        "/api/v1/decision-agent/incidents", headers={"Authorization": "Bearer worker"}
    )
    assert refused.status_code == 403


def test_listing_changes_nothing(api: TestClient, session: Session, scene: dict[str, Any]) -> None:
    def counts() -> tuple[int, ...]:
        return tuple(
            session.scalar(select(func.count()).select_from(model)) or 0
            for model in (Incident, IncidentAnalysis, AgentDecision, AuditLog)
        )

    before = counts()
    listing(api, "central")
    listing(api, "water_admin", lifecycle="ALL")
    assert counts() == before
    session.refresh(scene["leak"])
    assert scene["leak"].status == "REPORTED"
