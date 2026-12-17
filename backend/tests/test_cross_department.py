"""Cross-department impact coordination (deterministic, no database, no AI).

The real cascade, classification, cross-department classification, Pydantic validation and the
central agent run; PostGIS queries are replaced by fixed nearby lists (distances computed here
from the shipped coordinates). Real PostGIS runs are in tests/integration/test_cross_department.py.

Data used, labelled with a marker on each test:

* real_data       real OpenStreetMap records shipped in data/osm (Chennai): public map data,
                  real places and assets, not verified by any department.
* simulated_data  the SIMULATED sample assets and dependency configuration shipped in
                  data/simulated and data/dependencies: synthetic, not real infrastructure.
* fixture_data    hand-written records that exist only in the test (an official register entry,
                  a CONFIRMED dependency with an evidence reference): no such real record is
                  shipped, so a verified dependency can only be shown with one.
"""

import json
import math
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.endpoints.urban_state import get_dependencies
from app.auth.dependencies import get_current_user
from app.core.exceptions import PermissionDeniedError
from app.db.session import get_db
from app.gis import dependencies as dependency_config
from app.gis import sources
from app.gis.dependencies import Dependency
from app.intelligence import cascade, cross_department, decision_agent, impact_coordination
from app.intelligence.classification import classify
from app.intelligence.decision_agent import UrbanATCDecisionAgent
from app.intelligence.decision_rules import DEPARTMENT_NAMES
from app.models import AuditLog, ImpactCoordination
from app.models.enums import (
    AssetCategory,
    DepartmentCode,
    ImpactFindingClass,
    ImpactUnknownReason,
    RelationshipBasis,
    RoleCode,
)
from app.models.impact_coordination import DATA_BASES, SUPPORT_LEVELS
from app.schemas.decision_agent import DecisionResult
from app.schemas.impact_coordination import CoordinationResult
from app.services import (
    dependency_graph,
    impact_service,
    incident_service,
    reliability,
    urban_state,
)
from tests.auth_helpers import ELECTRICITY_ID, WATER_ID, make_user
from tests.test_decision_agent import (
    INCIDENT_ID as DECISION_INCIDENT_ID,
)
from tests.test_decision_agent import (
    FakeExplainer,
    FakeSession,
    World,
    decide,
    world,  # noqa: F401 (a fixture)
)
from tests.test_decision_agent import asset as world_asset

F, U, B = ImpactFindingClass, ImpactUnknownReason, RelationshipBasis
DATA_DIR = Path(__file__).resolve().parents[1] / "data"
NOW = datetime.now(UTC)
INCIDENT_ID = uuid.uuid4()
DEPT_IDS = {
    "WATER": WATER_ID,
    "ROADS_TRAFFIC": uuid.UUID(int=3),
    "ELECTRICITY": ELECTRICITY_ID,
    "WASTE_MANAGEMENT": uuid.UUID(int=4),
}
FULL_COVERAGE = {d.value: {"OPENSTREETMAP": 10, "OFFICIAL:CITY": 5} for d in DepartmentCode}


# ------------------------------------------------------------------------- shipped data


def _features(*parts: str) -> dict[str, dict[str, Any]]:
    data = json.loads(DATA_DIR.joinpath(*parts).read_text("utf-8"))
    return {
        f["properties"].get("asset_code") or f["properties"]["source_ref"]: f
        for f in data["features"]
    }


OSM = {
    **_features("osm", "chennai-central", "utilities.geojson"),
    **_features("osm", "chennai-central", "roads.geojson"),
}
OSM_PLACES = _features("osm", "chennai-central", "places.geojson")
SIM = _features("simulated", "chennai_simulated_assets.geojson")

# A real OpenStreetMap cluster in Chennai: a transformer, two roads about 27 m and 39 m from it
# and a hospital about 65 m away. No dependency is declared for any of them.
OSM_TRANSFORMER = "OSM-N12309432906"
OSM_ROADS = ("OSM-W157911936", "OSM-W157915162")
OSM_HOSPITAL = next(
    ref
    for ref, f in OSM_PLACES.items()
    if f["properties"]["name"] == "Laser and Laparascopic Hospital"
)


def _vertices(feature: dict[str, Any]) -> list[list[float]]:
    geometry = feature["geometry"]
    coords = geometry["coordinates"]
    return {
        "Point": lambda: [coords],
        "LineString": lambda: coords,
        "Polygon": lambda: coords[0],
        "MultiLineString": lambda: [p for line in coords for p in line],
    }[geometry["type"]]()


def distance_m(feature: dict[str, Any], lon: float, lat: float) -> float:
    """Haversine distance to the nearest vertex (PostGIS measures exactly in integration)."""

    def hav(a: list[float]) -> float:
        p1, p2 = math.radians(lat), math.radians(a[1])
        dp, dl = p2 - p1, math.radians(a[0] - lon)
        h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
        return 2 * 6_371_000 * math.asin(math.sqrt(h))

    return round(min(hav(v) for v in _vertices(feature)), 1)


TRF_LON, TRF_LAT = OSM[OSM_TRANSFORMER]["geometry"]["coordinates"]
# The incident is reported about 10 m east of the real transformer.
INCIDENT_LON, INCIDENT_LAT = TRF_LON + 0.00009, TRF_LAT


def dept(code: str) -> dict[str, Any]:
    return {"id": DEPT_IDS[code], "code": code, "name": DEPARTMENT_NAMES[DepartmentCode(code)]}


def asset(
    feature: dict[str, Any],
    data_source: str,
    *,
    verification: str = "UNVERIFIED",
    verified_at: datetime | None = None,
) -> dict[str, Any]:
    """A shared-state asset record as urban_state.asset_records builds it."""
    props = feature["properties"]
    category = AssetCategory(props["category"])
    department = sources.CATEGORY_DEPARTMENT[category].value
    lon, lat = _vertices(feature)[0]
    rel = reliability.classify(
        data_source=data_source,
        updated_at=NOW - timedelta(days=30),
        has_location=True,
        verified_at=verified_at,
        asset_verification=verification,
        max_age=reliability.ASSET_MAX_AGE,
        now=NOW,
    )
    return {
        "entity_id": uuid.uuid5(uuid.NAMESPACE_URL, props["asset_code"]),
        "entity_type": "INFRASTRUCTURE_ASSET",
        "reference": props["asset_code"],
        "name": props.get("name") or props["asset_code"],
        "category": category,
        "department": dept(department),
        "data_source": data_source,
        "verification_status": verification,
        "location": {"latitude": lat, "longitude": lon},
        "reliability": rel.as_dict(),
    }


def register(code: str, category: str, **kw: Any) -> dict[str, Any]:
    """A hand-written official register record (fixture_data)."""
    feature = {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [80.23, 13.04]},
        "properties": {"asset_code": code, "name": code, "category": category},
    }
    return asset(feature, "OFFICIAL:TEST", **kw)


def near(record: dict[str, Any], distance: float, *, inside: bool = False) -> dict[str, Any]:
    """The record as impact_service lists it among nearby infrastructure."""
    explanation = (
        "Inside the affected area drawn on the incident (spatial overlap)."
        if inside
        else f"About {distance:.0f} m away (search radius 200 m). Spatial proximity only: not "
        "evidence of a physical connection or dependency."
    )
    return {
        **record,
        "relationship_type": "WITHIN_AFFECTED_AREA" if inside else "SPATIAL_PROXIMITY",
        "relationship_basis": B.SPATIAL,
        "distance_meters": 0.0 if inside else distance,
        "explanation": explanation,
    }


def osm_near(code: str) -> dict[str, Any]:
    feature = OSM[code]
    return near(
        asset(feature, sources.OPENSTREETMAP), distance_m(feature, INCIDENT_LON, INCIDENT_LAT)
    )


def sim_near(code: str, distance: float) -> dict[str, Any]:
    return near(asset(SIM[code], sources.SIMULATED), distance)


def osm_place(ref: str) -> dict[str, Any]:
    feature = OSM_PLACES[ref]
    record = impact_service.place_record(
        {
            "id": uuid.uuid5(uuid.NAMESPACE_URL, ref),
            "source_ref": ref,
            "name": feature["properties"]["name"],
            "category": feature["properties"]["category"],
            "data_source": sources.OPENSTREETMAP,
            "updated_at": NOW - timedelta(days=30),
        },
        NOW,
    )
    distance = distance_m(feature, INCIDENT_LON, INCIDENT_LAT)
    return {
        **record,
        "distance_meters": distance,
        "explanation": f"Hospital about {distance:.0f} m from the reported location. "
        "Proximity only.",
    }


def links(nearby: list[dict[str, Any]], others: list[dict[str, Any]], deps: list[Dependency]):
    """Declared one-hop dependents of nearby assets, built with the real dependency graph code
    (as impact_service.potential_impacts does)."""
    graph = dependency_graph.build_graph([*nearby, *others], dependencies=deps)
    confirmed, unconfirmed = [], []
    for item in nearby:
        for dependent_id, edge in dependency_graph.dependents_of(graph, item["entity_id"]):
            link = {
                "dependent_entity_id": dependent_id,
                "dependent_reference": graph.nodes[dependent_id]["reference"],
                "depends_on_entity_id": item["entity_id"],
                "depends_on_reference": item["reference"],
                "dependency_type": edge["dependency_type"],
                "basis": edge["basis"],
                "evidence": edge["evidence"],
                "explanation": edge["explanation"],
            }
            (confirmed if edge["basis"] is B.CONFIRMED else unconfirmed).append(link)
    return confirmed, unconfirmed


def incident_record(department: str = "WATER", *, location: bool = True) -> dict[str, Any]:
    return {
        "entity_id": INCIDENT_ID,
        "entity_type": "INCIDENT",
        "reference": "INC-000201",
        "name": "Burst water main",
        "category": "WATER_PIPELINE_LEAKAGE",
        "department": dept(department),
        "data_source": "FIELD_REPORT",
        "verification_status": "UNVERIFIED",
        "location": {"latitude": INCIDENT_LAT, "longitude": INCIDENT_LON} if location else None,
        "last_updated": NOW,
        "reliability": {"status": "UNVERIFIED", "simulated": False, "reasons": ["Field report"]},
    }


def first_order(
    nearby: list[dict[str, Any]],
    *,
    places: list[dict[str, Any]] = (),  # type: ignore[assignment]
    others: list[dict[str, Any]] = (),  # type: ignore[assignment]
    deps: list[Dependency] = (),  # type: ignore[assignment]
    omitted: int = 0,
    location: bool = True,
    department: str = "WATER",
) -> dict[str, Any]:
    confirmed, unconfirmed = links(nearby, list(others), list(deps))
    return {
        "incident": incident_record(department, location=location),
        "location_available": location,
        "search": {"asset_radius_m": 200, "place_radius_m": 500},
        "nearby_infrastructure": nearby,
        "nearby_important_places": list(places),
        "confirmed_dependencies": confirmed,
        "unconfirmed_dependencies": unconfirmed,
        "omitted_relationships": omitted,
    }


def coordinate(
    text: str,
    nearby: list[dict[str, Any]],
    *,
    places: list[dict[str, Any]] = (),  # type: ignore[assignment]
    others: list[dict[str, Any]] = (),  # type: ignore[assignment]
    deps: list[Dependency] = (),  # type: ignore[assignment]
    coverage: dict[str, dict[str, int]] = FULL_COVERAGE,
    omitted: int = 0,
    location: bool = True,
    incident_type: str = "WATER_PIPELINE_LEAKAGE",
    department: str = "WATER",
) -> dict[str, Any]:
    """Cascade + cross-department classification, validated and serialised as stored."""
    fo = first_order(
        nearby,
        places=places,
        others=others,
        deps=deps,
        omitted=omitted,
        location=location,
        department=department,
    )
    pool = {r["reference"]: r for r in [*nearby, *others]}
    result = cascade.analyse(
        cascade.CascadeInput(
            incident=fo["incident"],
            classification=classify(
                incident_type=incident_type,
                title="Report",
                description=text,
                reported_department=department,
            ),
            report_text=text,
            first_order=fo,
            dependencies=list(deps),
            lookup_assets=lambda codes: [pool[c] for c in codes if c in pool],
        )
    )
    built = cross_department.build(
        cross_department.CoordinationInput(
            incident=fo["incident"],
            first_order=fo,
            cascade=result,
            dependencies=list(deps),
            coverage=coverage,
        )
    )
    stored = CoordinationResult.model_validate(built).model_dump(mode="json")
    assert_storable(stored)
    return stored


def assert_storable(result: dict[str, Any]) -> None:
    """Every finding row satisfies the CHECK constraints of impact_findings (mirrored here; the
    database itself enforces them in the integration tests)."""
    ids = [f["finding_id"] for f in result["findings"]]
    assert len(ids) == len(set(ids))
    for item in result["findings"]:
        row = impact_coordination._finding_row(item, NOW)
        cls = row.finding_class
        if cls is F.VERIFIED_DEPENDENCY:
            assert row.relationship_basis is B.CONFIRMED and row.data_basis == "REAL"
        assert row.connection_established is (cls is F.VERIFIED_DEPENDENCY)
        if cls is F.SPATIAL_PROXIMITY:
            assert row.relationship_basis is B.SPATIAL and row.distance_m is not None
        assert (cls is F.UNKNOWN) is (row.unknown_reason is not None)
        assert (cls is F.POSSIBLE_IMPACT) is (row.support_level is not None)
        assert row.support_level in (None, *SUPPORT_LEVELS)
        assert row.support_level != "SUPPORTED" or row.data_basis == "REAL"
        assert row.data_basis in DATA_BASES
        assert row.distance_m is None or row.distance_m >= 0
        assert set(item["supporting_finding_ids"]) <= set(ids)
    counts = result["counts"]
    assert sum(counts.values()) == len(ids)
    assert [d["department"] for d in result["departments"]] == [d.value for d in DepartmentCode]


def of(result: dict[str, Any], cls: ImpactFindingClass, **match: Any) -> list[dict[str, Any]]:
    found = [f for f in result["findings"] if f["finding_class"] == cls]
    for key, value in match.items():
        if key == "ref":
            found = [f for f in found if f["subject"] and f["subject"]["reference"] == value]
        else:
            found = [f for f in found if f[key] == value]
    return found


def departments(result: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {d["department"]: d for d in result["departments"]}


# ------------------------------------------------------------------------ real OSM data


@pytest.mark.real_data
def test_real_osm_assets_near_each_other_are_never_connected() -> None:
    """[REAL: OpenStreetMap] A leak 10 m from a real transformer, next to two real roads."""
    nearby = [osm_near(OSM_TRANSFORMER), *(osm_near(code) for code in OSM_ROADS)]
    result = coordinate("Water main leak near the junction.", nearby)

    spatial = of(result, F.SPATIAL_PROXIMITY)
    assert {f["subject"]["reference"] for f in spatial} == {OSM_TRANSFORMER, *OSM_ROADS}
    for finding in spatial:
        assert finding["connection_established"] is False
        assert finding["data_basis"] == "REAL"
        assert finding["subject"]["data_source"] == "OPENSTREETMAP"
        assert "not known to be connected" in finding["statement"]
        assert finding["relationship"]["basis"] == "SPATIAL"
    transformer = of(result, F.SPATIAL_PROXIMITY, ref=OSM_TRANSFORMER)[0]
    assert transformer["relationship"]["distance_meters"] < 15
    # Nothing declared: no dependency, and that absence is reported as unknown.
    assert not of(result, F.VERIFIED_DEPENDENCY)
    assert not [f for f in result["findings"] if f["connection_established"]]
    [undeclared] = of(result, F.UNKNOWN, unknown_reason="NO_DEPENDENCY_DATA")
    assert "not treated as connected" in undeclared["statement"]
    assert set(undeclared["supporting_finding_ids"]) == {f["finding_id"] for f in spatial}
    # The report mentions no flooding or electrical contact: the rules stay unknown.
    unreported = of(result, F.UNKNOWN, unknown_reason="CONDITION_NOT_REPORTED")
    assert {f["relationship"]["rule_id"] for f in unreported} >= {
        "WATER_TO_ELECTRICAL_EXPOSURE",
        "WATER_TO_ROAD_SURFACE",
    }
    assert not of(result, F.POSSIBLE_IMPACT)
    by_dept = departments(result)
    assert by_dept["WATER"]["relevance"] == "PRIMARY"
    assert by_dept["ELECTRICITY"]["relevance"] == "NEARBY_ONLY"
    assert by_dept["ROADS_TRAFFIC"]["relevance"] == "NEARBY_ONLY"
    assert by_dept["WASTE_MANAGEMENT"]["relevance"] == "NOT_INDICATED"
    assert result["data_basis"]["simulated_records"] == 0
    assert result["attribution"] == sources.OSM_ATTRIBUTION


@pytest.mark.real_data
def test_reported_flooding_by_a_real_transformer_is_a_possible_impact_for_two_departments() -> None:
    """[REAL: OpenStreetMap] Same place; the report mentions flooding and the transformer."""
    nearby = [osm_near(OSM_TRANSFORMER), *(osm_near(code) for code in OSM_ROADS)]
    result = coordinate(
        "Burst pipe flooding the road; water is reaching the transformer.",
        nearby,
        places=[osm_place(OSM_HOSPITAL)],
    )
    possible = of(result, F.POSSIBLE_IMPACT)
    rules = {(f["relationship"]["rule_id"], f["department"]) for f in possible}
    assert ("WATER_TO_ELECTRICAL_EXPOSURE", "ELECTRICITY") in rules
    assert ("WATER_TO_ROAD_SURFACE", "ROADS_TRAFFIC") in rules
    for finding in possible:
        assert finding["support_level"] == "SUPPORTED"  # real data and a reported condition
        assert finding["connection_established"] is False
        assert "no physical connection is assumed" in finding["statement"]
        kinds = {e["kind"] for e in finding["evidence"]}
        assert {"RULE", "GIS_MEASUREMENT", "REPORT_TEXT"} <= kinds
        [support] = finding["supporting_finding_ids"]
        assert of(result, F.SPATIAL_PROXIMITY, finding_id=support)
    exposure = next(f for f in possible if f["department"] == "ELECTRICITY")
    assert exposure["subject"]["reference"] == OSM_TRANSFORMER
    assert exposure["cross_department"] is True

    [hospital] = result["critical_facilities"]
    assert hospital["name"] == "Laser and Laparascopic Hospital"
    assert hospital["critical"] is True and hospital["simulated"] is False
    assert 50 < hospital["distance_meters"] < 90

    relevant = [d["department"] for d in result["relevant_departments"]]
    assert set(relevant) == {"ELECTRICITY", "ROADS_TRAFFIC"}
    assert departments(result)["ELECTRICITY"]["relevance"] == "POTENTIALLY_AFFECTED"
    assert "possible impact" in departments(result)["ELECTRICITY"]["reason"]
    assert "WASTE_MANAGEMENT" not in relevant


# ---------------------------------------------------------------------- simulated data


@pytest.mark.simulated_data
def test_shipped_simulated_dependency_is_unknown_never_verified() -> None:
    """[SIMULATED] The shipped configuration: sample pumping station SIM-WTR-AST-005 is fed by
    sample transformer SIM-ELE-TRF-002."""
    shipped = dependency_config.load(DATA_DIR)
    pump = asset(SIM["SIM-WTR-AST-005"], sources.SIMULATED)
    result = coordinate(
        "Leak next to the transformer.",
        [sim_near("SIM-ELE-TRF-002", 20)],
        others=[pump],
        deps=shipped,
        department="WATER",
    )
    assert not of(result, F.VERIFIED_DEPENDENCY)
    [link] = of(result, F.UNKNOWN, unknown_reason="SIMULATED_DEPENDENCY")
    assert link["subject"]["reference"] == "SIM-WTR-AST-005"
    assert link["related"]["reference"] == "SIM-ELE-TRF-002"
    assert link["data_basis"] == "SIMULATED"
    assert "not a real relationship" in link["statement"]
    [impact] = of(result, F.POSSIBLE_IMPACT, ref="SIM-WTR-AST-005")
    assert impact["support_level"] == "UNVERIFIED"
    assert "SIMULATED" in impact["statement"]
    # Even the reported water-on-transformer condition is not supported on sample data.
    [exposure] = of(result, F.POSSIBLE_IMPACT, ref="SIM-ELE-TRF-002")
    assert exposure["support_level"] == "UNVERIFIED" and exposure["data_basis"] == "SIMULATED"
    assert all(f["support_level"] != "SUPPORTED" for f in of(result, F.POSSIBLE_IMPACT))
    assert result["data_basis"]["simulated_records"] == 2
    assert any("SIMULATED sample data" in note for note in result["notes"])


@pytest.mark.simulated_data
def test_simulated_dependency_declared_confirmed_is_downgraded() -> None:
    """[SIMULATED] A CONFIRMED declaration with evidence between sample assets is still not a
    verified dependency."""
    deps = [
        Dependency(
            "SIM-WTR-AST-005", "SIM-ELE-TRF-002", "POWER_SUPPLY", B.CONFIRMED, "Feeder map 1"
        )
    ]
    result = coordinate(
        "Leak.",
        [sim_near("SIM-ELE-TRF-002", 20), sim_near("SIM-WTR-AST-005", 150)],
        deps=deps,
    )
    assert not of(result, F.VERIFIED_DEPENDENCY)
    [link] = of(result, F.UNKNOWN, unknown_reason="SIMULATED_DEPENDENCY")
    assert link["relationship"]["declared_basis"] == "CONFIRMED"
    assert link["relationship"]["basis"] == "SIMULATED"
    assert "Declared CONFIRMED, downgraded." in link["statement"]


@pytest.mark.real_data
@pytest.mark.simulated_data
def test_real_and_simulated_assets_are_labelled_per_finding() -> None:
    """[REAL: OpenStreetMap road] + [SIMULATED transformer] around one incident."""
    result = coordinate(
        "Pipe burst, water flooding the road towards the transformer.",
        [osm_near(OSM_ROADS[0]), sim_near("SIM-ELE-TRF-006", 40)],
    )
    by_ref = {f["subject"]["reference"]: f for f in of(result, F.SPATIAL_PROXIMITY)}
    assert by_ref[OSM_ROADS[0]]["data_basis"] == "REAL"
    assert by_ref["SIM-ELE-TRF-006"]["data_basis"] == "SIMULATED"
    assert by_ref["SIM-ELE-TRF-006"]["subject"]["simulated"] is True
    road = of(result, F.POSSIBLE_IMPACT, department="ROADS_TRAFFIC")
    power = of(result, F.POSSIBLE_IMPACT, department="ELECTRICITY")
    assert road and all(f["support_level"] == "SUPPORTED" for f in road)
    assert power and all(f["support_level"] == "UNVERIFIED" for f in power)
    assert departments(result)["ELECTRICITY"]["supported_possible_impacts"] == 0
    assert result["data_basis"]["by_data_source"] == {"OPENSTREETMAP": 1, "SIMULATED": 1}


# ------------------------------------------------------------------------ fixture data


@pytest.mark.fixture_data
def test_verified_dependency_between_nearby_assets_is_separate_from_their_proximity() -> None:
    """[FIXTURE] A register pumping station and the transformer feeding it (declared CONFIRMED
    with an evidence reference), both near the leak."""
    pump, trf = register("OFF-PS-1", "WATER_ASSET"), register("OFF-TRF-1", "ELECTRICITY_ASSET")
    deps = [Dependency("OFF-PS-1", "OFF-TRF-1", "POWER_SUPPLY", B.CONFIRMED, "Feeder map 7")]
    result = coordinate("Leak at the pumping station.", [near(pump, 12), near(trf, 15)], deps=deps)

    assert len(of(result, F.SPATIAL_PROXIMITY)) == 2  # proximity, reported on its own
    [verified] = of(result, F.VERIFIED_DEPENDENCY)
    assert verified["connection_established"] is True
    assert verified["subject"]["reference"] == "OFF-PS-1"
    assert verified["related"]["reference"] == "OFF-TRF-1"
    assert verified["relationship"]["dependency_type"] == "POWER_SUPPLY"
    assert "Feeder map 7" in verified["statement"]
    assert set(verified["departments"]) == {"WATER", "ELECTRICITY"}
    [impact] = of(result, F.POSSIBLE_IMPACT, ref="OFF-PS-1")
    assert impact["support_level"] == "SUPPORTED"
    assert verified["finding_id"] in impact["supporting_finding_ids"]
    assert "is only near the incident" in impact["statement"]
    # Electricity's transformer supplies a possibly affected asset.
    assert departments(result)["ELECTRICITY"]["relevance"] == "LINKED_BY_DEPENDENCY"
    assert departments(result)["ELECTRICITY"]["strongest_evidence"] == "VERIFIED_DEPENDENCY"


@pytest.mark.fixture_data
def test_dependency_chain_beyond_the_search_radius() -> None:
    """[FIXTURE] transformer (nearby) -> pumping station (CONFIRMED) -> tank (ASSUMED)."""
    trf = register("OFF-TRF-1", "ELECTRICITY_ASSET")
    pump, tank = register("OFF-PS-1", "WATER_ASSET"), register("OFF-TANK-1", "WATER_ASSET")
    deps = [
        Dependency("OFF-PS-1", "OFF-TRF-1", "POWER_SUPPLY", B.CONFIRMED, "Feeder map 7"),
        Dependency("OFF-TANK-1", "OFF-PS-1", "WATER_SUPPLY", B.CONFIRMED),  # no evidence
    ]
    result = coordinate(
        "Power cut at the substation.",
        [near(trf, 30)],
        others=[pump, tank],
        deps=deps,
        incident_type="POWER_OUTAGE",
        department="ELECTRICITY",
    )
    [verified] = of(result, F.VERIFIED_DEPENDENCY)
    [assumed] = of(result, F.UNKNOWN, unknown_reason="DEPENDENCY_NOT_VERIFIED")
    assert assumed["subject"]["reference"] == "OFF-TANK-1"
    assert "Declared CONFIRMED, downgraded." in assumed["statement"]  # no evidence reference
    pump_impact = of(result, F.POSSIBLE_IMPACT, ref="OFF-PS-1")[0]
    tank_impact = of(result, F.POSSIBLE_IMPACT, ref="OFF-TANK-1")[0]
    assert pump_impact["support_level"] == "SUPPORTED"
    assert pump_impact["relationship"]["path"] == ["OFF-TRF-1", "OFF-PS-1"]
    assert tank_impact["support_level"] == "UNVERIFIED"
    assert tank_impact["relationship"]["depth"] == 2
    assert {verified["finding_id"], assumed["finding_id"]} <= set(
        tank_impact["supporting_finding_ids"]
    )
    assert tank_impact["cross_department"] is True
    assert departments(result)["WATER"]["relevance"] == "POTENTIALLY_AFFECTED"
    assert result["relevant_departments"][0]["department"] == "WATER"


@pytest.mark.fixture_data
def test_outdated_register_record_keeps_the_dependency_but_not_its_support() -> None:
    """[FIXTURE] The pumping station record is marked OUTDATED by its department."""
    trf = register("OFF-TRF-1", "ELECTRICITY_ASSET")
    pump = register("OFF-PS-1", "WATER_ASSET", verification="OUTDATED")
    deps = [Dependency("OFF-PS-1", "OFF-TRF-1", "POWER_SUPPLY", B.CONFIRMED, "Feeder map 7")]
    result = coordinate("Leak.", [near(trf, 30)], others=[pump], deps=deps)
    [verified] = of(result, F.VERIFIED_DEPENDENCY)
    assert any(e["kind"] == "DATA_RELIABILITY" for e in verified["evidence"])
    [impact] = of(result, F.POSSIBLE_IMPACT, ref="OFF-PS-1")
    assert impact["support_level"] == "UNVERIFIED"
    assert "outdated or unknown-quality" in impact["statement"]


@pytest.mark.fixture_data
def test_missing_location_data_and_hidden_relationships_are_unknown() -> None:
    """[FIXTURE] No GPS, no mapped waste data, two relationships outside the caller's access."""
    coverage = {k: v for k, v in FULL_COVERAGE.items() if k != "WASTE_MANAGEMENT"}
    result = coordinate("Leak somewhere.", [], coverage=coverage, omitted=2, location=False)
    reasons = {f["unknown_reason"] for f in of(result, F.UNKNOWN)}
    assert reasons == {"NO_LOCATION", "NO_MAPPED_DATA", "RELATIONSHIP_NOT_VISIBLE"}
    assert result["counts"] == {
        "VERIFIED_DEPENDENCY": 0,
        "POSSIBLE_IMPACT": 0,
        "SPATIAL_PROXIMITY": 0,
        "UNKNOWN": 3,
    }
    assert result["incident"]["location_available"] is False
    [waste] = of(result, F.UNKNOWN, unknown_reason="NO_MAPPED_DATA")
    assert waste["departments"] == ["WASTE_MANAGEMENT"]
    assert "Absence of data is not absence of assets" in waste["statement"]
    by_dept = departments(result)
    assert by_dept["WASTE_MANAGEMENT"]["relevance"] == "UNDETERMINED"
    assert by_dept["ROADS_TRAFFIC"]["relevance"] == "NOT_INDICATED"
    assert [d["department"] for d in result["relevant_departments"]] == ["WASTE_MANAGEMENT"]
    assert result["critical_facilities"] == []


# ------------------------------------------------------------- the central agent (stubbed)


def fake_incident(department: str = "WATER") -> SimpleNamespace:
    return SimpleNamespace(
        id=INCIDENT_ID,
        incident_number="INC-000201",
        title="Burst water main",
        description="Burst pipe flooding the road; water is reaching the transformer.",
        location_description="Near the junction",
        incident_type="WATER_PIPELINE_LEAKAGE",
        department=SimpleNamespace(code=DepartmentCode(department)),
        department_id=DEPT_IDS[department],
        reported_by=uuid.uuid4(),
    )


@pytest.fixture
def stubbed(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """[REAL: OpenStreetMap] the real cluster, served by stubbed PostGIS queries."""
    state: dict[str, Any] = {
        "first_order": first_order(
            [osm_near(OSM_TRANSFORMER), *(osm_near(code) for code in OSM_ROADS)],
            places=[osm_place(OSM_HOSPITAL)],
        ),
    }
    monkeypatch.setattr(incident_service, "get_visible", lambda s, u, i: fake_incident())
    monkeypatch.setattr(impact_service, "potential_impacts", lambda *a, **k: state["first_order"])
    monkeypatch.setattr(urban_state, "records_for", lambda *a, **k: [])
    monkeypatch.setattr(decision_agent, "dataset_coverage", lambda s, u: FULL_COVERAGE)
    return state


def run_agent(user: Any = None, session: FakeSession | None = None) -> tuple[Any, FakeSession]:
    session = session or FakeSession()
    agent = UrbanATCDecisionAgent(interpreter=None, explainer=None)
    row = agent.coordinate_departments(
        session,  # type: ignore[arg-type]
        user or make_user(RoleCode.CENTRAL_ADMIN),
        INCIDENT_ID,
        dependencies=[],
    )
    return row, session


@pytest.mark.real_data
def test_agent_stores_the_analysis_with_every_finding_and_its_evidence(stubbed: dict) -> None:
    row, session = run_agent()
    assert session.of(ImpactCoordination) == [row] and session.commits == 1
    assert row.incident_id == INCIDENT_ID and row.visibility == "CITY"
    assert row.primary_department is DepartmentCode.WATER
    assert set(row.relevant_departments) == {"ELECTRICITY", "ROADS_TRAFFIC"}
    assert row.uses_simulated_data is False and row.location_available is True
    assert row.result["agent"] == {"name": "UrbanATCDecisionAgent", "version": "1.0"}
    assert "findings" not in row.result  # one row per finding instead
    assert row.spatial_proximities == 4  # transformer, two roads, hospital
    assert row.possible_impacts == len(
        [f for f in row.findings if f.finding_class is F.POSSIBLE_IMPACT]
    )
    assert all(f.evidence for f in row.findings)
    codes = [f.finding_code for f in row.findings]
    assert codes == sorted(codes) and codes[0] == "F001"
    hospital = next(f for f in row.findings if f.critical_facility)
    assert hospital.entity_type == "PLACE" and hospital.distance_m is not None

    [audit] = session.of(AuditLog)
    assert audit.action == impact_coordination.ANALYSED
    assert audit.new_values["coordination_id"] == str(row.id)
    assert audit.new_values["executed"] is False

    out = impact_coordination.response(row)
    assert out.coordination_id == row.id and out.execution_status == "NOT_EXECUTED"
    assert len(out.findings) == len(row.findings) and out.findings_filtered is False
    only = impact_coordination.response(row, finding_class=F.POSSIBLE_IMPACT)
    assert only.findings and all(f.finding_class is F.POSSIBLE_IMPACT for f in only.findings)
    assert only.counts == out.counts  # counts describe the whole analysis
    power = impact_coordination.response(row, department=DepartmentCode.ELECTRICITY)
    assert all("ELECTRICITY" in f.departments for f in power.findings)
    summary = impact_coordination.summary(row)
    assert summary["incident_reference"] == "INC-000201"


def test_department_scope_and_visibility(stubbed: dict) -> None:
    water_admin = make_user(RoleCode.DEPARTMENT_ADMIN, department_id=WATER_ID)
    row, _ = run_agent(water_admin)
    assert row.visibility == f"DEPARTMENT:{WATER_ID}"
    assert row.requested_by == water_admin.user_id
    with pytest.raises(PermissionDeniedError):
        run_agent(make_user(RoleCode.DEPARTMENT_ADMIN, department_id=ELECTRICITY_ID))
    with pytest.raises(PermissionDeniedError):
        run_agent(make_user(RoleCode.FIELD_WORKER, department_id=WATER_ID))


def test_incident_decision_cites_the_stored_coordination(world: World) -> None:  # noqa: F811
    """The existing agent decision (test_decision_agent world) now carries the analysis."""
    world.assets = []
    explainer = FakeExplainer()
    result, row, session = decide(world, explainer=explainer)
    [coordination] = session.of(ImpactCoordination)
    assert coordination.incident_id == DECISION_INCIDENT_ID
    assert result.cross_department is not None
    assert result.cross_department.coordination_id == coordination.id
    assert result.sources_used["impact_coordination_id"] == str(coordination.id)
    assert session.commits >= 1
    # Gemini sees the classes it must respect, and cannot add a connection.
    facts = explainer.facts["cross_department"]
    assert set(facts) == {
        "relevant_departments",
        "counts",
        "verified_dependencies",
        "critical_facilities",
        "unknowns",
    }
    assert facts["verified_dependencies"] == []
    # Decisions stored before this phase still read back.
    old = dict(row.decision_result)
    old.pop("cross_department")
    assert DecisionResult.model_validate(old).cross_department is None


def test_incident_decision_reports_verified_dependencies(world: World) -> None:  # noqa: F811
    """[FIXTURE] world's nearby transformer feeds a pumping station (CONFIRMED)."""
    world.description = "Water gushing from a burst pipe next to the transformer."
    world.assets = [world_asset("TRF-9", "ELECTRICITY_ASSET", "ELECTRICITY", source="OFFICIAL:T")]
    pump = world_asset("PS-9", "WATER_ASSET", "WATER", source="OFFICIAL:T")
    world.dependents = [pump]
    deps = [Dependency("PS-9", "TRF-9", "POWER_SUPPLY", B.CONFIRMED, "Feeder map 9")]
    result, _, _ = decide(world, dependencies=deps)
    block = result.cross_department
    assert block is not None
    assert len(block.verified_dependencies) == 1
    assert "Feeder map 9" in block.verified_dependencies[0]
    assert block.counts.VERIFIED_DEPENDENCY == 1
    assert "ELECTRICITY" in [d.department for d in block.relevant_departments]


# ------------------------------------------------------------------------------------- API


@pytest.fixture
def as_user(app: FastAPI):  # noqa: ANN201
    def use(user: Any) -> None:
        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db] = lambda: FakeSession()
        app.dependency_overrides[get_dependencies] = lambda: []

    return use


BASE = "/api/v1/decision-agent"


@pytest.mark.real_data
def test_run_endpoint(client: TestClient, as_user: Any, stubbed: dict) -> None:
    as_user(make_user(RoleCode.CENTRAL_ADMIN))
    response = client.post(f"{BASE}/incidents/{INCIDENT_ID}/cross-department-impacts")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["agent"]["name"] == "UrbanATCDecisionAgent"
    assert body["execution_status"] == "NOT_EXECUTED"
    assert body["primary_department"] == "WATER"
    assert len(body["departments"]) == 4
    assert {f["finding_class"] for f in body["findings"]} >= {
        "SPATIAL_PROXIMITY",
        "POSSIBLE_IMPACT",
        "UNKNOWN",
    }
    assert body["critical_facilities"][0]["critical"] is True


@pytest.mark.real_data
def test_read_endpoints(
    client: TestClient, as_user: Any, stubbed: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    row, _ = run_agent()
    calls: dict[str, Any] = {}

    def remember(name: str, value: Any):  # noqa: ANN202
        def fake(*args: Any, **kwargs: Any) -> Any:
            calls[name] = kwargs
            return value

        return fake

    monkeypatch.setattr(impact_coordination, "latest", remember("latest", row))
    monkeypatch.setattr(impact_coordination, "get", remember("get", row))
    monkeypatch.setattr(impact_coordination, "history", remember("history", ([row], 1)))
    monkeypatch.setattr(impact_coordination, "listing", remember("listing", ([row], 1)))
    as_user(make_user(RoleCode.CENTRAL_ADMIN))

    latest = client.get(
        f"{BASE}/incidents/{INCIDENT_ID}/cross-department-impacts",
        params={"finding_class": "POSSIBLE_IMPACT", "department": "ELECTRICITY"},
    )
    assert latest.status_code == 200, latest.text
    body = latest.json()
    assert body["findings_filtered"] is True
    assert body["findings"] and all(
        f["finding_class"] == "POSSIBLE_IMPACT" and "ELECTRICITY" in f["departments"]
        for f in body["findings"]
    )
    one = client.get(f"{BASE}/cross-department-impacts/{row.id}")
    assert one.status_code == 200 and one.json()["coordination_id"] == str(row.id)
    history = client.get(f"{BASE}/incidents/{INCIDENT_ID}/cross-department-impacts/history")
    assert history.status_code == 200 and history.json()["total"] == 1
    listed = client.get(
        f"{BASE}/cross-department-impacts", params={"department": "ROADS_TRAFFIC"}
    ).json()
    assert listed["items"][0]["relevant_departments"]
    assert calls["listing"]["department"] is DepartmentCode.ROADS_TRAFFIC
    assert calls["listing"]["latest_only"] is True
    bad = client.get(f"{BASE}/cross-department-impacts", params={"department": "PARKS"})
    assert bad.status_code == 422


def test_cross_department_endpoints_need_review_permission(
    client: TestClient, as_user: Any
) -> None:
    paths = [
        ("POST", f"{BASE}/incidents/{INCIDENT_ID}/cross-department-impacts"),
        ("GET", f"{BASE}/incidents/{INCIDENT_ID}/cross-department-impacts"),
        ("GET", f"{BASE}/incidents/{INCIDENT_ID}/cross-department-impacts/history"),
        ("GET", f"{BASE}/cross-department-impacts"),
        ("GET", f"{BASE}/cross-department-impacts/{uuid.uuid4()}"),
    ]
    for method, path in paths:
        assert client.request(method, path).status_code == 401
    as_user(make_user(RoleCode.FIELD_WORKER, department_id=WATER_ID))
    for method, path in paths:
        assert client.request(method, path).status_code == 403, path
