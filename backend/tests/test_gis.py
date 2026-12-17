"""GIS without a database: GeoJSON validation, OSM conversion, simulated data, the shipped
data files, query construction, endpoint gates. Spatial results are in
tests/integration/test_gis.py (PostgreSQL + PostGIS)."""

import json
import math
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql

from app.auth.dependencies import get_current_user
from app.db.session import get_db
from app.gis import overpass, queries, simulated, sources
from app.gis.geojson import (
    FeatureRejectedError,
    GeoJSONError,
    feature_list,
    parse_asset,
    parse_place,
)
from app.models.enums import AssetCategory, DataReliability, DepartmentCode, RoleCode
from tests.auth_helpers import make_user

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
CHENNAI = overpass.BBox(80.22, 13.03, 80.29, 13.09)


def feature(geometry: dict[str, Any], **properties: Any) -> dict[str, Any]:
    base = {"asset_code": "A-1", "name": "Main", "category": "WATER_PIPELINE"}
    return {"type": "Feature", "geometry": geometry, "properties": {**base, **properties}}


POINT = {"type": "Point", "coordinates": [80.27, 13.08]}
LINE = {"type": "LineString", "coordinates": [[80.27, 13.08], [80.28, 13.08]]}
SQUARE = {
    "type": "Polygon",
    "coordinates": [
        [[80.27, 13.08], [80.28, 13.08], [80.28, 13.09], [80.27, 13.09], [80.27, 13.08]]
    ],
}


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (
        math.sin((p2 - p1) / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    )
    return 2 * 6_371_008.8 * math.asin(math.sqrt(a))


# ------------------------------------------------------------------ GeoJSON validation


@pytest.mark.parametrize("geometry", [POINT, LINE, SQUARE])
def test_point_line_polygon_accepted(geometry: dict[str, Any]) -> None:
    draft = parse_asset(feature(geometry), data_source="OFFICIAL:CMWSSB")
    assert draft.geometry["type"] == geometry["type"]
    assert draft.department is DepartmentCode.WATER
    assert draft.data_reliability is DataReliability.UNKNOWN


@pytest.mark.parametrize(
    ("geometry", "reason"),
    [
        (
            {  # bow-tie: self-intersecting
                "type": "Polygon",
                "coordinates": [
                    [[80.27, 13.08], [80.28, 13.09], [80.28, 13.08], [80.27, 13.09], [80.27, 13.08]]
                ],
            },
            "Self-intersection",
        ),
        ({"type": "Point", "coordinates": [80.27, 91.0]}, "Invalid geometry"),
        ({"type": "Point", "coordinates": [181.0, 13.0]}, "Invalid geometry"),
        ({"type": "LineString", "coordinates": [[80.27, 13.08]]}, "Invalid geometry"),
        (
            {
                "type": "Polygon",
                "coordinates": [[[80.27, 13.08], [80.28, 13.08], [80.28, 13.09], [80.3, 13.1]]],
            },
            "first position",
        ),
        ({"type": "GeometryCollection", "geometries": []}, "Invalid geometry"),
        (None, "Missing geometry"),
    ],
)
def test_invalid_geometry_rejected(geometry: object, reason: str) -> None:
    with pytest.raises(FeatureRejectedError, match=reason):
        parse_asset(feature(geometry), data_source="SIMULATED")  # type: ignore[arg-type]


def test_altitude_is_dropped() -> None:
    draft = parse_asset(
        feature({"type": "Point", "coordinates": [80.27, 13.08, 12.5]}), data_source="X1"
    )
    assert draft.geometry["coordinates"] == (80.27, 13.08)


@pytest.mark.parametrize(
    ("properties", "reason"),
    [
        ({"asset_code": None}, "asset_code"),
        ({"name": "  "}, "name"),
        ({"category": None}, "category"),
        ({"category": "SEWER"}, "must be one of"),
        ({"department": "PARKS"}, "must be one of"),
        ({"asset_code": "X" * 65}, "longer than 64"),
    ],
)
def test_required_fields(properties: dict[str, Any], reason: str) -> None:
    with pytest.raises(FeatureRejectedError, match=reason):
        parse_asset(feature(POINT, **properties), data_source="X1")


def test_file_level_checks() -> None:
    with pytest.raises(GeoJSONError, match="FeatureCollection"):
        feature_list({"type": "Feature"})
    with pytest.raises(GeoJSONError, match="EPSG:4326"):
        feature_list(
            {
                "type": "FeatureCollection",
                "crs": {"type": "name", "properties": {"name": "EPSG:3857"}},
                "features": [],
            }
        )
    crs84 = {"type": "name", "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}}
    assert feature_list({"type": "FeatureCollection", "crs": crs84, "features": []}) == []


def test_import_never_takes_verification_or_source_from_the_file() -> None:
    draft = parse_asset(
        feature(POINT, verification_status="VERIFIED", data_source="GOVT", diameter_mm=300),
        data_source="OFFICIAL:CMWSSB",
    )
    assert "verification_status" not in draft.properties
    assert "data_source" not in draft.properties
    assert draft.properties == {"diameter_mm": 300}


def test_simulated_data_is_always_labelled() -> None:
    draft = parse_asset(feature(POINT, data_reliability="HIGH"), data_source="SIMULATED")
    assert draft.name == "[SIMULATED] Main"
    assert draft.properties["simulated"] is True
    assert "Not real" in draft.properties["disclaimer"]
    assert draft.data_reliability is DataReliability.LOW
    with pytest.raises(FeatureRejectedError, match="SIMULATED"):
        parse_asset(feature(POINT, simulated=True), data_source="OFFICIAL:CMWSSB")


def test_source_names() -> None:
    assert sources.normalize_source(" official:cmwssb ") == "OFFICIAL:CMWSSB"
    for bad in ("", "x", "has space", "1ABC", "A" * 51):
        with pytest.raises(ValueError):
            sources.normalize_source(bad)


def test_places_must_be_points() -> None:
    place = {
        "type": "Feature",
        "geometry": POINT,
        "properties": {"source_ref": "node/1", "name": "GH", "category": "hospital"},
    }
    assert parse_place(place).category == "HOSPITAL"
    with pytest.raises(FeatureRejectedError, match="Point"):
        parse_place({**place, "geometry": LINE})


# ----------------------------------------------------------------- OSM conversion

RAW_ROADS = {
    "elements": [
        {"type": "node", "id": 1, "lat": 13.080, "lon": 80.270},
        {"type": "node", "id": 2, "lat": 13.080, "lon": 80.275},
        {"type": "node", "id": 3, "lat": 13.080, "lon": 80.280},
        {"type": "node", "id": 4, "lat": 13.075, "lon": 80.275},
        {"type": "node", "id": 5, "lat": 13.085, "lon": 80.275},
        # Anna Salai in two ways meeting at node 2, crossed there by Cathedral Road.
        {
            "type": "way",
            "id": 10,
            "nodes": [1, 2],
            "tags": {"highway": "primary", "name": "Anna Salai"},
        },
        {
            "type": "way",
            "id": 11,
            "nodes": [2, 3],
            "tags": {"highway": "primary", "name": "Anna Salai"},
        },
        {
            "type": "way",
            "id": 12,
            "nodes": [4, 2, 5],
            "tags": {"highway": "secondary", "name": "Cathedral Road"},
        },
        # Same road split in two (node 3 shared): not a junction.
        {"type": "way", "id": 13, "nodes": [3, 99], "tags": {"highway": "tertiary"}},
    ]
}


def test_roads_and_junctions() -> None:
    roads, junctions = overpass.roads_to_geojson(RAW_ROADS)
    codes = {f["properties"]["asset_code"] for f in roads["features"]}
    assert codes == {"OSM-W10", "OSM-W11", "OSM-W12"}  # way 13 has one known node: skipped
    assert all(f["geometry"]["type"] == "LineString" for f in roads["features"])
    (junction,) = junctions["features"]
    assert junction["properties"]["asset_code"] == "OSM-N2"
    assert junction["properties"]["roads"] == ["Anna Salai", "Cathedral Road"]
    assert junction["geometry"] == {"type": "Point", "coordinates": [80.275, 13.08]}
    assert "OpenStreetMap" in junction["properties"]["attribution"]


def test_places_conversion() -> None:
    raw = {
        "elements": [
            {
                "type": "node",
                "id": 1,
                "lat": 13.05,
                "lon": 80.25,
                "tags": {"amenity": "hospital", "name": "GH"},
            },
            {
                "type": "way",
                "id": 2,
                "center": {"lat": 13.06, "lon": 80.26},
                "tags": {"leisure": "park"},
            },
            {
                "type": "way",
                "id": 3,
                "center": {"lat": 13.06, "lon": 80.26},
                "tags": {"amenity": "university", "name": "IIT"},
            },
            {"type": "node", "id": 4, "lat": 13.05, "lon": 80.25, "tags": {"amenity": "cafe"}},
        ]
    }
    features = overpass.places_to_geojson(raw)["features"]
    assert [(f["properties"]["source_ref"], f["properties"]["category"]) for f in features] == [
        ("node/1", "HOSPITAL"),
        ("way/2", "PARK"),
        ("way/3", "COLLEGE"),
    ]
    assert features[1]["properties"]["name"] == "Unnamed park"


def test_utilities_conversion() -> None:
    square = [
        {"lat": 13.08, "lon": 80.27},
        {"lat": 13.08, "lon": 80.271},
        {"lat": 13.081, "lon": 80.271},
        {"lat": 13.08, "lon": 80.27},
    ]
    raw = {
        "elements": [
            {"type": "way", "id": 1, "geometry": square, "tags": {"power": "substation"}},
            {
                "type": "way",
                "id": 2,
                "geometry": square[:2],
                "tags": {"power": "line", "voltage": "110000"},
            },
            {
                "type": "node",
                "id": 3,
                "lat": 13.08,
                "lon": 80.27,
                "tags": {"man_made": "water_tower"},
            },
            {"type": "way", "id": 4, "geometry": square, "tags": {"waterway": "drain"}},
        ]
    }
    features = {
        f["properties"]["asset_code"]: f for f in overpass.utilities_to_geojson(raw)["features"]
    }
    assert features["OSM-W1"]["geometry"]["type"] == "Polygon"
    assert features["OSM-W1"]["properties"]["category"] == "ELECTRICITY_ASSET"
    assert features["OSM-W2"]["properties"]["category"] == "ELECTRICITY_LINE"
    assert features["OSM-W2"]["properties"]["osm_tags"]["voltage"] == "110000"
    assert features["OSM-N3"]["properties"]["category"] == "WATER_ASSET"
    # A closed drain stays a line.
    assert features["OSM-W4"]["geometry"]["type"] == "LineString"


def test_overpass_query_and_bbox() -> None:
    query = overpass.build_query("roads", CHENNAI)
    assert "(13.03,80.22,13.09,80.29)" in query  # Overpass order: south,west,north,east
    assert query.startswith("[out:json][timeout:")
    assert overpass.BBox.parse("80.22,13.03,80.29,13.09") == CHENNAI
    for bad in ("1,2,3", "a,b,c,d", "80.3,13,80.2,13.1", "80,13,81,14"):
        with pytest.raises(ValueError):
            overpass.BBox.parse(bad, max_span_deg=0.5)


def test_fetch_uses_cache_and_retries(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(overpass, "RETRY_WAITS_S", (0, 0))
    calls: list[httpx.Request] = []
    replies = iter([httpx.Response(504), httpx.Response(200, json={"elements": []})])

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return next(replies)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    data = overpass.fetch_layer("places", CHENNAI, tmp_path, url="https://x/api", client=client)
    assert data == {"elements": []}
    assert len(calls) == 2
    assert calls[0].headers["user-agent"].startswith("UrbanATC-prototype")
    # Second call: served from the cache, no request.
    overpass.fetch_layer("places", CHENNAI, tmp_path, url="https://x/api", client=client)
    assert len(calls) == 2
    assert (tmp_path / "raw" / "places.json").exists()


# ----------------------------------------------------------------- simulated data


def test_simulated_generator_is_labelled_deterministic_and_valid() -> None:
    first, second = simulated.generate(CHENNAI, seed=7), simulated.generate(CHENNAI, seed=7)
    assert first == second
    assert first["metadata"]["data_source"] == "SIMULATED"
    categories = set()
    for item in first["features"]:
        props = item["properties"]
        assert props["name"].startswith("[SIMULATED] ")
        assert props["simulated"] is True
        assert props["asset_code"].startswith("SIM-")
        draft = parse_asset(item, data_source="SIMULATED")
        categories.add(draft.category)
        lons, lats = zip(*_positions(draft.geometry["coordinates"]), strict=True)
        assert CHENNAI.min_lon <= min(lons) and max(lons) <= CHENNAI.max_lon
        assert CHENNAI.min_lat <= min(lats) and max(lats) <= CHENNAI.max_lat
    assert AssetCategory.ELECTRICITY_LINE not in categories  # no invented power network
    assert {AssetCategory.WATER_PIPELINE, AssetCategory.WASTE_FACILITY} <= categories


def _positions(coords: Any) -> list[tuple[float, float]]:
    if coords and isinstance(coords[0], int | float):
        return [tuple(coords)]  # type: ignore[list-item]
    return [p for c in coords for p in _positions(c)]


# ------------------------------------------------------------- shipped data files


@pytest.mark.parametrize("layer", ["roads", "intersections", "utilities"])
def test_shipped_osm_layers_are_valid(layer: str) -> None:
    data = json.loads(
        (DATA_DIR / "osm" / "chennai-central" / f"{layer}.geojson").read_text("utf-8")
    )
    features = feature_list(data)
    assert features
    for item in features:
        draft = parse_asset(item, data_source="OPENSTREETMAP")
        assert draft.properties["attribution"] == sources.OSM_ATTRIBUTION
        assert draft.asset_code.startswith("OSM-")


def test_shipped_places_and_simulated_files_are_valid() -> None:
    places = json.loads(
        (DATA_DIR / "osm" / "chennai-central" / "places.geojson").read_text("utf-8")
    )
    assert {parse_place(f).category for f in feature_list(places)} >= {"SCHOOL", "HOSPITAL", "PARK"}
    sim = json.loads(
        (DATA_DIR / "simulated" / "chennai_simulated_assets.geojson").read_text("utf-8")
    )
    assert all(f["properties"]["name"].startswith("[SIMULATED]") for f in feature_list(sim))


# ------------------------------------------------------------------- query building


def test_search_box_contains_the_circle() -> None:
    for latitude in (0.0, 13.08, 60.0):
        box = queries.search_box(latitude, 80.27, 1000)
        assert haversine_m(latitude, 80.27, box.max_lat, 80.27) > 1000
        assert haversine_m(latitude, 80.27, latitude, box.max_lon) > 1000


class _Capture:
    """Stands in for a Session: records statements instead of running them."""

    def __init__(self) -> None:
        self.sql: list[str] = []

    def _record(self, statement: Any) -> None:
        self.sql.append(str(statement.compile(dialect=postgresql.dialect())))

    def execute(self, statement: Any) -> list[Any]:
        self._record(statement)
        return []

    def scalar(self, statement: Any) -> int:
        self._record(statement)
        return 0


def test_nearby_assets_sql_uses_index_and_geography() -> None:
    capture = _Capture()
    queries.nearby_assets(
        capture,  # type: ignore[arg-type]
        make_user(RoleCode.FIELD_WORKER),
        latitude=13.08,
        longitude=80.27,
        radius_m=500,
        categories=[AssetCategory.WATER_PIPELINE],
    )
    (sql,) = capture.sql
    assert "infrastructure_assets.geometry && ST_MakeEnvelope" in sql
    assert "ST_DWithin(CAST(infrastructure_assets.geometry AS geography(GEOMETRY,4326))" in sql
    assert "ORDER BY ST_Distance" in sql
    # Field worker: public sources or own department only.
    assert "infrastructure_assets.data_source IN" in sql
    assert "infrastructure_assets.department_id =" in sql


def test_central_admin_infrastructure_has_no_visibility_filter() -> None:
    capture = _Capture()
    queries.infrastructure_features(
        capture,  # type: ignore[arg-type]
        make_user(RoleCode.CENTRAL_ADMIN),
        bbox=CHENNAI,
    )
    assert all("data_source IN" not in sql for sql in capture.sql)
    assert "ST_Intersects" in capture.sql[1]


def test_incident_markers_use_incident_scope() -> None:
    capture = _Capture()
    worker = make_user(RoleCode.FIELD_WORKER)
    queries.incident_markers(capture, worker, bbox=CHENNAI)  # type: ignore[arg-type]
    assert "incidents.reported_by =" in capture.sql[1]
    assert "incidents.location && ST_MakeEnvelope" in capture.sql[1]


# ------------------------------------------------------------------ endpoint gates

GIS_ROUTES = [
    ("GET", "/api/v1/gis/infrastructure"),
    ("GET", "/api/v1/gis/nearby-assets?latitude=13.08&longitude=80.27"),
    ("GET", "/api/v1/gis/nearby-places?latitude=13.08&longitude=80.27"),
    ("GET", "/api/v1/gis/incidents"),
    ("POST", "/api/v1/gis/import/geojson"),
]


@pytest.mark.parametrize(("method", "path"), GIS_ROUTES)
def test_gis_routes_require_a_token(client: TestClient, method: str, path: str) -> None:
    assert client.request(method, path, json={}).status_code == 401


def _as(app: FastAPI, role: RoleCode) -> TestClient:
    user = make_user(role)
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = lambda: None
    return TestClient(app)


IMPORT_BODY = {"data_source": "SIMULATED", "geojson": {"type": "FeatureCollection", "features": []}}


@pytest.mark.parametrize("role", [RoleCode.FIELD_WORKER, RoleCode.DEPARTMENT_ADMIN])
def test_only_central_admins_import(app: FastAPI, role: RoleCode) -> None:
    response = _as(app, role).post("/api/v1/gis/import/geojson", json=IMPORT_BODY)
    assert response.status_code == 403


def test_import_rejects_bad_files_before_touching_the_database(app: FastAPI) -> None:
    client = _as(app, RoleCode.CENTRAL_ADMIN)
    response = client.post(
        "/api/v1/gis/import/geojson", json={**IMPORT_BODY, "geojson": {"type": "Feature"}}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_geojson"
    response = client.post("/api/v1/gis/import/geojson", json={**IMPORT_BODY, "data_source": "x y"})
    assert response.status_code == 422


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/gis/nearby-assets?latitude=91&longitude=80.27",
        "/api/v1/gis/nearby-assets?latitude=13&longitude=80.27&radius_m=5001",
        "/api/v1/gis/nearby-assets?latitude=13&longitude=80.27&radius_m=0",
        "/api/v1/gis/nearby-places?latitude=13&longitude=80.27&category=SHOP",
        "/api/v1/gis/infrastructure?bbox=80,13,82,14",
        "/api/v1/gis/incidents?bbox=nonsense",
    ],
)
def test_invalid_parameters_are_422(app: FastAPI, path: str) -> None:
    assert _as(app, RoleCode.CENTRAL_ADMIN).get(path).status_code == 422
