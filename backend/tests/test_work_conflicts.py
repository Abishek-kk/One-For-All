"""Planned-work conflict detection (deterministic rules, no database, no AI).

The real rules, alternatives, fingerprints, status logic, responses and API validation run;
PostGIS measurements (distance, zones intersecting, a point inside a zone) and the assets the
dependency graph associates with each work are given directly. Real PostGIS runs are in
tests/integration/test_work_conflicts.py.

Planned works are always hand-written: none are shipped. The assets they meet are labelled:

* real_data       real OpenStreetMap roads and a transformer shipped in data/osm (Chennai)
* simulated_data  the SIMULATED sample assets and dependency configuration in data/
* fixture_data    hand-written official register entries and a CONFIRMED dependency with an
                  evidence reference (no such real record is shipped)
"""

import itertools
import json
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
from app.intelligence import conflict_rules
from app.intelligence.conflict_rules import (
    DECLARED,
    INSIDE_ZONE,
    NEAR,
    PROXIMITY_NOTE,
    AssetLink,
    DependencyLink,
    PairGeometry,
    WorkFacts,
)
from app.models.enums import (
    AssetCategory,
    ConflictCertainty,
    ConflictEventType,
    ConflictResolution,
    ConflictStatus,
    ConflictType,
    PlannedWorkStatus,
    RelationshipBasis,
    RoleCode,
    Severity,
)
from app.schemas.work_conflict import ConflictOut, DetectionOut
from app.services import work_conflict_service as service
from tests.auth_helpers import ELECTRICITY_ID, WATER_ID, make_user

T, CONFIRMED, POTENTIAL = ConflictType, ConflictCertainty.CONFIRMED, ConflictCertainty.POTENTIAL
P = PlannedWorkStatus
DATA_DIR = Path(__file__).resolve().parents[1] / "data"
NOW = datetime(2026, 12, 18, 9, 0, tzinfo=UTC)
DEPT_IDS = {"WATER": WATER_ID, "ROADS_TRAFFIC": uuid.UUID(int=3), "ELECTRICITY": ELECTRICITY_ID}
_ids = itertools.count(1)


def _features(*parts: str) -> dict[str, dict[str, Any]]:
    data = json.loads(DATA_DIR.joinpath(*parts).read_text("utf-8"))
    return {f["properties"]["asset_code"]: f for f in data["features"]}


OSM = {
    **_features("osm", "chennai-central", "utilities.geojson"),
    **_features("osm", "chennai-central", "roads.geojson"),
}
SIM = _features("simulated", "chennai_simulated_assets.geojson")
# Two real segments of the same named road, and a real transformer, in central Chennai.
ROAD_1, ROAD_2 = "OSM-W157911936", "OSM-W157915162"
TRANSFORMER = "OSM-N12309432906"


# ------------------------------------------------------------------------------ helpers


def work(
    reference: str,
    start: float,
    end: float,
    *,
    status: PlannedWorkStatus = P.APPROVED,
    department: str = "WATER",
    title: str = "Valve replacement",
    requirements: tuple[str, ...] = (),
    zone: bool = False,
    point: bool = True,
) -> WorkFacts:
    """A planned work (fixture_data) scheduled `start` to `end` days from NOW. Works are
    created in id order, so pass them to the rules in creation order (a.id < b.id)."""
    return WorkFacts(
        id=uuid.UUID(int=next(_ids)),
        reference=reference,
        title=title,
        text=title,
        work_type="MAINTENANCE",
        department=department,
        status=status,
        start=NOW + timedelta(days=start),
        end=NOW + timedelta(days=end),
        requirements=frozenset(requirements),
        has_point=point,
        has_zone=zone,
        location={"latitude": 13.04, "longitude": 80.23} if point else None,
        department_id=DEPT_IDS[department],
        submitted_by=uuid.uuid4(),
    )


def _link(
    code: str, props: dict, source: str, association: str, distance: float | None
) -> AssetLink:
    category = AssetCategory(props["category"])
    return AssetLink(
        asset_id=uuid.uuid5(uuid.NAMESPACE_URL, code),
        reference=code,
        name=props.get("name"),
        category=category.value,
        department=sources.CATEGORY_DEPARTMENT[category].value,
        data_source=source,
        association=association,
        distance_m=distance,
    )


def osm(code: str, association: str, distance: float | None = None) -> AssetLink:
    return _link(code, OSM[code]["properties"], sources.OPENSTREETMAP, association, distance)


def sim(code: str, association: str, distance: float | None = None) -> AssetLink:
    return _link(code, SIM[code]["properties"], sources.SIMULATED, association, distance)


def register(code: str, category: str, association: str, distance: float | None = None):  # noqa: ANN201
    props = {"category": category, "name": code}
    return _link(code, props, "OFFICIAL:TEST", association, distance)


def check(
    a: WorkFacts,
    b: WorkFacts,
    geometry: PairGeometry | None = None,
    links_a: tuple[AssetLink, ...] = (),
    links_b: tuple[AssetLink, ...] = (),
    deps: tuple[DependencyLink, ...] = (),
    *,
    now: datetime = NOW,
) -> dict[str, Any] | None:
    geometry = geometry or PairGeometry()
    grounds = conflict_rules.spatial_grounds(a, b, geometry, links_a, links_b, deps)
    conflict = conflict_rules.evaluate(a, b, geometry, grounds, now)
    if conflict is not None:
        _assert_storable(conflict)
    return conflict


def _assert_storable(conflict: dict[str, Any]) -> None:
    """The database checks on planned_work_conflicts hold for every rule result."""
    types, confirmed = conflict["conflict_types"], conflict["confirmed_types"]
    assert len(types) >= 2 and set(confirmed) <= set(types)
    assert (conflict["certainty"] is CONFIRMED) == (
        "SCHEDULE_OVERLAP" in confirmed and len(confirmed) >= 2
    )


def ground(conflict: dict[str, Any], kind: ConflictType) -> dict[str, Any]:
    return next(g for g in conflict["grounds"] if g["type"] == kind)


ZONES_INTERSECT = PairGeometry(distance_m=0.0, zones_intersect=True)


# ------------------------------------------------------------------------ schedules


@pytest.mark.fixture_data
def test_overlapping_schedules_in_intersecting_zones_are_a_confirmed_conflict() -> None:
    a = work("PW-000001", 1, 5, zone=True)
    b = work("PW-000002", 3, 8, zone=True, department="ELECTRICITY", title="Cable jointing")
    conflict = check(a, b, ZONES_INTERSECT)
    assert conflict is not None
    assert conflict["certainty"] is CONFIRMED
    assert conflict["conflict_types"] == ["SCHEDULE_OVERLAP", "LOCATION_OVERLAP"]
    assert conflict["confirmed_types"] == ["LOCATION_OVERLAP", "SCHEDULE_OVERLAP"]
    assert conflict["time"]["start"] == NOW + timedelta(days=3)
    assert conflict["time"]["end"] == NOW + timedelta(days=5)
    assert conflict["cross_department"] is True
    assert "overlap from" in ground(conflict, T.SCHEDULE_OVERLAP)["explanation"]
    assert "intersect" in ground(conflict, T.LOCATION_OVERLAP)["explanation"]


@pytest.mark.fixture_data
@pytest.mark.parametrize(("start", "end"), [(6, 9), (5, 8)])  # later; touching (end exclusive)
def test_same_place_at_different_times_is_not_a_conflict(start: float, end: float) -> None:
    a = work("PW-000003", 1, 5, zone=True)
    b = work("PW-000004", start, end, zone=True)
    assert check(a, b, ZONES_INTERSECT) is None


@pytest.mark.fixture_data
def test_same_time_far_apart_is_not_a_conflict() -> None:
    a, b = work("PW-000005", 1, 5), work("PW-000006", 2, 6)
    assert check(a, b, PairGeometry(distance_m=400.0)) is None
    assert check(a, b, PairGeometry()) is None  # one has no location: nothing to compare


@pytest.mark.fixture_data
def test_work_still_in_progress_after_its_end_is_a_potential_overlap() -> None:
    late = work("PW-000007", -10, -1, status=P.IN_PROGRESS, zone=True)
    b = work("PW-000008", 2, 6, zone=True)
    conflict = check(late, b, ZONES_INTERSECT)
    assert conflict is not None and conflict["certainty"] is POTENTIAL
    overlap = ground(conflict, T.SCHEDULE_OVERLAP)
    assert overlap["certainty"] == "POTENTIAL" and overlap["basis"] == "END_DATE_UNKNOWN"
    # If the late work runs on, the overlap starts when b starts and lasts as long as b.
    assert conflict["time"]["end_known"] is False and conflict["time"]["ongoing"] is False
    assert (conflict["time"]["start"], conflict["time"]["end"]) == (b.start, b.end)
    assert any("actual end" in r for r in conflict["unconfirmed_because"])
    # The location is still established; only the time is uncertain.
    assert conflict["confirmed_types"] == ["LOCATION_OVERLAP"]
    options, note = conflict_rules.alternatives(conflict, {}, NOW)
    assert options == [] and note is not None and note.startswith("Insufficient data")


# ------------------------------------------------------------------------- locations


@pytest.mark.fixture_data
def test_gps_points_close_together_are_only_a_potential_location_overlap() -> None:
    a, b = work("PW-000009", 1, 5), work("PW-000010", 2, 6)
    conflict = check(a, b, PairGeometry(distance_m=30.0))
    assert conflict is not None and conflict["certainty"] is POTENTIAL
    location = ground(conflict, T.LOCATION_OVERLAP)
    assert location["certainty"] == "POTENTIAL" and location["basis"] == "NEARBY"
    assert "extent of the works is not recorded" in location["explanation"]
    assert conflict["confirmed_types"] == ["SCHEDULE_OVERLAP"]
    assert any("Only GPS points" in r for r in conflict["unconfirmed_because"])
    assert check(work("PW-000011", 1, 5), work("PW-000012", 2, 6), PairGeometry(80.0)) is None


@pytest.mark.fixture_data
def test_gps_point_inside_a_drawn_zone_confirms_the_location() -> None:
    a, b = work("PW-000013", 1, 5), work("PW-000014", 2, 6, zone=True)
    conflict = check(a, b, PairGeometry(distance_m=0.0, a_point_in_b_zone=True))
    assert conflict is not None and conflict["certainty"] is CONFIRMED
    location = ground(conflict, T.LOCATION_OVERLAP)
    assert location["basis"] == "POINT_IN_ZONE"
    assert "PW-000013 lies inside the drawn work zone of PW-000014" in location["explanation"]


# ----------------------------------------------------------------------------- roads


@pytest.mark.real_data
def test_works_beside_the_same_real_road_are_a_potential_same_road_conflict() -> None:
    a = work("PW-000015", 1, 5, requirements=("ROAD_CLOSURE",))
    b = work("PW-000016", 2, 6, department="ROADS_TRAFFIC", title="Footpath repair")
    conflict = check(
        a, b, PairGeometry(120.0), (osm(ROAD_1, NEAR, 10.0),), (osm(ROAD_1, NEAR, 20),)
    )
    assert conflict is not None and conflict["certainty"] is POTENTIAL
    road = ground(conflict, T.SAME_ROAD)
    assert road["basis"] == "SAME_ROAD_SEGMENT" and road["data_basis"] == "REAL"
    assert road["assets"][0]["reference"] == ROAD_1
    assert "Gopathi Narayanaswami Road" in road["explanation"]
    # Further than 25 m from the road: not on it.
    far = (osm(ROAD_1, NEAR, 40.0),)
    assert check(a, b, PairGeometry(120.0), (osm(ROAD_1, NEAR, 10.0),), far) is None


@pytest.mark.real_data
def test_drawn_zones_on_the_same_real_road_confirm_same_road() -> None:
    a, b = work("PW-000017", 1, 5, zone=True), work("PW-000018", 2, 6, zone=True)
    conflict = check(
        a,
        b,
        PairGeometry(150.0, False),
        (osm(ROAD_1, INSIDE_ZONE, 0),),
        (osm(ROAD_1, INSIDE_ZONE, 0),),
    )
    assert conflict is not None and conflict["certainty"] is CONFIRMED
    assert conflict["confirmed_types"] == ["SAME_ROAD", "SCHEDULE_OVERLAP"]


@pytest.mark.real_data
def test_two_segments_of_the_same_named_road_with_closures() -> None:
    closure = ("ROAD_CLOSURE",)
    a = work("PW-000019", 1, 5, requirements=closure)
    b = work("PW-000020", 2, 6, requirements=("TRAFFIC_DIVERSION",), department="ROADS_TRAFFIC")
    links_a, links_b = (osm(ROAD_1, NEAR, 5.0),), (osm(ROAD_2, NEAR, 5.0),)
    conflict = check(a, b, PairGeometry(300.0), links_a, links_b)
    assert conflict is not None and conflict["certainty"] is POTENTIAL
    road = ground(conflict, T.SAME_ROAD)
    assert road["basis"] == "SAME_ROAD_NAME"
    assert {x["reference"] for x in road["assets"]} == {ROAD_1, ROAD_2}
    # Without closures or diversions on both, a shared name alone is not a conflict.
    quiet = work("PW-000021", 2, 6, department="ROADS_TRAFFIC")
    assert check(a, quiet, PairGeometry(300.0), links_a, links_b) is None


@pytest.mark.fixture_data
def test_unnamed_roads_are_never_matched_by_name() -> None:
    def unnamed(code: str) -> AssetLink:
        return _link(
            code, {"category": "ROAD", "name": "Unnamed secondary road"}, "OPENSTREETMAP", NEAR, 5
        )

    a = work("PW-000022", 1, 5, requirements=("ROAD_CLOSURE",))
    b = work("PW-000023", 2, 6, requirements=("ROAD_CLOSURE",))
    assert check(a, b, PairGeometry(300.0), (unnamed("OSM-W1"),), (unnamed("OSM-W2"),)) is None


# ---------------------------------------------------------------------- service areas


@pytest.mark.fixture_data
def test_same_declared_interruption_nearby_is_only_a_potential_service_area_conflict() -> None:
    cut = ("WATER_INTERRUPTION",)
    a, b = work("PW-000024", 1, 5, requirements=cut), work("PW-000025", 2, 6, requirements=cut)
    conflict = check(a, b, PairGeometry(300.0))
    assert conflict is not None and conflict["certainty"] is POTENTIAL
    service_area = ground(conflict, T.SERVICE_AREA)
    assert service_area["certainty"] == "POTENTIAL"
    assert "boundaries are not in the data" in service_area["not_confirmed_because"][0]
    assert check(a, b, PairGeometry(700.0)) is None


# ------------------------------------------------- infrastructure: proximity is never proof


@pytest.mark.real_data
def test_an_asset_near_both_works_is_never_a_confirmed_infrastructure_conflict() -> None:
    a = work("PW-000026", 1, 5, title="Pipe excavation")
    b = work("PW-000027", 2, 6, department="ELECTRICITY", title="Cable fault repair")
    conflict = check(
        a, b, PairGeometry(70.0), (osm(TRANSFORMER, NEAR, 10.0),), (osm(TRANSFORMER, NEAR, 15),)
    )
    assert conflict is not None and conflict["certainty"] is POTENTIAL
    shared = ground(conflict, T.SHARED_INFRASTRUCTURE)
    assert shared["certainty"] == "POTENTIAL" and shared["basis"] == "SPATIAL_ASSOCIATION"
    assert shared["data_basis"] == "REAL"
    assert PROXIMITY_NOTE in shared["caveats"]
    assert "Spatial association only" in shared["not_confirmed_because"][0]
    assert conflict["confirmed_types"] == ["SCHEDULE_OVERLAP"]


@pytest.mark.real_data
def test_a_drawn_zone_covering_an_asset_does_not_show_the_work_involves_it() -> None:
    a, b = work("PW-000028", 1, 5, zone=True), work("PW-000029", 2, 6, zone=True)
    inside = (osm(TRANSFORMER, INSIDE_ZONE, 0.0),)
    conflict = check(a, b, PairGeometry(90.0, False), inside, inside)
    assert conflict is not None
    assert ground(conflict, T.SHARED_INFRASTRUCTURE)["certainty"] == "POTENTIAL"
    assert conflict["certainty"] is POTENTIAL


@pytest.mark.real_data
def test_an_asset_named_by_both_works_confirms_shared_infrastructure() -> None:
    a, b = work("PW-000030", 1, 5), work("PW-000031", 2, 6, department="ELECTRICITY")
    declared = (osm(TRANSFORMER, DECLARED),)
    conflict = check(a, b, PairGeometry(), declared, declared)
    assert conflict is not None and conflict["certainty"] is CONFIRMED
    shared = ground(conflict, T.SHARED_INFRASTRUCTURE)
    assert shared["basis"] == "DECLARED_BY_BOTH"
    assert "named in PW-000030's record" in shared["explanation"]


@pytest.mark.simulated_data
def test_a_simulated_asset_never_confirms_a_conflict() -> None:
    a, b = work("PW-000032", 1, 5), work("PW-000033", 2, 6)
    declared = (sim("SIM-WTR-AST-005", DECLARED),)
    conflict = check(a, b, PairGeometry(), declared, declared)
    assert conflict is not None and conflict["certainty"] is POTENTIAL
    shared = ground(conflict, T.SHARED_INFRASTRUCTURE)
    assert shared["data_basis"] == "SIMULATED" and conflict["uses_simulated_data"] is True
    assert "SIMULATED sample data" in shared["not_confirmed_because"][0]


# --------------------------------------------------------------- dependent infrastructure

PUMP, FEEDER = "OFF-PS-1", "OFF-TRF-1"


def _dependency(basis: RelationshipBasis = RelationshipBasis.CONFIRMED) -> DependencyLink:
    return DependencyLink(
        dependent_id=uuid.uuid5(uuid.NAMESPACE_URL, PUMP),
        supplier_id=uuid.uuid5(uuid.NAMESPACE_URL, FEEDER),
        dependency_type="POWER_SUPPLY",
        basis=basis,
        evidence="Feeder map 7" if basis is RelationshipBasis.CONFIRMED else None,
    )


def _pump_and_feeder_works(shutdown: bool = True) -> tuple[WorkFacts, WorkFacts]:
    pump_work = work("PW-000040", 1, 5, title="Pump overhaul")
    feeder_work = work(
        "PW-000041",
        2,
        4,
        department="ELECTRICITY",
        title="Transformer maintenance",
        requirements=("POWER_SHUTDOWN",) if shutdown else (),
    )
    return pump_work, feeder_work


@pytest.mark.fixture_data
def test_confirmed_dependency_with_a_declared_shutdown_is_a_confirmed_conflict() -> None:
    pump_work, feeder_work = _pump_and_feeder_works()
    conflict = check(
        pump_work,
        feeder_work,
        PairGeometry(2000.0),
        (register(PUMP, "WATER_ASSET", DECLARED),),
        (register(FEEDER, "ELECTRICITY_ASSET", DECLARED),),
        (_dependency(),),
    )
    assert conflict is not None and conflict["certainty"] is CONFIRMED
    dependent = ground(conflict, T.DEPENDENT_INFRASTRUCTURE)
    assert dependent["certainty"] == "CONFIRMED"
    assert dependent["dependency"]["upstream_work"] == "PW-000041"
    assert dependent["dependency"]["interruptions"] == ["POWER_SHUTDOWN"]
    assert "evidence: Feeder map 7" in dependent["explanation"]
    assert conflict["severity"] is Severity.HIGH
    rules = {p["rule"] for p in conflict["severity_points"]}
    assert {"confirmed", "dependent_infrastructure", "cross_department"} <= rules


@pytest.mark.fixture_data
@pytest.mark.parametrize(
    ("basis", "association", "shutdown", "reason"),
    [
        (RelationshipBasis.ASSUMED, DECLARED, True, "declared without an evidence reference"),
        (RelationshipBasis.CONFIRMED, NEAR, True, "does not name it"),
        (RelationshipBasis.CONFIRMED, DECLARED, False, "declares no interruption"),
    ],
)
def test_unestablished_dependency_conflicts_stay_potential(
    basis: RelationshipBasis, association: str, shutdown: bool, reason: str
) -> None:
    pump_work, feeder_work = _pump_and_feeder_works(shutdown)
    conflict = check(
        pump_work,
        feeder_work,
        PairGeometry(2000.0),
        (register(PUMP, "WATER_ASSET", association, 12.0),),
        (register(FEEDER, "ELECTRICITY_ASSET", DECLARED),),
        (_dependency(basis),),
    )
    assert conflict is not None and conflict["certainty"] is POTENTIAL
    dependent = ground(conflict, T.DEPENDENT_INFRASTRUCTURE)
    assert dependent["certainty"] == "POTENTIAL"
    assert any(reason in r for r in dependent["not_confirmed_because"])


@pytest.mark.simulated_data
def test_shipped_simulated_dependency_is_only_a_potential_conflict() -> None:
    shipped = dependency_config.load(DATA_DIR)
    records = [
        {
            "entity_id": uuid.uuid5(uuid.NAMESPACE_URL, code),
            "entity_type": "INFRASTRUCTURE_ASSET",
            "reference": code,
            "data_source": sources.SIMULATED,
        }
        for code in ("SIM-WTR-AST-005", "SIM-ELE-TRF-002")
    ]
    links = service.declared_links(records, shipped)
    assert len(links) == 1 and links[0].basis is RelationshipBasis.SIMULATED
    pump_work, feeder_work = _pump_and_feeder_works()
    conflict = check(
        pump_work,
        feeder_work,
        PairGeometry(),
        (sim("SIM-WTR-AST-005", DECLARED),),
        (sim("SIM-ELE-TRF-002", DECLARED),),
        tuple(links),
    )
    assert conflict is not None and conflict["certainty"] is POTENTIAL
    dependent = ground(conflict, T.DEPENDENT_INFRASTRUCTURE)
    assert dependent["dependency"]["basis"] == "SIMULATED"
    assert any("SIMULATED" in r for r in dependent["not_confirmed_because"])


# ----------------------------------------------------------------- sequence and options


@pytest.mark.fixture_data
def test_excavation_after_resurfacing_is_a_potential_sequence_conflict() -> None:
    surface = work(
        "PW-000050", 6, 8, zone=True, title="Road resurfacing", department="ROADS_TRAFFIC"
    )
    dig = work("PW-000051", 12, 14, zone=True, title="Pipe trench excavation")
    conflict = check(surface, dig, ZONES_INTERSECT)
    assert conflict is not None and conflict["certainty"] is POTENTIAL
    assert conflict["conflict_types"] == ["SCHEDULE_SEQUENCE", "LOCATION_OVERLAP"]
    assert conflict["time"]["relation"] == "SEQUENCE" and conflict["time"]["gap_hours"] == 96
    options, _ = conflict_rules.alternatives(conflict, {}, NOW)
    # Never excavation after the new surface: resurface after the excavation, or dig first.
    assert [(o["kind"], o["work_reference"]) for o in options] == [
        ("RESCHEDULE_AFTER", "PW-000050"),
        ("RESCHEDULE_BEFORE", "PW-000051"),
    ]
    assert options[0]["proposed_start"] == dig.end + timedelta(days=1)
    assert options[1]["proposed_end"] == surface.start - timedelta(days=1)
    # The right order (excavation first) is not a conflict.
    dig_first = work("PW-000052", 1, 3, zone=True, title="Pipe trench excavation")
    resurface = work("PW-000053", 6, 8, zone=True, title="Road resurfacing")
    assert check(dig_first, resurface, ZONES_INTERSECT) is None


@pytest.mark.fixture_data
def test_alternatives_avoid_related_works_and_never_start_too_soon() -> None:
    a = work("PW-000060", 2, 5, zone=True, requirements=("ROAD_CLOSURE",))
    b = work("PW-000061", 3, 6, zone=True, department="ROADS_TRAFFIC")
    c = work("PW-000062", 7, 9, department="ELECTRICITY")  # shares a road with a
    conflict = check(a, b, ZONES_INTERSECT)
    assert conflict is not None
    options, note = conflict_rules.alternatives(conflict, {a.id: [b, c], b.id: [a]}, NOW)
    assert note is None
    by_kind = {(o["kind"], o["work_reference"]): o for o in options}
    later_a = by_kind[("RESCHEDULE_AFTER", "PW-000060")]
    # After b (day 6 + 1) would clash with c (days 7-9, 1 day buffer): moved past c.
    assert later_a["proposed_start"] == c.end + timedelta(days=1)
    assert later_a["proposed_end"] - later_a["proposed_start"] == a.end - a.start
    assert {"reference": "PW-000062", "department": "ELECTRICITY"} in later_a["checked_against"]
    assert by_kind[("RESCHEDULE_AFTER", "PW-000061")]["proposed_start"] == a.end + timedelta(days=1)
    assert ("COMBINE", "PW-000060 + PW-000061") in by_kind
    assert [o["alternative_id"] for o in options] == [f"ALT{i}" for i in range(1, len(options) + 1)]
    for option in options:
        assert option["proposed_start"] >= NOW + timedelta(hours=24)
        assert option["proposed_start"].minute == 0
    # Moving a before b would start within 24 hours: not offered.
    assert ("RESCHEDULE_BEFORE", "PW-000060") not in by_kind


@pytest.mark.fixture_data
def test_no_alternatives_for_works_already_under_way() -> None:
    a = work("PW-000070", -2, 3, status=P.IN_PROGRESS, zone=True)
    b = work("PW-000071", -1, 4, status=P.IN_PROGRESS, zone=True)
    conflict = check(a, b, ZONES_INTERSECT)
    assert conflict is not None and conflict["certainty"] is CONFIRMED
    options, note = conflict_rules.alternatives(conflict, {}, NOW)
    assert options == [] and note is not None and "has started" in note


# ----------------------------------------------------------------- storage and status


@pytest.mark.fixture_data
def test_fingerprint_ignores_severity_but_not_schedules() -> None:
    a, b = work("PW-000080", 1, 5, zone=True), work("PW-000081", 3, 8, zone=True)
    now = check(a, b, ZONES_INTERSECT)
    later = check(a, b, ZONES_INTERSECT, now=NOW - timedelta(days=20))  # not imminent then
    assert now is not None and later is not None
    assert now["severity_points"] != later["severity_points"]
    assert conflict_rules.fingerprint(now) == conflict_rules.fingerprint(later)
    moved = WorkFacts(**{**{f: getattr(b, f) for f in b.__slots__}, "end": b.end + timedelta(1)})
    changed = check(a, moved, ZONES_INTERSECT)
    assert changed is not None
    assert conflict_rules.fingerprint(changed) != conflict_rules.fingerprint(now)


S, E = ConflictStatus, ConflictEventType


@pytest.mark.parametrize(
    ("status", "changed", "expected"),
    [
        (S.OPEN, False, (S.OPEN, None)),
        (S.OPEN, True, (S.OPEN, E.UPDATED)),
        (S.ACKNOWLEDGED, False, (S.ACKNOWLEDGED, None)),
        (S.ACKNOWLEDGED, True, (S.OPEN, E.REOPENED)),
        (S.RESOLVED, False, (S.RESOLVED, None)),
        (S.RESOLVED, True, (S.OPEN, E.REOPENED)),
        (S.DISMISSED, True, (S.OPEN, E.REOPENED)),
        (S.CLEARED, False, (S.OPEN, E.REOPENED)),
    ],
)
def test_redetection_keeps_decisions_unless_the_conflict_changed(
    status: ConflictStatus, changed: bool, expected: tuple
) -> None:
    assert service.reconcile(status, changed) == expected


def test_status_transitions() -> None:
    assert service.TRANSITIONS[S.OPEN] == {S.ACKNOWLEDGED, S.RESOLVED, S.DISMISSED}
    assert service.TRANSITIONS[S.RESOLVED] == {S.OPEN}
    assert service.TRANSITIONS[S.CLEARED] == frozenset()  # only detection reopens it


# -------------------------------------------------------------------------- responses


def fake_row(conflict: dict[str, Any], **overrides: Any) -> SimpleNamespace:
    values = service.row_values(conflict, NOW)
    return SimpleNamespace(
        id=uuid.uuid4(),
        work_a_id=conflict["work_a"].id,
        work_b_id=conflict["work_b"].id,
        status=S.OPEN,
        first_detected_at=NOW,
        detection_count=1,
        status_changed_at=None,
        status_changed_by=None,
        status_note=None,
        resolution=None,
        chosen_alternative=None,
        **{**values, **overrides},
    )


def _water_conflict_near_simulated_feeder() -> dict[str, Any]:
    a, b = work("PW-000090", 1, 5), work("PW-000091", 2, 6, title="Pipe excavation")
    feeder = sim("SIM-ELE-TRF-002", NEAR, 12.0)
    conflict = check(a, b, PairGeometry(30.0), (feeder,), (feeder,))
    assert conflict is not None
    conflict["alternatives"], conflict["alternatives_note"] = conflict_rules.alternatives(
        conflict, {}, NOW
    )
    return conflict


@pytest.mark.simulated_data
def test_department_readers_do_not_see_other_departments_restricted_assets() -> None:
    row = fake_row(_water_conflict_near_simulated_feeder())
    water_admin = make_user(RoleCode.DEPARTMENT_ADMIN, department_id=WATER_ID)
    power_admin = make_user(RoleCode.DEPARTMENT_ADMIN, department_id=ELECTRICITY_ID)
    central = make_user(RoleCode.CENTRAL_ADMIN)
    assert service.can_see(water_admin, row) and service.can_see(central, row)
    assert not service.can_see(power_admin, row)

    seen = ConflictOut.model_validate(service.response(row, water_admin))
    shared = next(g for g in seen.grounds if g.type is T.SHARED_INFRASTRUCTURE)
    assert shared.assets[0].restricted is True and shared.assets[0].reference is None
    assert "cannot see" in shared.explanation and "SIM-ELE-TRF-002" not in shared.explanation
    assert seen.explanation.proximity_note == PROXIMITY_NOTE
    full = ConflictOut.model_validate(service.response(row, central))
    shared = next(g for g in full.grounds if g.type is T.SHARED_INFRASTRUCTURE)
    assert shared.assets[0].reference == "SIM-ELE-TRF-002" and not shared.assets[0].restricted
    assert full.execution_status == "NOT_EXECUTED"
    assert full.explanation.unconfirmed_because


# -------------------------------------------------------------------------------- API

BASE = "/api/v1/planned-work-conflicts"


@pytest.fixture
def as_user(app: FastAPI):  # noqa: ANN201
    def use(user: Any) -> None:
        app.dependency_overrides[get_current_user] = lambda: user
        app.dependency_overrides[get_db] = lambda: SimpleNamespace()
        app.dependency_overrides[get_dependencies] = lambda: []

    return use


def test_conflict_endpoints_need_review_permission(client: TestClient, as_user: Any) -> None:
    conflict = f"{BASE}/{uuid.uuid4()}"
    paths = [
        ("POST", f"{BASE}/detect"),
        ("GET", BASE),
        ("GET", conflict),
        ("POST", f"{conflict}/acknowledge"),
        ("POST", f"{conflict}/resolve"),
        ("POST", f"{conflict}/dismiss"),
        ("POST", f"{conflict}/reopen"),
    ]
    for method, path in paths:
        assert client.request(method, path).status_code == 401
    as_user(make_user(RoleCode.FIELD_WORKER, department_id=WATER_ID))
    for method, path in paths:
        assert client.request(method, path).status_code == 403, path


def test_city_wide_detection_is_for_central_administrators() -> None:
    admin = make_user(RoleCode.DEPARTMENT_ADMIN, department_id=WATER_ID)
    with pytest.raises(PermissionDeniedError, match="central administrators"):
        service.detect(SimpleNamespace(), admin, dependencies=[])  # type: ignore[arg-type]


@pytest.mark.simulated_data
def test_detect_endpoint(client: TestClient, as_user: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    row = fake_row(_water_conflict_near_simulated_feeder())
    calls: dict[str, Any] = {}

    def fake_detect(session: Any, user: Any, **kwargs: Any) -> service.Detection:
        calls.update(kwargs)
        detection = service.Detection("WORK", kwargs["work_id"], NOW, 4, 3, ["PW-000099"], [])
        detection.counts.update(new=1, confirmed=0, potential=1)
        detection.rows.append(row)  # type: ignore[arg-type]
        return detection

    monkeypatch.setattr(service, "detect", fake_detect)
    as_user(make_user(RoleCode.DEPARTMENT_ADMIN, department_id=WATER_ID))
    work_id = uuid.uuid4()
    response = client.post(f"{BASE}/detect", json={"work_id": str(work_id)})
    assert response.status_code == 200, response.text
    body = DetectionOut.model_validate(response.json())
    assert calls["work_id"] == work_id and body.scope == "WORK"
    assert body.counts == {"new": 1, "confirmed": 0, "potential": 1}
    assert body.conflicts[0].certainty is POTENTIAL and body.not_visible == 0
    assert body.works_without_location == ["PW-000099"]
    assert client.post(f"{BASE}/detect", json={"work_id": "x"}).status_code == 422
    assert client.post(f"{BASE}/detect", json={"radius": 5}).status_code == 422


@pytest.mark.simulated_data
def test_list_and_read_endpoints(
    client: TestClient, as_user: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    row = fake_row(_water_conflict_near_simulated_feeder())
    seen: dict[str, Any] = {}

    def fake_listing(session: Any, user: Any, filters: Any, **page: Any) -> tuple:
        seen["filters"], seen["page"] = filters, page
        return [row], 1

    event = SimpleNamespace(
        event_type=E.DETECTED,
        from_status=None,
        to_status=S.OPEN,
        actor_id=None,
        note=None,
        detail={"certainty": "POTENTIAL"},
        created_at=NOW,
    )
    monkeypatch.setattr(service, "listing", fake_listing)
    monkeypatch.setattr(service, "get", lambda session, user, conflict_id: row)
    monkeypatch.setattr(service, "events", lambda session, conflict_id: [event])
    as_user(make_user(RoleCode.CENTRAL_ADMIN))
    listed = client.get(
        BASE,
        params=[
            ("status", "OPEN"),
            ("status", "ACKNOWLEDGED"),
            ("conflict_type", "SHARED_INFRASTRUCTURE"),
            ("department", "WATER"),
        ],
    )
    assert listed.status_code == 200, listed.text
    assert listed.json()["total"] == 1
    filters = seen["filters"]
    assert filters.statuses == (S.OPEN, S.ACKNOWLEDGED)
    assert filters.conflict_type is T.SHARED_INFRASTRUCTURE
    assert seen["page"] == {"limit": 50, "offset": 0}
    one = client.get(f"{BASE}/{row.id}")
    assert one.status_code == 200, one.text
    assert one.json()["events"][0]["event_type"] == "DETECTED"
    assert client.get(BASE, params={"conflict_type": "NEARBY"}).status_code == 422


def test_management_endpoints(
    client: TestClient, as_user: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    row = fake_row(_water_conflict_near_simulated_feeder())
    calls: list[tuple] = []

    def fake_change(session: Any, user: Any, conflict_id: Any, status: Any, note: Any, **kw: Any):  # noqa: ANN202
        calls.append((status, note, kw))
        return row

    monkeypatch.setattr(service, "change_status", fake_change)
    as_user(make_user(RoleCode.CENTRAL_ADMIN))
    url = f"{BASE}/{row.id}"
    assert client.post(f"{url}/acknowledge").status_code == 200
    reason = "Both departments agreed to move the excavation."
    resolved = client.post(
        f"{url}/resolve",
        json={"resolution": "RESCHEDULED", "note": reason, "alternative_id": "ALT1"},
    )
    assert resolved.status_code == 200, resolved.text
    dismissed = client.post(f"{url}/dismiss", json={"note": "Opposite sides of the flyover."})
    reopened = client.post(f"{url}/reopen", json={"note": "The flyover closure was extended."})
    assert dismissed.status_code == reopened.status_code == 200
    assert [c[0] for c in calls] == [S.ACKNOWLEDGED, S.RESOLVED, S.DISMISSED, S.OPEN]
    assert calls[1][2] == {"resolution": ConflictResolution.RESCHEDULED, "alternative_id": "ALT1"}
    # A decision needs a reason of at least 10 characters; resolutions are an enum.
    assert client.post(f"{url}/dismiss", json={"note": "no"}).status_code == 422
    assert (
        client.post(f"{url}/resolve", json={"resolution": "DONE", "note": reason}).status_code
        == 422
    )
    assert client.post(f"{url}/resolve", json={"resolution": "ACCEPTED"}).status_code == 422
    bad_alternative = {"resolution": "ACCEPTED", "note": reason, "alternative_id": "ALT-1"}
    assert client.post(f"{url}/resolve", json=bad_alternative).status_code == 422
    assert len(calls) == 4


# ------------------------------------------------------------- detection run (no database)


class StoreSession:
    """Just enough of a Session for run(): stored rows and events kept in lists."""

    def __init__(self, closed: dict[uuid.UUID, Any] | None = None) -> None:
        self.rows: list[Any] = []
        self.events: list[Any] = []
        self.closed = closed or {}

    def execute(self, statement: Any) -> None:  # the advisory lock
        return None

    def scalars(self, statement: Any) -> list[Any]:
        return list(self.rows)

    def add(self, item: Any) -> None:
        if type(item).__name__ == "WorkConflictEvent":
            self.events.append(item)
        elif item not in self.rows:
            self.rows.append(item)

    def flush(self) -> None:
        for row in self.rows:
            row.id = row.id or uuid.uuid4()

    def commit(self) -> None:
        self.flush()

    def get(self, model: Any, ident: uuid.UUID) -> Any:
        return self.closed.get(ident)


@pytest.mark.fixture_data
def test_detection_run_stores_keeps_reopens_and_clears(monkeypatch: pytest.MonkeyPatch) -> None:
    a = work("PW-000100", 1, 5, zone=True)
    b = work("PW-000101", 3, 8, zone=True, department="ELECTRICITY")
    state = {"works": [a, b], "geometry": {(a.id, b.id): ZONES_INTERSECT}}
    monkeypatch.setattr(service, "load_activities", lambda s, now: (state["works"], []))
    monkeypatch.setattr(service, "pair_geometries", lambda s, ids, **kw: dict(state["geometry"]))
    monkeypatch.setattr(service, "asset_links", lambda s, works, deps, settings: ({}, []))
    session = StoreSession()

    first = service.run(session, dependencies=[], now=NOW)  # type: ignore[arg-type]
    assert first.counts["new"] == 1 and first.counts["confirmed"] == 1
    (row,) = session.rows
    assert row.status == S.OPEN and row.certainty is CONFIRMED
    assert row.detail["works"][0]["reference"] == "PW-000100"
    assert [e.event_type for e in session.events] == [E.DETECTED]

    second = service.run(session, dependencies=[], now=NOW)  # type: ignore[arg-type]
    assert second.counts["unchanged"] == 1 and row.detection_count == 2

    row.status, row.status_note = S.DISMISSED, "Different carriageways."
    state["works"] = [
        a,
        WorkFacts(**{**{f: getattr(b, f) for f in b.__slots__}, "end": b.end + timedelta(days=2)}),
    ]
    third = service.run(session, dependencies=[], now=NOW)  # type: ignore[arg-type]
    assert third.counts["reopened"] == 1 and row.status == S.OPEN
    assert "changed since it was dismissed" in row.status_note

    state["works"], state["geometry"] = [a], {}
    session.closed[b.id] = SimpleNamespace(work_number="PW-000101", status=P.CANCELLED)
    fourth = service.run(session, dependencies=[], now=NOW)  # type: ignore[arg-type]
    assert fourth.counts["cleared"] == 1 and row.status == S.CLEARED
    assert row.status_note == "PW-000101 is now CANCELLED."
    assert [e.event_type for e in session.events] == [E.DETECTED, E.REOPENED, E.CLEARED]
