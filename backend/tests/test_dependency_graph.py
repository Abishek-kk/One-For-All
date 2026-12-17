"""Dependency graph building and the dependency configuration (no database)."""

import json
import uuid
from pathlib import Path
from typing import Any

import pytest

from app.gis import dependencies, sources
from app.gis.dependencies import Dependency, DependencyConfigError
from app.models.enums import EntityType, RelationshipBasis, RelationshipType
from app.services.dependency_graph import SpatialLink, build_graph, dependents_of, serialize

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
B, T = RelationshipBasis, RelationshipType


def node(code: str, source: str = "OFFICIAL:TEST", kind: str = "INFRASTRUCTURE_ASSET") -> dict:
    return {
        "entity_id": uuid.uuid5(uuid.NAMESPACE_DNS, code),
        "entity_type": EntityType(kind),
        "reference": code,
        "name": code,
        "category": "WATER_ASSET",
        "department": {"id": uuid.uuid4(), "code": "WATER", "name": "Water Management"},
        "location": {"latitude": 13.08, "longitude": 80.27},
        "data_source": source,
        "verification_status": "UNVERIFIED",
        "reliability": {"status": "UNVERIFIED", "simulated": source == sources.SIMULATED},
    }


def edges(graph: Any) -> list[tuple[str, str, str, str]]:
    names = {n: d["reference"] for n, d in graph.nodes(data=True)}
    return sorted(
        (names[s], names[t], str(d["relationship_type"]), str(d["basis"]))
        for s, t, d in graph.edges(data=True)
    )


def test_nodes_keep_their_attributes() -> None:
    pump = node("PS-1")
    graph = build_graph([pump])
    data = graph.nodes[pump["entity_id"]]
    for key in ("entity_id", "entity_type", "department", "location", "data_source"):
        assert data[key] == pump[key]
    assert data["verification_status"] == "UNVERIFIED"


def test_spatial_proximity_is_never_called_a_dependency() -> None:
    incident = node("INC-000001", "FIELD_REPORT", "INCIDENT")
    pipe, cable = node("PIPE-1"), node("CABLE-1")
    graph = build_graph(
        [incident, pipe, cable],
        spatial=[
            SpatialLink(incident["entity_id"], pipe["entity_id"], T.SPATIAL_PROXIMITY, 12.34),
            SpatialLink(incident["entity_id"], cable["entity_id"], T.SPATIAL_PROXIMITY, 40),
        ],
        radius_m=100,
    )
    # Only centre -> asset edges: the two nearby assets are not linked to each other.
    assert edges(graph) == [
        ("INC-000001", "CABLE-1", "SPATIAL_PROXIMITY", "SPATIAL"),
        ("INC-000001", "PIPE-1", "SPATIAL_PROXIMITY", "SPATIAL"),
    ]
    data = graph.get_edge_data(incident["entity_id"], pipe["entity_id"])["SPATIAL_PROXIMITY"]
    assert data["distance_m"] == 12.3
    assert "Spatial proximity only" in data["explanation"]
    assert "not evidence of a physical connection" in data["explanation"]
    assert dependents_of(graph, pipe["entity_id"]) == []


def test_explicit_dependencies_and_their_basis() -> None:
    pump, transformer, tank = node("PS-1"), node("TRF-1"), node("TANK-1")
    sim_pump, sim_trf = node("SIM-PS", sources.SIMULATED), node("SIM-TRF", sources.SIMULATED)
    graph = build_graph(
        [pump, transformer, tank, sim_pump, sim_trf],
        dependencies=[
            Dependency("PS-1", "TRF-1", "POWER_SUPPLY", B.CONFIRMED, evidence="Feeder map 4"),
            Dependency("TANK-1", "PS-1", "WATER_SUPPLY", B.CONFIRMED),  # no evidence
            Dependency("TANK-1", "TRF-1", "POWER_SUPPLY", B.ASSUMED),
            # Declared CONFIRMED, but involves simulated data.
            Dependency("SIM-PS", "SIM-TRF", "POWER_SUPPLY", B.CONFIRMED, evidence="x"),
            # Unknown asset: skipped.
            Dependency("PS-1", "NOT-LOADED", "POWER_SUPPLY", B.ASSUMED),
        ],
    )
    assert edges(graph) == [
        ("PS-1", "TRF-1", "DEPENDS_ON", "CONFIRMED"),
        ("SIM-PS", "SIM-TRF", "DEPENDS_ON", "SIMULATED"),
        ("TANK-1", "PS-1", "DEPENDS_ON", "ASSUMED"),
        ("TANK-1", "TRF-1", "DEPENDS_ON", "ASSUMED"),
    ]
    confirmed = graph.get_edge_data(pump["entity_id"], transformer["entity_id"])
    assert confirmed["DEPENDS_ON:POWER_SUPPLY"]["evidence"] == "Feeder map 4"
    downgraded = graph.get_edge_data(tank["entity_id"], pump["entity_id"])
    assert "downgraded" in downgraded["DEPENDS_ON:WATER_SUPPLY"]["explanation"]
    simulated = graph.get_edge_data(sim_pump["entity_id"], sim_trf["entity_id"])
    assert simulated["DEPENDS_ON:POWER_SUPPLY"]["evidence"] is None
    assert "not a real relationship" in simulated["DEPENDS_ON:POWER_SUPPLY"]["explanation"]

    # One hop only: the tank depends on the pump; nothing is chained further.
    dependents = dependents_of(graph, transformer["entity_id"])
    assert sorted(graph.nodes[d]["reference"] for d, _ in dependents) == ["PS-1", "TANK-1"]


def test_nearby_and_dependent_can_coexist() -> None:
    pump, transformer = node("PS-1"), node("TRF-1")
    graph = build_graph(
        [pump, transformer],
        spatial=[SpatialLink(transformer["entity_id"], pump["entity_id"], T.SPATIAL_PROXIMITY, 30)],
        dependencies=[Dependency("PS-1", "TRF-1", "POWER_SUPPLY", B.ASSUMED)],
    )
    assert graph.number_of_edges() == 2


def test_edges_to_hidden_nodes_are_skipped() -> None:
    mine = node("MINE")
    hidden_id = uuid.uuid4()
    graph = build_graph(
        [mine], spatial=[SpatialLink(mine["entity_id"], hidden_id, T.SPATIAL_PROXIMITY, 5)]
    )
    assert graph.number_of_nodes() == 1
    assert graph.number_of_edges() == 0


def test_serialize() -> None:
    incident = node("INC-000001", "FIELD_REPORT", "INCIDENT")
    pipe = node("PIPE-1")
    graph = build_graph(
        [pipe, incident],
        spatial=[SpatialLink(incident["entity_id"], pipe["entity_id"], T.WITHIN_AFFECTED_AREA, 0)],
    )
    body = serialize(graph, incident["entity_id"])
    assert [n["reference"] for n in body["nodes"]] == ["INC-000001", "PIPE-1"]
    assert body["nodes"][0]["is_center"] is True
    assert body["edges"][0]["source"] == incident["entity_id"]
    assert body["summary"] == {
        "nodes": 2,
        "edges": 1,
        "by_relationship_type": {"WITHIN_AFFECTED_AREA": 1},
        "by_basis": {"SPATIAL": 1},
    }


# ---------------------------------------------------------------------------- configuration


def test_parse_and_validate_configuration() -> None:
    parsed = dependencies.parse(
        {
            "dependencies": [
                {"dependent": "A", "depends_on": "B", "dependency_type": "power_supply"},
                {
                    "dependent": "C",
                    "depends_on": "D",
                    "dependency_type": "ACCESS",
                    "basis": "confirmed",
                    "evidence": " Survey 12 ",
                },
            ]
        }
    )
    assert parsed == [
        Dependency("A", "B", "POWER_SUPPLY", B.ASSUMED),
        Dependency("C", "D", "ACCESS", B.CONFIRMED, evidence="Survey 12"),
    ]
    for bad in (
        [],
        {"dependencies": [{"dependent": "A", "depends_on": "A", "dependency_type": "X1"}]},
        {"dependencies": [{"dependent": "A", "dependency_type": "POWER"}]},
        {
            "dependencies": [
                {"dependent": "A", "depends_on": "B", "dependency_type": "P", "basis": "MAYBE"}
            ]
        },  # noqa: E501
        {
            "dependencies": [
                {
                    "dependent": "A",
                    "depends_on": "B",
                    "dependency_type": "POWER",
                    "basis": "SPATIAL",
                }
            ]
        },  # noqa: E501
    ):
        with pytest.raises(DependencyConfigError):
            dependencies.parse(bad)


def test_load_missing_file_means_no_dependencies(tmp_path: Path) -> None:
    assert dependencies.load(tmp_path) == []


def test_shipped_configuration_links_only_simulated_assets() -> None:
    configured = dependencies.load(DATA_DIR)
    assert configured, "the sample configuration should not be empty"
    simulated = json.loads(
        (DATA_DIR / "simulated" / "chennai_simulated_assets.geojson").read_text("utf-8")
    )
    codes = {f["properties"]["asset_code"] for f in simulated["features"]}
    for dependency in configured:
        assert {dependency.dependent, dependency.depends_on} <= codes
        basis = dependencies.effective_basis(dependency, sources.SIMULATED, sources.SIMULATED)
        assert basis is B.SIMULATED
