"""Planned-work conflict detection against real PostgreSQL + PostGIS (Firebase mocked).

Planned works, official register entries and the CONFIRMED dependency (configured fixture) are
hand-written (fixture_data); the two road segments come from the shipped OpenStreetMap data
(real_data). Detection runs city-wide, so assertions look only at the pairs made here.
"""

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.service import to_authenticated_user
from app.gis import importer
from app.gis.dependencies import Dependency
from app.models import PlannedWork, PlannedWorkConflict, User, WorkConflictEvent
from app.models.enums import (
    ConflictCertainty,
    ConflictEventType,
    ConflictResolution,
    ConflictStatus,
    PlannedWorkStatus,
)
from app.services import work_conflict_service as service
from tests.integration.test_urban_state import (  # noqa: F401 (fixtures)
    DATA_DIR,
    api,
    collection,
    configured,
    department_id,
    people,
    point_asset,
)

pytestmark = pytest.mark.integration
NOW = datetime.now(UTC)
PS = (80.2300, 13.0400)  # OFF-PS-1, pumping station (official register, fixture)
TRF = (80.2302, 13.0400)  # OFF-TRF-1, about 22 m east; OFF-PS-1 depends on it (CONFIRMED)
S, CONFIRMED, POTENTIAL = ConflictStatus, ConflictCertainty.CONFIRMED, ConflictCertainty.POTENTIAL


def square(lon: float, lat: float, half: float = 0.0001) -> str:
    x0, x1, y0, y1 = lon - half, lon + half, lat - half, lat + half
    return f"SRID=4326;POLYGON(({x0} {y0}, {x1} {y0}, {x1} {y1}, {x0} {y1}, {x0} {y0}))"


def add_work(
    session: Session,
    users: dict[str, User],
    title: str,
    department: str,
    point: tuple[float, float],
    days: tuple[float, float],
    *,
    requirements: tuple[str, ...] = (),
    zone: str | None = None,
    submitter: str = "worker",
    status: PlannedWorkStatus = PlannedWorkStatus.APPROVED,
) -> PlannedWork:
    row = PlannedWork(
        title=title,
        description="Integration test work.",
        department_id=department_id(session, department),
        submitted_by=users[submitter].id,
        work_type="MAINTENANCE",
        location_description="Test site",
        location=f"SRID=4326;POINT({point[0]} {point[1]})",
        geometry=zone,
        planned_start=NOW + timedelta(days=days[0]),
        planned_end=NOW + timedelta(days=days[1]),
        coordination_requirements=list(requirements),
        status=status,
    )
    session.add(row)
    session.flush()
    return row


def stored(session: Session, a: PlannedWork, b: PlannedWork) -> PlannedWorkConflict | None:
    first, second = sorted([a.id, b.id])
    return session.scalars(
        select(PlannedWorkConflict).where(
            PlannedWorkConflict.work_a_id == first, PlannedWorkConflict.work_b_id == second
        )
    ).one_or_none()


@pytest.fixture
def works(session: Session, people: dict[str, User]) -> dict[str, PlannedWork]:  # noqa: F811
    importer.import_assets(
        session,
        collection(
            point_asset("OFF-PS-1", "WATER_ASSET", *PS),
            point_asset("OFF-TRF-1", "ELECTRICITY_ASSET", *TRF),
        ),
        data_source="OFFICIAL:TEST",
    )
    return {
        # Names the pump in its record; drawn zone around it.
        "pump": add_work(
            session, people, "Pump overhaul at OFF-PS-1", "WATER", PS, (2, 6), zone=square(*PS)
        ),
        # Names the transformer feeding the pump and shuts it down.
        "feeder": add_work(
            session,
            people,
            "Transformer OFF-TRF-1 maintenance",
            "ELECTRICITY",
            TRF,
            (3, 5),
            requirements=("POWER_SHUTDOWN",),
            submitter="power_admin",
        ),
        # GPS point only, about 22 m north of the pump's zone.
        "valve": add_work(session, people, "Valve check", "WATER", (80.2300, 13.0403), (4, 8)),
        # Same time, 3 km away.
        "far": add_work(session, people, "Meter survey", "WATER", (80.25, 13.06), (2, 6)),
    }


@pytest.mark.fixture_data
def test_detects_confirmed_and_potential_conflicts(
    session: Session,
    people: dict[str, User],  # noqa: F811
    works: dict[str, PlannedWork],
    configured: list[Dependency],  # noqa: F811
) -> None:
    detection = service.run(session, dependencies=configured, actor_id=people["central"].id)
    assert detection.scope == "CITY" and detection.counts["new"] >= 2

    dependent = stored(session, works["pump"], works["feeder"])
    assert dependent is not None and dependent.certainty == CONFIRMED
    assert dependent.status == S.OPEN and dependent.cross_department is True
    assert {"SCHEDULE_OVERLAP", "DEPENDENT_INFRASTRUCTURE"} <= set(dependent.confirmed_types)
    ground = next(g for g in dependent.detail["grounds"] if g["type"] == "DEPENDENT_INFRASTRUCTURE")
    assert ground["dependency"]["evidence"] == "Feeder map 7"
    assert ground["dependency"]["interruptions"] == ["POWER_SHUTDOWN"]
    assert dependent.overlap_start is not None and dependent.overlap_end is not None

    nearby = stored(session, works["pump"], works["valve"])
    assert nearby is not None and nearby.certainty == POTENTIAL
    assert "LOCATION_OVERLAP" in nearby.conflict_types
    assert nearby.distance_m is not None and 0 < nearby.distance_m <= 50
    assert stored(session, works["pump"], works["far"]) is None

    events = session.scalars(
        select(WorkConflictEvent).where(WorkConflictEvent.conflict_id == dependent.id)
    ).all()
    assert [e.event_type for e in events] == [ConflictEventType.DETECTED]


@pytest.mark.fixture_data
def test_redetection_keeps_reopens_and_clears(
    session: Session,
    people: dict[str, User],  # noqa: F811
    works: dict[str, PlannedWork],
    configured: list[Dependency],  # noqa: F811
) -> None:
    service.run(session, dependencies=configured)
    second = service.run(session, dependencies=configured)
    assert second.counts["unchanged"] >= 2
    conflict = stored(session, works["pump"], works["valve"])
    assert conflict is not None and conflict.detection_count == 2

    water_admin = to_authenticated_user(people["water_admin"])
    service.change_status(session, water_admin, conflict.id, S.ACKNOWLEDGED, "Looking at it")
    assert conflict.status == S.ACKNOWLEDGED

    # The schedule changed materially: the acknowledgement no longer covers it.
    works["valve"].planned_end += timedelta(days=1)
    session.flush()
    service.run(session, dependencies=configured, work_id=works["valve"].id)
    session.refresh(conflict)
    assert conflict.status == S.OPEN and conflict.status_changed_by is None

    # A closed work's conflicts are cleared, with the reason.
    works["valve"].status = PlannedWorkStatus.CANCELLED
    session.flush()
    detection = service.run(session, dependencies=configured, work_id=works["valve"].id)
    session.refresh(conflict)
    assert conflict.status == S.CLEARED and "CANCELLED" in (conflict.status_note or "")
    assert detection.counts["cleared"] >= 1
    kinds = [e.event_type for e in service.events(session, conflict.id)]
    assert kinds == [
        ConflictEventType.DETECTED,
        ConflictEventType.ACKNOWLEDGED,
        ConflictEventType.REOPENED,
        ConflictEventType.CLEARED,
    ]


def post(client: TestClient, who: str, path: str, body: dict[str, Any] | None = None) -> Any:
    return client.post(
        f"/api/v1/planned-work-conflicts{path}",
        headers={"Authorization": f"Bearer {who}"},
        json=body,
    )


def listed(client: TestClient, who: str, **params: Any) -> list[dict[str, Any]]:
    response = client.get(
        "/api/v1/planned-work-conflicts",
        headers={"Authorization": f"Bearer {who}"},
        params=params,
    )
    assert response.status_code == 200, response.text
    return response.json()["items"]


@pytest.mark.fixture_data
def test_api_scope_and_management(
    api: TestClient,  # noqa: F811
    session: Session,
    works: dict[str, PlannedWork],
) -> None:
    assert post(api, "water_admin", "/detect").status_code == 403  # city-wide: central only
    pump = str(works["pump"].id)
    assert post(api, "power_admin", "/detect", {"work_id": pump}).status_code == 403
    run = post(api, "water_admin", "/detect", {"work_id": pump})
    assert run.status_code == 200, run.text
    body = run.json()
    assert body["scope"] == "WORK" and body["not_visible"] >= 1  # the Electricity pair

    def pairs(items: list[dict[str, Any]]) -> set[frozenset[str]]:
        return {frozenset(w["id"] for w in item["works"]) for item in items}

    pump_valve = frozenset({pump, str(works["valve"].id)})
    pump_feeder = frozenset({pump, str(works["feeder"].id)})
    assert pump_valve in pairs(body["conflicts"]) and pump_feeder not in pairs(body["conflicts"])
    assert pump_valve in pairs(listed(api, "water_admin", work_id=pump))
    assert pump_feeder not in pairs(listed(api, "water_admin", work_id=pump))
    assert not pairs(listed(api, "power_admin", work_id=pump))
    central = listed(api, "central", work_id=pump, certainty="CONFIRMED")
    assert pump_feeder in pairs(central)

    conflict = stored(session, works["pump"], works["valve"])
    assert conflict is not None
    url = f"/{conflict.id}"
    assert (
        api.get(
            f"/api/v1/planned-work-conflicts{url}", headers={"Authorization": "Bearer power_admin"}
        ).status_code
        == 404
    )
    assert post(api, "water_admin", f"{url}/acknowledge", {"note": "Seen"}).status_code == 200
    unknown = {"resolution": "RESCHEDULED", "note": "Moved by agreement.", "alternative_id": "ALT9"}
    rejected = post(api, "water_admin", f"{url}/resolve", unknown)
    assert rejected.status_code == 422 and rejected.json()["error"]["code"] == "unknown_alternative"
    resolved = post(
        api,
        "water_admin",
        f"{url}/resolve",
        {"resolution": ConflictResolution.COORDINATED, "note": "Crews will share the site."},
    )
    assert resolved.status_code == 200 and resolved.json()["status"] == "RESOLVED"
    again = post(api, "water_admin", f"{url}/dismiss", {"note": "Not a real conflict."})
    assert again.status_code == 409
    reopened = post(api, "water_admin", f"{url}/reopen", {"note": "The valve check moved."})
    assert reopened.status_code == 200 and reopened.json()["resolution"] is None
    events = api.get(
        f"/api/v1/planned-work-conflicts{url}", headers={"Authorization": "Bearer water_admin"}
    ).json()["events"]
    assert [e["event_type"] for e in events][-3:] == ["ACKNOWLEDGED", "RESOLVED", "REOPENED"]


@pytest.mark.real_data
def test_works_on_a_real_dual_carriageway_affect_the_same_road(
    session: Session,
    people: dict[str, User],  # noqa: F811
    configured: list[Dependency],  # noqa: F811
) -> None:
    data = json.loads((DATA_DIR / "osm" / "chennai-central" / "roads.geojson").read_text("utf-8"))
    segments = [
        f
        for f in data["features"]
        if f["properties"]["asset_code"] in ("OSM-W157911936", "OSM-W157915162")
    ]
    importer.import_assets(session, collection(*segments), data_source="OPENSTREETMAP")
    west = segments[0]["geometry"]["coordinates"][0]
    east = segments[0]["geometry"]["coordinates"][-1]
    a = add_work(
        session, people, "Drain desilting", "WATER", west, (2, 6), requirements=("ROAD_CLOSURE",)
    )
    b = add_work(
        session,
        people,
        "Signal cabling",
        "ELECTRICITY",
        east,
        (3, 7),
        requirements=("TRAFFIC_DIVERSION",),
        submitter="power_admin",
    )
    service.run(session, dependencies=configured)
    conflict = stored(session, a, b)
    assert conflict is not None and conflict.certainty == POTENTIAL
    assert (
        "SAME_ROAD" in conflict.conflict_types and "LOCATION_OVERLAP" not in conflict.conflict_types
    )
    road = next(g for g in conflict.detail["grounds"] if g["type"] == "SAME_ROAD")
    assert road["data_basis"] == "REAL"
    assert {x["reference"] for x in road["assets"]} <= {"OSM-W157911936", "OSM-W157915162"}


@pytest.mark.fixture_data
def test_database_refuses_inconsistent_conflicts(session: Session, people: dict[str, User]) -> None:  # noqa: F811
    a = add_work(session, people, "One", "WATER", PS, (2, 6))
    b = add_work(session, people, "Two", "WATER", PS, (3, 7))
    first, second = sorted([a.id, b.id])
    base: dict[str, Any] = {
        "work_a_id": first,
        "work_b_id": second,
        "certainty": POTENTIAL,
        "severity": "LOW",
        "conflict_types": ["SCHEDULE_OVERLAP", "LOCATION_OVERLAP"],
        "confirmed_types": ["SCHEDULE_OVERLAP"],
        "cross_department": False,
        "uses_simulated_data": False,
        "fingerprint": "x" * 64,
        "detail": {},
        "rules_version": "1.0",
        "first_detected_at": NOW,
        "last_detected_at": NOW,
    }
    cases = {
        "ordered_pair": {"work_a_id": second, "work_b_id": first},
        "confirmed_needs_two_grounds": {"certainty": CONFIRMED},
        "resolution_when_resolved": {"resolution": ConflictResolution.ACCEPTED},
        "decision_has_note": {"status": S.DISMISSED, "status_note": "short"},
        "conflict_types_values": {"conflict_types": ["SCHEDULE_OVERLAP"], "confirmed_types": []},
    }
    for name, change in cases.items():
        with pytest.raises(IntegrityError, match=name), session.begin_nested():
            session.add(PlannedWorkConflict(**{**base, **change}))
            session.flush()
    session.add(PlannedWorkConflict(**base))
    session.flush()
