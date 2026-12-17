"""Shared urban state, dependency graph and potential impacts against real PostgreSQL + PostGIS
(Firebase mocked)."""

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.endpoints.urban_state import get_dependencies
from app.auth.firebase import VerifiedToken
from app.core.config import Settings
from app.db.session import get_db
from app.gis import dependencies, importer
from app.gis.dependencies import Dependency
from app.main import create_app
from app.models import (
    AuditLog,
    Department,
    Incident,
    InfrastructureAsset,
    PlannedWork,
    Role,
    User,
)
from app.models.enums import DepartmentCode, EntityType, RelationshipBasis, RoleCode
from tests.auth_helpers import FakeTokenVerifier

pytestmark = pytest.mark.integration

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
# The SIMULATED sample transformer SIM-ELE-TRF-002; SIM-WTR-AST-005 (pumping station) depends
# on it in the shipped dependency configuration.
TRF_LON, TRF_LAT = 80.281947, 13.07895
NOW = datetime.now(UTC)


def collection(*features: dict[str, Any]) -> dict[str, Any]:
    return {"type": "FeatureCollection", "features": list(features)}


def point_asset(code: str, category: str, lon: float, lat: float) -> dict[str, Any]:
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [lon, lat]},
        "properties": {"asset_code": code, "name": code, "category": category},
    }


@pytest.fixture
def people(session: Session) -> dict[str, User]:
    departments = {d.code: d for d in session.scalars(select(Department))}
    roles = {r.code: r for r in session.scalars(select(Role))}
    specs = {
        "worker": ("WM-70001", RoleCode.FIELD_WORKER, DepartmentCode.WATER),
        "other_worker": ("WM-70002", RoleCode.FIELD_WORKER, DepartmentCode.WATER),
        "water_admin": ("WM-70003", RoleCode.DEPARTMENT_ADMIN, DepartmentCode.WATER),
        "power_admin": ("EL-70004", RoleCode.DEPARTMENT_ADMIN, DepartmentCode.ELECTRICITY),
        "central": ("CA-70005", RoleCode.CENTRAL_ADMIN, None),
    }
    users = {}
    for key, (employee_id, role, department) in specs.items():
        users[key] = User(
            employee_id=employee_id,
            full_name=key.title(),
            email=f"{key}.p7@city.gov.in",
            role=roles[role],
            department=departments[department] if department else None,
            firebase_uid=f"uid-p7-{key}",
        )
        session.add(users[key])
    session.flush()
    return users


@pytest.fixture
def configured() -> list[Dependency]:
    """The shipped configuration plus two declared dependencies between non-simulated assets."""
    return [
        *dependencies.load(DATA_DIR),
        Dependency(
            "OFF-PS-1", "OFF-TRF-1", "POWER_SUPPLY", RelationshipBasis.CONFIRMED, "Feeder map 7"
        ),
        Dependency("OFF-TANK-1", "OFF-PS-1", "WATER_SUPPLY", RelationshipBasis.CONFIRMED),
    ]


@pytest.fixture
def api(
    session: Session,
    db_settings: Settings,
    people: dict[str, User],
    configured: list[Dependency],
) -> Iterator[TestClient]:
    app = create_app(db_settings)
    app.state.token_verifier = FakeTokenVerifier(
        {
            key: VerifiedToken(uid=f"uid-p7-{key}", email=None, email_verified=False)
            for key in people
        }
    )
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_dependencies] = lambda: configured
    with TestClient(app) as client:
        yield client


def get(api: TestClient, who: str, path: str, **params: Any) -> Any:
    return api.get(f"/api/v1{path}", headers={"Authorization": f"Bearer {who}"}, params=params)


def department_id(session: Session, code: str) -> Any:
    return session.scalars(select(Department.id).where(Department.code == code)).one()


@pytest.fixture
def city(session: Session, people: dict[str, User]) -> dict[str, Any]:
    """Simulated sample assets, a public OSM road, a small official register, places,
    incidents and planned works."""
    simulated = json.loads(
        (DATA_DIR / "simulated" / "chennai_simulated_assets.geojson").read_text("utf-8")
    )
    importer.import_assets(session, simulated, data_source="SIMULATED")
    road = {
        "type": "Feature",
        # About 28 m north of the sample transformer.
        "geometry": {
            "type": "LineString",
            "coordinates": [[TRF_LON - 0.0005, TRF_LAT + 0.00025], [TRF_LON + 0.0005, 13.0792]],
        },
        "properties": {"asset_code": "OSM-RD-1", "name": "Sample Street", "category": "ROAD"},
    }
    importer.import_assets(session, collection(road), data_source="OPENSTREETMAP")
    importer.import_assets(
        session,
        collection(
            point_asset("OFF-PS-1", "WATER_ASSET", 80.2300, 13.0400),
            point_asset("OFF-TRF-1", "ELECTRICITY_ASSET", 80.2302, 13.0400),
            point_asset("OFF-TANK-1", "WATER_ASSET", 80.2400, 13.0400),
        ),
        data_source="OFFICIAL:TEST",
    )
    verified = session.scalars(
        select(InfrastructureAsset).where(InfrastructureAsset.asset_code == "OFF-TRF-1")
    ).one()
    verified.verification_status = "VERIFIED"
    verified.last_verified_at = NOW - timedelta(days=10)

    def place(ref: str, category: str, lon: float, lat: float) -> dict[str, Any]:
        return {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [lon, lat]},
            "properties": {
                "source_ref": ref,
                "name": f"{category.title()} {ref}",
                "category": category,
            },
        }

    importer.import_places(
        session,
        collection(
            place("node/71", "HOSPITAL", TRF_LON + 0.0003, TRF_LAT + 0.0005),  # ~65 m
            place("node/72", "HOTEL", TRF_LON, TRF_LAT + 0.0004),  # not "important"
            place("node/73", "SCHOOL", TRF_LON, TRF_LAT + 0.02),  # ~2.2 km
        ),
    )

    water, power = department_id(session, "WATER"), department_id(session, "ELECTRICITY")

    def incident(title: str, dept: Any, reporter: User, lon: float, lat: float, **kw: Any):
        row = Incident(
            title=title,
            description="d",
            incident_type="WATER_PIPELINE_LEAKAGE",
            department_id=dept,
            reported_by=reporter.id,
            severity="HIGH",
            location=f"SRID=4326;POINT({lon} {lat})",
            **kw,
        )
        session.add(row)
        return row

    leak = incident("Leak by transformer", water, people["worker"], TRF_LON + 0.00005, TRF_LAT)
    verified_leak = incident(
        "Verified leak", water, people["other_worker"], 80.2301, 13.0401, status="VERIFIED"
    )
    stale = incident(
        "Old report",
        water,
        people["other_worker"],
        80.25,
        13.06,
        reported_at=NOW - timedelta(days=30),
        updated_at=NOW - timedelta(days=30),
    )
    outage = incident("Feeder trip", power, people["power_admin"], 80.26, 13.07)
    area = incident(
        "Flooded block",
        water,
        people["worker"],
        80.2401,
        13.0401,
        geometry="SRID=4326;POLYGON((80.2395 13.0395, 80.2405 13.0395, 80.2405 13.0405, "
        "80.2395 13.0405, 80.2395 13.0395))",
    )
    session.flush()
    session.add(
        AuditLog(
            actor_id=people["water_admin"].id,
            action="INCIDENT_STATUS_CHANGED",
            entity_type=EntityType.INCIDENT,
            entity_id=verified_leak.id,
            old_values={"status": "REPORTED"},
            new_values={"status": "VERIFIED"},
        )
    )
    no_gps_work = PlannedWork(
        title="Valve survey",
        description="d",
        department_id=water,
        submitted_by=people["worker"].id,
        work_type="VALVE_SURVEY",
        location_description="Somewhere on Anna Salai",
        planned_start=NOW + timedelta(days=2),
        planned_end=NOW + timedelta(days=3),
    )
    session.add(no_gps_work)
    session.flush()
    return {
        "leak": leak,
        "verified_leak": verified_leak,
        "stale": stale,
        "outage": outage,
        "area": area,
        "no_gps_work": no_gps_work,
    }


def asset_id(session: Session, code: str) -> str:
    return str(
        session.scalars(
            select(InfrastructureAsset.id).where(InfrastructureAsset.asset_code == code)
        ).one()
    )


# ------------------------------------------------------------------------- shared state


def test_overview_and_department_summaries(api: TestClient, city: dict[str, Any]) -> None:
    response = get(api, "central", "/urban-state/overview")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["scope"] == "CITY"
    assert body["incidents"]["total"] == 5
    assert body["incidents"]["active"] == 5
    assert body["incidents"]["by_status"] == {"REPORTED": 4, "VERIFIED": 1}
    assert body["planned_work"]["total"] == 1
    assert body["infrastructure"]["total"] == 38 + 1 + 3
    assert body["infrastructure"]["simulated"] == 38
    assert body["infrastructure"]["by_data_source"] == {
        "OFFICIAL:TEST": 3,
        "OPENSTREETMAP": 1,
        "SIMULATED": 38,
    }
    summaries = {s["department"]["code"]: s for s in body["departments"]}
    assert set(summaries) == {"WATER", "ROADS_TRAFFIC", "ELECTRICITY", "WASTE_MANAGEMENT"}
    assert summaries["WATER"]["incidents"] == {"total": 4, "active": 4}
    assert summaries["WATER"]["planned_work"] == {"total": 1, "active": 1}
    assert summaries["ELECTRICITY"]["incidents"] == {"total": 1, "active": 1}
    assert summaries["ROADS_TRAFFIC"]["infrastructure_assets"] == 1 + 2  # OSM + 2 sample
    reliability = body["reliability"]["overall"]
    assert reliability["SIMULATED"] == 38
    assert reliability["VERIFIED"] == 2  # OFF-TRF-1 and the audited incident
    assert reliability["OUTDATED"] == 1  # the 30-day-old open report
    assert reliability["UNKNOWN"] == 1  # planned work without GPS
    assert sum(reliability.values()) == 38 + 4 + 5 + 1


def test_entities_reliability_and_sources(api: TestClient, city: dict[str, Any]) -> None:
    body = get(api, "central", "/urban-state/entities", limit=500).json()
    assert body["total"] == 42 + 5 + 1
    by_ref = {item["reference"]: item for item in body["items"]}

    leak = by_ref[city["leak"].incident_number]
    assert leak["entity_type"] == "INCIDENT"
    assert leak["data_source"] == "FIELD_REPORT"
    assert leak["verification_status"] == "UNVERIFIED"
    assert leak["reliability"]["status"] == "UNVERIFIED"  # a field report alone
    assert leak["location"]["latitude"] == pytest.approx(TRF_LAT)
    assert leak["department"]["code"] == "WATER"

    verified = by_ref[city["verified_leak"].incident_number]
    assert verified["reliability"]["status"] == "VERIFIED"
    assert verified["reliability"]["verified_at"] is not None

    assert by_ref[city["stale"].incident_number]["reliability"]["status"] == "OUTDATED"

    work = by_ref[city["no_gps_work"].work_number]
    assert work["location"] is None
    assert work["reliability"]["status"] == "UNKNOWN"
    assert "GPS location" in work["reliability"]["reasons"][0]

    sample = by_ref["SIM-WTR-AST-005"]
    assert sample["reliability"]["status"] == "SIMULATED"
    assert sample["reliability"]["simulated"] is True
    assert sample["status"] is None
    assert by_ref["OFF-TRF-1"]["reliability"]["status"] == "VERIFIED"
    assert by_ref["OSM-RD-1"]["reliability"]["status"] == "UNVERIFIED"


def test_entities_pagination_and_filters(api: TestClient, city: dict[str, Any]) -> None:
    first = get(api, "central", "/urban-state/entities", limit=10, offset=0).json()
    second = get(api, "central", "/urban-state/entities", limit=10, offset=10).json()
    assert len(first["items"]) == 10
    assert first["total"] == second["total"] == 48
    assert not {i["entity_id"] for i in first["items"]} & {i["entity_id"] for i in second["items"]}

    incidents = get(api, "central", "/urban-state/entities", entity_type="INCIDENT").json()
    assert incidents["total"] == 5
    water = get(
        api, "central", "/urban-state/entities", entity_type="INCIDENT", department="WATER"
    ).json()
    assert water["total"] == 4
    verified = get(api, "central", "/urban-state/entities", reliability="VERIFIED").json()
    assert {i["reference"] for i in verified["items"]} == {
        "OFF-TRF-1",
        city["verified_leak"].incident_number,
    }


def test_verified_and_simulated_are_kept_apart(api: TestClient, city: dict[str, Any]) -> None:
    real = get(
        api,
        "central",
        "/urban-state/entities",
        entity_type="INFRASTRUCTURE_ASSET",
        include_simulated="false",
        limit=500,
    ).json()
    assert real["total"] == 4
    assert all(not i["reliability"]["simulated"] for i in real["items"])
    simulated = get(api, "central", "/urban-state/entities", reliability="SIMULATED", limit=500)
    items = simulated.json()["items"]
    assert len(items) == 38
    assert all(i["data_source"] == "SIMULATED" for i in items)
    assert all(i["reliability"]["status"] != "VERIFIED" for i in items)


def test_department_access_restrictions(api: TestClient, city: dict[str, Any]) -> None:
    def refs(who: str) -> set[str]:
        response = get(api, who, "/urban-state/entities", limit=500)
        assert response.status_code == 200
        return {i["reference"] for i in response.json()["items"]}

    water_admin = refs("water_admin")
    assert "SIM-WTR-AST-005" in water_admin
    assert "SIM-ELE-TRF-002" not in water_admin  # another department's register
    assert "OFF-TRF-1" not in water_admin
    assert "OSM-RD-1" in water_admin  # public map data
    assert city["outage"].incident_number not in water_admin
    assert city["leak"].incident_number in water_admin

    worker = refs("worker")  # field worker: own submissions only
    assert city["leak"].incident_number in worker
    assert city["no_gps_work"].work_number in worker
    assert city["verified_leak"].incident_number not in worker

    overview = get(api, "power_admin", "/urban-state/overview").json()
    assert overview["scope"] == "DEPARTMENT"
    assert overview["incidents"]["total"] == 1


# ----------------------------------------------------------------------- dependency graph


def test_graph_of_asset_with_explicit_and_spatial_relationships(
    api: TestClient, session: Session, city: dict[str, Any]
) -> None:
    transformer = asset_id(session, "SIM-ELE-TRF-002")
    response = get(api, "central", f"/dependency-graph/{transformer}", radius_m=50)
    assert response.status_code == 200, response.text
    body = response.json()
    refs = {n["entity_id"]: n["reference"] for n in body["nodes"]}
    assert body["nodes"][0]["is_center"] and body["nodes"][0]["reference"] == "SIM-ELE-TRF-002"
    edges = {
        (refs[e["source"]], refs[e["target"]], e["relationship_type"], e["basis"])
        for e in body["edges"]
    }  # noqa: E501
    assert ("SIM-ELE-TRF-002", "OSM-RD-1", "SPATIAL_PROXIMITY", "SPATIAL") in edges
    assert ("SIM-WTR-AST-005", "SIM-ELE-TRF-002", "DEPENDS_ON", "SIMULATED") in edges
    road = next(e for e in body["edges"] if refs[e["target"]] == "OSM-RD-1")
    assert 20 < road["distance_m"] < 35
    assert "not evidence of a physical connection" in road["explanation"]
    # The pumping station is about 200 m away: present through its dependency, not proximity.
    assert not any(
        e["relationship_type"] == "SPATIAL_PROXIMITY" and refs[e["target"]] == "SIM-WTR-AST-005"
        for e in body["edges"]
    )


def test_graph_confirmed_and_downgraded_dependencies(
    api: TestClient, session: Session, city: dict[str, Any]
) -> None:
    pump = asset_id(session, "OFF-PS-1")
    body = get(api, "central", f"/dependency-graph/{pump}", radius_m=10).json()
    refs = {n["entity_id"]: n["reference"] for n in body["nodes"]}
    deps = {
        (refs[e["source"]], refs[e["target"]]): e
        for e in body["edges"]
        if e["relationship_type"] == "DEPENDS_ON"
    }
    assert deps[("OFF-PS-1", "OFF-TRF-1")]["basis"] == "CONFIRMED"
    assert deps[("OFF-PS-1", "OFF-TRF-1")]["evidence"] == "Feeder map 7"
    # Declared CONFIRMED without evidence: reported as ASSUMED.
    assert deps[("OFF-TANK-1", "OFF-PS-1")]["basis"] == "ASSUMED"
    trf = next(n for n in body["nodes"] if n["reference"] == "OFF-TRF-1")
    assert trf["reliability"]["status"] == "VERIFIED"


def test_graph_hides_other_departments_assets(
    api: TestClient, session: Session, city: dict[str, Any]
) -> None:
    pump = asset_id(session, "SIM-WTR-AST-005")
    body = get(api, "water_admin", f"/dependency-graph/{pump}", radius_m=50).json()
    # The tank (water, visible) declares a dependency on the pump; the pump's own supplier
    # (an electricity sample asset) is outside the caller's access and left out.
    assert {n["reference"] for n in body["nodes"]} == {"SIM-WTR-AST-005", "SIM-WTR-AST-006"}
    assert body["omitted_relationships"] == 1
    transformer = asset_id(session, "SIM-ELE-TRF-002")
    assert get(api, "water_admin", f"/dependency-graph/{transformer}").status_code == 404


def test_graph_of_record_without_location(api: TestClient, city: dict[str, Any]) -> None:
    work = city["no_gps_work"]
    response = get(api, "water_admin", f"/dependency-graph/{work.id}")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["location_available"] is False
    assert body["entity_type"] == "PLANNED_WORK"
    assert body["edges"] == []
    assert any("no GPS location" in note for note in body["notes"])


# ---------------------------------------------------------------------- potential impacts


def test_incident_potential_impacts(api: TestClient, city: dict[str, Any]) -> None:
    leak = city["leak"]
    response = get(
        api, "central", f"/incidents/{leak.id}/potential-impacts", radius_m=100, place_radius_m=500
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["incident_id"] == str(leak.id)
    assert body["location_available"] is True

    nearby = {i["reference"]: i for i in body["nearby_infrastructure"]}
    assert set(nearby) == {"SIM-ELE-TRF-002", "OSM-RD-1"}
    assert nearby["SIM-ELE-TRF-002"]["distance_meters"] < 10
    assert nearby["SIM-ELE-TRF-002"]["relationship_type"] == "SPATIAL_PROXIMITY"
    assert nearby["SIM-ELE-TRF-002"]["reliability"]["status"] == "SIMULATED"
    assert nearby["OSM-RD-1"]["department"]["code"] == "ROADS_TRAFFIC"

    assert [p["name"] for p in body["nearby_important_places"]] == ["Hospital node/71"]
    hospital = body["nearby_important_places"][0]
    assert hospital["entity_type"] == "PLACE"
    assert hospital["department"] is None
    assert hospital["data_source"] == "OPENSTREETMAP"

    assert body["confirmed_dependencies"] == []
    [link] = body["unconfirmed_dependencies"]
    assert (link["dependent_reference"], link["depends_on_reference"]) == (
        "SIM-WTR-AST-005",
        "SIM-ELE-TRF-002",
    )
    assert link["basis"] == "SIMULATED"

    affected = body["potentially_affected"]
    required = {
        "incident_id",
        "entity_id",
        "entity_type",
        "department",
        "relationship_type",
        "distance_meters",
        "verification_status",
        "data_source",
        "explanation",
    }
    assert all(required <= set(item) for item in affected)
    dependent = next(i for i in affected if i["relationship_type"] == "DEPENDS_ON_NEARBY_ASSET")
    assert dependent["reference"] == "SIM-WTR-AST-005"
    assert dependent["distance_meters"] is None
    assert body["summary"]["potentially_affected"] == len(affected) == 4
    assert any("Potential impacts only" in note for note in body["notes"])
    assert any("SIMULATED" in note for note in body["notes"])
    assert body["attribution"] is not None


def test_incident_affected_area_and_confirmed_dependency(
    api: TestClient, city: dict[str, Any]
) -> None:
    area = city["area"]
    body = get(api, "central", f"/incidents/{area.id}/potential-impacts", radius_m=20).json()
    within = [
        i for i in body["nearby_infrastructure"] if i["relationship_type"] == "WITHIN_AFFECTED_AREA"
    ]
    assert [i["reference"] for i in within] == ["OFF-TANK-1"]
    assert within[0]["distance_meters"] == 0

    verified_leak = city["verified_leak"]
    body = get(api, "central", f"/incidents/{verified_leak.id}/potential-impacts", radius_m=50)
    body = body.json()
    assert {i["reference"] for i in body["nearby_infrastructure"]} == {"OFF-PS-1", "OFF-TRF-1"}
    [confirmed] = body["confirmed_dependencies"]
    assert (confirmed["dependent_reference"], confirmed["depends_on_reference"]) == (
        "OFF-PS-1",
        "OFF-TRF-1",
    )
    assert confirmed["evidence"] == "Feeder map 7"
    # OFF-TANK-1 depends (ASSUMED) on OFF-PS-1, which is near the incident.
    assert any(
        i["reference"] == "OFF-TANK-1" and i["relationship_type"] == "DEPENDS_ON_NEARBY_ASSET"
        for i in body["potentially_affected"]
    )


def test_potential_impacts_respect_access(api: TestClient, city: dict[str, Any]) -> None:
    leak, outage = city["leak"], city["outage"]
    body = get(api, "water_admin", f"/incidents/{leak.id}/potential-impacts", radius_m=100).json()
    refs = {i["reference"] for i in body["potentially_affected"]}
    assert "SIM-ELE-TRF-002" not in refs  # electricity's sample register
    assert "OSM-RD-1" in refs

    assert get(api, "water_admin", f"/incidents/{outage.id}/potential-impacts").status_code == 403
    assert get(api, "other_worker", f"/incidents/{leak.id}/potential-impacts").status_code == 403
    assert get(api, "worker", f"/incidents/{leak.id}/potential-impacts").status_code == 200
    missing = "00000000-0000-4000-8000-00000000abcd"
    assert get(api, "central", f"/incidents/{missing}/potential-impacts").status_code == 404
