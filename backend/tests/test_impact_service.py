"""Potential-impact assembly without a database: the PostGIS queries are replaced by fixed
results, so this tests how impacts are derived from the graph. The spatial queries themselves
are tested against PostGIS in tests/integration/test_urban_state.py."""

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from app.gis import queries, sources
from app.gis.dependencies import Dependency
from app.models.enums import EntityType, RelationshipBasis, RoleCode
from app.services import dependency_graph, impact_service, incident_service, urban_state
from app.services.reliability import classify
from tests.auth_helpers import make_user

NOW = datetime.now(UTC)
INCIDENT_ID = uuid.uuid4()
WATER = {"id": uuid.uuid4(), "code": "WATER", "name": "Water Management"}
POWER = {"id": uuid.uuid4(), "code": "ELECTRICITY", "name": "Electricity"}


def record(code: str, kind: EntityType, source: str, department: dict, located: bool = True):
    return {
        "entity_id": uuid.uuid5(uuid.NAMESPACE_DNS, code),
        "entity_type": kind,
        "reference": code,
        "name": code,
        "category": "X",
        "department": department,
        "status": None,
        "is_active": True,
        "location": {"latitude": 13.08, "longitude": 80.28} if located else None,
        "data_source": source,
        "verification_status": "UNVERIFIED",
        "last_updated": NOW,
        "reliability": classify(data_source=source, updated_at=NOW, has_location=located).as_dict(),
    }


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    incident = record("INC-000001", EntityType.INCIDENT, sources.FIELD_REPORT, WATER)
    incident["entity_id"] = INCIDENT_ID
    transformer = record("TRF-1", EntityType.INFRASTRUCTURE_ASSET, "OFFICIAL:T", POWER)
    pump = record("PS-1", EntityType.INFRASTRUCTURE_ASSET, "OFFICIAL:T", WATER)
    assets = {a["reference"]: a for a in (transformer, pump)}
    state = {"incident": incident, "nearby": {transformer["entity_id"]: 8.0}, "places": True}

    monkeypatch.setattr(
        incident_service,
        "get_visible",
        lambda session, user, incident_id: SimpleNamespace(
            id=INCIDENT_ID, incident_number="INC-000001"
        ),
    )
    monkeypatch.setattr(
        dependency_graph, "load_center", lambda session, user, entity_id: (state["incident"], None)
    )
    monkeypatch.setattr(
        queries,
        "nearby_assets",
        lambda session, user, **kw: [
            {"id": i, "properties": {"distance_m": d}} for i, d in state["nearby"].items()
        ],
    )
    monkeypatch.setattr(dependency_graph, "_assets_in_area", lambda session, user, i: [])

    def records_for(session: Any, user: Any, kind: Any, where: Any, now: Any = None) -> list:
        # The graph asks by ID (nearby assets), then by asset code (dependency ends).
        text = str(where[0].compile(compile_kwargs={"literal_binds": True}))
        return [
            a
            for a in assets.values()
            if a["entity_id"].hex in text.replace("-", "") or a["reference"] in text
        ]

    monkeypatch.setattr(urban_state, "records_for", records_for)
    monkeypatch.setattr(
        queries,
        "nearby_places",
        lambda session, **kw: [
            {
                "id": uuid.uuid4(),
                "name": "General Hospital",
                "category": "HOSPITAL",
                "data_source": sources.OPENSTREETMAP,
                "source_ref": "node/1",
                "updated_at": NOW,
                "distance_m": 120.4,
            }
        ],
    )
    return state


def run(dependencies: list[Dependency]) -> dict[str, Any]:
    return impact_service.potential_impacts(
        None,  # type: ignore[arg-type]
        make_user(RoleCode.CENTRAL_ADMIN),
        INCIDENT_ID,
        radius_m=200,
        place_radius_m=500,
        dependencies=dependencies,
    )


def test_nearby_assets_places_and_dependents(world: dict[str, Any]) -> None:
    result = run(
        [Dependency("PS-1", "TRF-1", "POWER_SUPPLY", RelationshipBasis.CONFIRMED, "Map 3")]
    )
    assert [i["reference"] for i in result["nearby_infrastructure"]] == ["TRF-1"]
    assert result["nearby_infrastructure"][0]["distance_meters"] == 8.0
    assert result["nearby_infrastructure"][0]["department"]["code"] == "ELECTRICITY"
    [confirmed] = result["confirmed_dependencies"]
    assert confirmed["dependent_reference"] == "PS-1"
    assert confirmed["evidence"] == "Map 3"
    assert result["unconfirmed_dependencies"] == []

    by_type = {i["relationship_type"]: i for i in result["potentially_affected"]}
    assert set(by_type) == {
        "SPATIAL_PROXIMITY",
        "DEPENDS_ON_NEARBY_ASSET",
        "NEAR_IMPORTANT_PLACE",
    }
    dependent = by_type["DEPENDS_ON_NEARBY_ASSET"]
    assert dependent["reference"] == "PS-1"
    assert dependent["via_entity_id"] == uuid.uuid5(uuid.NAMESPACE_DNS, "TRF-1")
    assert dependent["relationship_basis"] == "CONFIRMED"
    place = by_type["NEAR_IMPORTANT_PLACE"]
    assert place["entity_type"] == "PLACE"
    assert place["reliability"]["status"] == "UNVERIFIED"
    for item in result["potentially_affected"]:
        assert item["incident_id"] == INCIDENT_ID
        assert item["explanation"]
    assert result["summary"]["by_department"] == {"ELECTRICITY": 1, "NONE": 1, "WATER": 1}
    assert "damaged or disrupted" in result["notes"][0]


def test_supplier_of_a_nearby_asset_is_not_affected(world: dict[str, Any]) -> None:
    # The pump is near; it depends on the transformer. The transformer is not affected.
    pump_id = uuid.uuid5(uuid.NAMESPACE_DNS, "PS-1")
    world["nearby"] = {pump_id: 15.0}
    result = run([Dependency("PS-1", "TRF-1", "POWER_SUPPLY", RelationshipBasis.ASSUMED)])
    refs = {(i["reference"], i["relationship_type"]) for i in result["potentially_affected"]}
    assert ("TRF-1", "DEPENDS_ON_NEARBY_ASSET") not in refs
    assert ("PS-1", "SPATIAL_PROXIMITY") in refs


def test_missing_location(world: dict[str, Any]) -> None:
    world["incident"] = {**world["incident"], "location": None}
    result = run([])
    assert result["location_available"] is False
    assert result["potentially_affected"] == []
    assert any("no GPS location" in note for note in result["notes"])
