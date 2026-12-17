"""Cross-department impact coordination against real PostgreSQL + PostGIS (Firebase mocked; no
AI is involved). PostGIS measures every distance here.

Data, labelled with a marker on each test:

* real_data       real OpenStreetMap features imported from data/osm (a transformer, two roads
                  and a hospital in Chennai).
* simulated_data  the SIMULATED sample assets and dependency configuration shipped in data/.
* fixture_data    the hand-written official register entries and declared dependencies of the
                  `city` and `configured` fixtures (tests/integration/test_urban_state.py).
"""

import json
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.endpoints.intelligence import get_interpreter
from app.api.v1.endpoints.urban_state import get_dependencies
from app.auth.firebase import VerifiedToken
from app.core.config import Settings
from app.db.session import get_db
from app.gis import importer
from app.gis.dependencies import Dependency
from app.main import create_app
from app.models import AuditLog, ImpactCoordination, ImpactFinding, Incident, User
from tests.auth_helpers import FakeTokenVerifier
from tests.integration.test_urban_state import (  # noqa: F401
    city,
    collection,
    configured,
    department_id,
    people,
)

pytestmark = pytest.mark.integration
DATA_DIR = Path(__file__).resolve().parents[2] / "data"
OSM_DIR = DATA_DIR / "osm" / "chennai-central"
OSM_TRANSFORMER = "OSM-N12309432906"
OSM_ROADS = ("OSM-W157911936", "OSM-W157915162")
OSM_HOSPITAL = "Laser and Laparascopic Hospital"


@pytest.fixture
def api(
    session: Session,
    db_settings: Settings,
    people: dict[str, User],  # noqa: F811
    configured: list[Dependency],  # noqa: F811
) -> Iterator[TestClient]:
    app = create_app(db_settings)
    app.state.token_verifier = FakeTokenVerifier(
        {k: VerifiedToken(uid=f"uid-p7-{k}", email=None, email_verified=False) for k in people}
    )
    app.state.decision_agent.explainer = None  # no Gemini call
    app.state.decision_agent.interpreter = None
    app.dependency_overrides[get_db] = lambda: session
    app.dependency_overrides[get_dependencies] = lambda: configured
    app.dependency_overrides[get_interpreter] = lambda: None
    with TestClient(app) as client:
        yield client


def call(api: TestClient, who: str, method: str, path: str, **kw: Any) -> Any:
    return api.request(
        method, f"/api/v1/decision-agent{path}", headers={"Authorization": f"Bearer {who}"}, **kw
    )


def run(api: TestClient, who: str, incident_id: Any) -> dict[str, Any]:
    response = call(api, who, "POST", f"/incidents/{incident_id}/cross-department-impacts")
    assert response.status_code == 201, response.text
    return response.json()


def of(body: dict[str, Any], cls: str, ref: str | None = None) -> list[dict[str, Any]]:
    return [
        f
        for f in body["findings"]
        if f["finding_class"] == cls
        and (ref is None or (f["subject"] and f["subject"]["reference"] == ref))
    ]


@pytest.fixture
def osm_leak(session: Session, people: dict[str, User]) -> Incident:  # noqa: F811
    """Real OpenStreetMap features around a real transformer, and a leak 10 m east of it."""
    utilities = json.loads((OSM_DIR / "utilities.geojson").read_text("utf-8"))["features"]
    roads = json.loads((OSM_DIR / "roads.geojson").read_text("utf-8"))["features"]
    places = json.loads((OSM_DIR / "places.geojson").read_text("utf-8"))["features"]
    wanted = {OSM_TRANSFORMER, *OSM_ROADS}
    features = [f for f in [*utilities, *roads] if f["properties"]["asset_code"] in wanted]
    assert len(features) == 3
    importer.import_assets(session, collection(*features), data_source="OPENSTREETMAP")
    hospital = [f for f in places if f["properties"]["name"] == OSM_HOSPITAL]
    importer.import_places(session, collection(*hospital))
    lon, lat = next(
        f["geometry"]["coordinates"]
        for f in features
        if f["properties"]["asset_code"] == OSM_TRANSFORMER
    )
    incident = Incident(
        title="Burst pipe by the transformer",
        description="Burst pipe flooding the road; water is reaching the transformer.",
        incident_type="WATER_PIPELINE_LEAKAGE",
        department_id=department_id(session, "WATER"),
        reported_by=people["worker"].id,
        severity="HIGH",
        location=f"SRID=4326;POINT({lon + 0.00009} {lat})",
    )
    session.add(incident)
    session.flush()
    return incident


@pytest.mark.real_data
def test_real_osm_cluster_is_measured_and_never_connected(
    api: TestClient, session: Session, osm_leak: Incident
) -> None:
    body = run(api, "central", osm_leak.id)
    transformer = of(body, "SPATIAL_PROXIMITY", OSM_TRANSFORMER)[0]
    assert 5 < transformer["relationship"]["distance_meters"] < 15
    assert transformer["data_basis"] == "REAL"
    assert transformer["subject"]["data_source"] == "OPENSTREETMAP"
    roads = {f["subject"]["reference"] for f in of(body, "SPATIAL_PROXIMITY")} & set(OSM_ROADS)
    assert roads == set(OSM_ROADS)
    assert not [f for f in body["findings"] if f["connection_established"]]
    assert not of(body, "VERIFIED_DEPENDENCY")
    exposure = [f for f in of(body, "POSSIBLE_IMPACT") if f["department"] == "ELECTRICITY"]
    assert exposure and exposure[0]["support_level"] == "SUPPORTED"
    hospital = [c for c in body["critical_facilities"] if c["name"] == OSM_HOSPITAL]
    assert hospital and hospital[0]["critical"] is True
    assert 40 < hospital[0]["distance_meters"] < 100
    assert body["attribution"] is not None

    row = session.get(ImpactCoordination, body["coordination_id"])
    assert row is not None and row.visibility == "CITY"
    stored = session.scalars(
        select(ImpactFinding).where(ImpactFinding.coordination_id == row.id)
    ).all()
    assert len(stored) == len(body["findings"])
    assert session.scalars(
        select(AuditLog).where(AuditLog.action == "CROSS_DEPARTMENT_IMPACTS_ANALYSED")
    ).all()


@pytest.mark.fixture_data
def test_register_dependency_is_verified_and_the_assumed_link_unknown(
    api: TestClient,
    city: dict[str, Any],  # noqa: F811
) -> None:
    """OFF-PS-1 POWER_SUPPLY depends on OFF-TRF-1 (CONFIRMED, "Feeder map 7"), both next to the
    verified leak; OFF-TANK-1 depends on OFF-PS-1, declared CONFIRMED without evidence."""
    body = run(api, "central", city["verified_leak"].id)
    [verified] = of(body, "VERIFIED_DEPENDENCY")
    assert (verified["subject"]["reference"], verified["related"]["reference"]) == (
        "OFF-PS-1",
        "OFF-TRF-1",
    )
    assert verified["connection_established"] is True
    assert {f["subject"]["reference"] for f in of(body, "SPATIAL_PROXIMITY")} >= {
        "OFF-PS-1",
        "OFF-TRF-1",
    }
    assumed = [f for f in of(body, "UNKNOWN") if f["unknown_reason"] == "DEPENDENCY_NOT_VERIFIED"]
    assert [f["subject"]["reference"] for f in assumed] == ["OFF-TANK-1"]
    [tank] = of(body, "POSSIBLE_IMPACT", "OFF-TANK-1")
    assert tank["support_level"] == "UNVERIFIED"
    electricity = next(d for d in body["departments"] if d["department"] == "ELECTRICITY")
    assert electricity["counts"]["VERIFIED_DEPENDENCY"] == 1


@pytest.mark.simulated_data
def test_simulated_sample_is_labelled_and_never_verified(
    api: TestClient,
    session: Session,
    city: dict[str, Any],  # noqa: F811
) -> None:
    body = run(api, "central", city["leak"].id)
    sample = of(body, "SPATIAL_PROXIMITY", "SIM-ELE-TRF-002")
    assert sample and sample[0]["data_basis"] == "SIMULATED"
    assert sample[0]["subject"]["simulated"] is True
    links = [f for f in of(body, "UNKNOWN") if f["unknown_reason"] == "SIMULATED_DEPENDENCY"]
    assert any(f["related"]["reference"] == "SIM-ELE-TRF-002" for f in links)
    assert not of(body, "VERIFIED_DEPENDENCY")
    for finding in of(body, "POSSIBLE_IMPACT"):
        if finding["data_basis"] != "REAL":
            assert finding["support_level"] == "UNVERIFIED"
    row = session.get(ImpactCoordination, body["coordination_id"])
    assert row is not None and row.uses_simulated_data is True
    assert body["data_basis"]["simulated_records"] >= 1


@pytest.mark.fixture_data
def test_department_visibility_and_hidden_relationships(
    api: TestClient,
    city: dict[str, Any],  # noqa: F811
) -> None:
    verified_leak = city["verified_leak"]
    # The water admin cannot see Electricity's register: the dependency is not followed.
    own = run(api, "water_admin", verified_leak.id)
    assert not of(own, "VERIFIED_DEPENDENCY")
    hidden = [f for f in of(own, "UNKNOWN") if f["unknown_reason"] == "RELATIONSHIP_NOT_VISIBLE"]
    assert hidden
    central = run(api, "central", verified_leak.id)

    own_path = f"/cross-department-impacts/{own['coordination_id']}"
    assert call(api, "water_admin", "GET", own_path).status_code == 200
    path = f"/cross-department-impacts/{central['coordination_id']}"
    assert call(api, "water_admin", "GET", path).status_code == 404  # built from city data
    assert call(api, "central", "GET", path).status_code == 200
    latest = call(
        api, "water_admin", "GET", f"/incidents/{verified_leak.id}/cross-department-impacts"
    ).json()
    assert latest["coordination_id"] == own["coordination_id"]
    power = call(
        api, "power_admin", "GET", f"/incidents/{verified_leak.id}/cross-department-impacts"
    )
    assert power.status_code == 403  # another department's incident
    worker = call(api, "worker", "POST", f"/incidents/{verified_leak.id}/cross-department-impacts")
    assert worker.status_code == 403


@pytest.mark.fixture_data
def test_history_and_department_listing(
    api: TestClient,
    city: dict[str, Any],  # noqa: F811
) -> None:
    leak = city["verified_leak"]
    first, second = run(api, "central", leak.id), run(api, "central", leak.id)
    history = call(api, "central", "GET", f"/incidents/{leak.id}/cross-department-impacts/history")
    assert [i["coordination_id"] for i in history.json()["items"]] == [
        second["coordination_id"],
        first["coordination_id"],
    ]
    latest = call(api, "central", "GET", "/cross-department-impacts").json()
    ids = [i["coordination_id"] for i in latest["items"]]
    assert second["coordination_id"] in ids and first["coordination_id"] not in ids
    everything = call(api, "central", "GET", "/cross-department-impacts", params={
        "latest_only": False})  # fmt: skip
    assert everything.json()["total"] >= 2
    power = call(
        api, "central", "GET", "/cross-department-impacts", params={"department": "ELECTRICITY"}
    ).json()
    assert second["coordination_id"] in [i["coordination_id"] for i in power["items"]]
    waste = call(
        api,
        "central",
        "GET",
        "/cross-department-impacts",
        params={"department": "WASTE_MANAGEMENT"},
    ).json()
    assert second["coordination_id"] not in [i["coordination_id"] for i in waste["items"]]


@pytest.mark.fixture_data
def test_incident_decision_carries_the_coordination(
    api: TestClient,
    session: Session,
    city: dict[str, Any],  # noqa: F811
) -> None:
    response = call(api, "central", "POST", f"/incidents/{city['verified_leak'].id}/decide")
    assert response.status_code == 201, response.text
    block = response.json()["cross_department"]
    assert block is not None and block["counts"]["VERIFIED_DEPENDENCY"] == 1
    assert session.get(ImpactCoordination, block["coordination_id"]) is not None
    assert response.json()["sources_used"]["impact_coordination_id"] == block["coordination_id"]


def test_database_refuses_false_connections(
    session: Session,
    city: dict[str, Any],  # noqa: F811
) -> None:
    coordination = ImpactCoordination(
        incident_id=city["leak"].id,
        primary_department="WATER",
        relevant_departments=[],
        verified_dependencies=0,
        spatial_proximities=0,
        possible_impacts=0,
        unknowns=0,
        location_available=True,
        uses_simulated_data=True,
        result={},
        rules_version="1.0",
        visibility="CITY",
    )
    session.add(coordination)
    session.flush()

    def finding(**kw: Any) -> ImpactFinding:
        values: dict[str, Any] = {
            "coordination_id": coordination.id,
            "finding_code": f"F{uuid.uuid4().hex[:3]}",
            "finding_class": "SPATIAL_PROXIMITY",
            "departments": [],
            "relationship_basis": "SPATIAL",
            "distance_m": 10.0,
            "connection_established": False,
            "data_basis": "REAL",
            "critical_facility": False,
            "statement": "s",
            "evidence": [],
            "detail": {},
        }
        return ImpactFinding(**{**values, **kw})

    cases = {
        "verified_dependency_is_real": finding(
            finding_class="VERIFIED_DEPENDENCY",
            relationship_basis="CONFIRMED",
            distance_m=None,
            connection_established=True,
            data_basis="SIMULATED",
        ),
        "only_verified_is_connected": finding(connection_established=True),
        "proximity_is_measured": finding(distance_m=None),
        "unknown_has_reason": finding(finding_class="UNKNOWN", relationship_basis=None),
        "support_level_for_possible_impact": finding(finding_class="POSSIBLE_IMPACT"),
        "simulated_not_supported": finding(
            finding_class="POSSIBLE_IMPACT", support_level="SUPPORTED", data_basis="SIMULATED"
        ),
    }
    for name, row in cases.items():
        with pytest.raises(IntegrityError, match=name), session.begin_nested():
            session.add(row)
            session.flush()
    session.add(finding())  # a valid proximity finding is accepted
    session.flush()
