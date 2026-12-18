"""City Blueprint: dataset queries, the /blueprint API, and the location rules for reports.

Uses the real dataset in ../UrbanATC-CityBlueprint/data. Firebase and the database are
replaced, as in the other API tests; the database round trip is in
tests/integration/test_blueprint_incidents.py.
"""

import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.endpoints import incidents as incidents_endpoint
from app.auth.dependencies import get_current_user
from app.blueprint.dataset import CityBlueprint, load_blueprint
from app.core.config import Settings
from app.db.session import get_db
from app.main import create_app
from app.models.enums import DepartmentCode, IncidentStatus, RoleCode
from app.schemas.reports import IncidentSubmit
from app.services import incident_service, reports
from tests.auth_helpers import make_user
from tests.conftest import make_settings

# A point on Riverside Boulevard in the Central Business District, next to trunk main WP-0100.
INSIDE = {"latitude": 13.4380, "longitude": 81.2592}
# Open sea south-west of the city, and central Chennai (the old demo area).
OUTSIDE_SEA = {"latitude": 13.39, "longitude": 81.19}
CHENNAI = {"latitude": 13.0827, "longitude": 80.2707}


@pytest.fixture(scope="module")
def blueprint() -> CityBlueprint:
    return load_blueprint(make_settings().city_blueprint_dir)


def build_client(**overrides: object) -> tuple[FastAPI, TestClient]:
    app = create_app(make_settings(**overrides))
    app.dependency_overrides[get_current_user] = lambda: make_user(RoleCode.FIELD_WORKER)
    return app, TestClient(app)


@pytest.fixture
def api() -> TestClient:
    _, client = build_client()
    return client


def incident_body(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "title": "Burst main on Riverside Boulevard",
        "description": "Water gushing onto the carriageway.",
        "incident_type": "water-pipeline-burst",
        "department": "Water Management",
        "severity": "critical",
        **INSIDE,
    }
    body.update(overrides)
    return body


# ------------------------------------------------------------------------------ dataset


def test_default_folder_is_the_blueprint_project() -> None:
    assert make_settings().city_blueprint_dir == (
        Path(__file__).resolve().parents[2] / "UrbanATC-CityBlueprint" / "data"
    )


def test_dataset_loads_every_layer_once(blueprint: CityBlueprint) -> None:
    assert len(blueprint.layers) == 23
    assert len(blueprint.features) == sum(
        layer.info.feature_count for layer in blueprint.layers.values()
    )
    assert blueprint.crs == "EPSG:4326"
    assert load_blueprint(make_settings().city_blueprint_dir) is blueprint  # cached


def test_boundary(blueprint: CityBlueprint) -> None:
    assert blueprint.contains(INSIDE["longitude"], INSIDE["latitude"])
    assert not blueprint.contains(OUTSIDE_SEA["longitude"], OUTSIDE_SEA["latitude"])
    assert not blueprint.contains(CHENNAI["longitude"], CHENNAI["latitude"])
    # The city centre is inside; the south-west bbox corner is cut off by the chamfer.
    lon, lat = blueprint.city["center"]
    assert blueprint.contains(lon, lat)
    assert not blueprint.contains(blueprint.bbox[0] + 1e-5, blueprint.bbox[1] + 1e-5)


def test_locate(blueprint: CityBlueprint) -> None:
    where = blueprint.locate(INSIDE["longitude"], INSIDE["latitude"])
    assert where.inside and where.district_id == "DIST-CBD"
    assert where.nearest_road is not None and where.nearest_road.name == "Riverside Boulevard"
    assert where.nearest_road.distance_m is not None and where.nearest_road.distance_m < 10
    assert where.description == "Near Riverside Boulevard, Central Business District"
    outside = blueprint.locate(CHENNAI["longitude"], CHENNAI["latitude"])
    assert not outside.inside and outside.district_id is None and outside.nearest_road is None


def test_association_uses_department_layers(blueprint: CityBlueprint) -> None:
    water = blueprint.associate(INSIDE["longitude"], INSIDE["latitude"], "WATER")
    layers = {f.layer_id for f in water.features}
    assert "road-segments" in layers and "water-pipelines" in layers
    assert not layers & {"power-lines", "electricity-facilities"}
    assert all(f.distance_m is not None and f.distance_m <= 100 for f in water.features)
    ref = water.reference()
    assert ref["dataset_id"] == blueprint.dataset_id and ref["district_id"] == "DIST-CBD"
    assert {f["feature_id"] for f in ref["features"]} == set(water.feature_ids)


def test_reporter_selected_feature_comes_first(blueprint: CityBlueprint) -> None:
    result = blueprint.associate(
        INSIDE["longitude"], INSIDE["latitude"], "ELECTRICITY", selected_feature_id="WP-0100"
    )
    assert result.features[0].feature_id == "WP-0100"
    assert result.features[0].relation == "selected_by_reporter"


def test_linked_features_are_only_ids_stored_in_the_dataset(blueprint: CityBlueprint) -> None:
    links = blueprint.linked("WP-0100")
    assert links, "a pipe stores its end nodes"
    source = blueprint.features["WP-0100"].data["properties"]
    for link in links:
        prop = link.via.split(".", 1)[1]  # type: ignore[union-attr]
        stored = source[prop]
        assert link.feature_id == stored or link.feature_id in stored
        assert link.relation == "linked_by_id" and link.distance_m is None


def test_context_reports_proximity_and_places(blueprint: CityBlueprint) -> None:
    ctx = blueprint.context(INSIDE["longitude"], INSIDE["latitude"], department_code="WATER")
    assert set(ctx["infrastructure"]) == {"roads", "traffic", "water", "electricity", "waste"}
    for items in ctx["infrastructure"].values():
        assert all(i["relation"] == "within_radius" and i["distance_m"] <= 250 for i in items)
        distances = [i["distance_m"] for i in items]
        assert distances == sorted(distances)
    assert all(link["relation"] == "linked_by_id" for link in ctx["linked_features"])
    assert any(p["feature_type"] == "hospital" for p in ctx["places"])
    assert all(p["distance_m"] <= 1000 for p in ctx["places"])
    assert ctx["simulated"] is True


def test_search_groups_road_segments(blueprint: CityBlueprint) -> None:
    roads = [r for r in blueprint.search("riverside boulevard", limit=50) if r["road_id"]]
    assert len({r["road_id"] for r in roads}) == len(roads)
    hospital = blueprint.search("Navapura General Hospital")[0]
    assert hospital["feature_type"] == "hospital"
    assert blueprint.contains(hospital["longitude"], hospital["latitude"])
    assert blueprint.search("   ") == []


def test_compact_layer_keeps_drawing_properties(blueprint: CityBlueprint) -> None:
    compact = blueprint.layer_collection("water-pipelines", compact=True)
    assert compact is not None
    props = compact["features"][0]["properties"]
    assert {"id", "feature_type", "name"} <= set(props)
    assert "diameter_mm" not in props
    assert len(compact["features"]) == blueprint.layers["water-pipelines"].info.feature_count


def test_missing_folder_disables_the_blueprint(tmp_path: Path) -> None:
    from app.blueprint.dataset import BlueprintError

    with pytest.raises(BlueprintError):
        load_blueprint(tmp_path)


# ---------------------------------------------------------------------------------- API


def test_routes_need_a_signed_in_user() -> None:
    client = TestClient(create_app(make_settings()))
    assert client.get("/api/v1/blueprint").status_code in (401, 503)
    assert client.get("/api/v1/blueprint/layers/districts").status_code in (401, 503)


def test_city_summary(api: TestClient) -> None:
    body = api.get("/api/v1/blueprint").json()
    assert body["city_name"] == "Navapura" and body["crs"] == "EPSG:4326"
    assert len(body["layers"]) == 23 and len(body["districts"]) == 7
    assert body["simulated"] is True


def test_layer_download_and_revalidation(api: TestClient) -> None:
    first = api.get("/api/v1/blueprint/layers/road-segments")
    assert first.status_code == 200
    assert first.headers["content-type"].startswith("application/geo+json")
    data = first.json()
    assert data["type"] == "FeatureCollection" and len(data["features"]) == 547
    again = api.get(
        "/api/v1/blueprint/layers/road-segments", headers={"If-None-Match": first.headers["etag"]}
    )
    assert again.status_code == 304
    compact = api.get("/api/v1/blueprint/layers/road-segments", params={"compact": True})
    assert compact.headers["etag"] != first.headers["etag"]
    assert api.get("/api/v1/blueprint/layers/no-such-layer").status_code == 404


def test_locate_route(api: TestClient) -> None:
    inside = api.get("/api/v1/blueprint/locate", params=INSIDE).json()
    assert inside["inside_city"] is True and inside["district_id"] == "DIST-CBD"
    outside = api.get("/api/v1/blueprint/locate", params=CHENNAI).json()
    assert outside["inside_city"] is False
    assert (
        api.get("/api/v1/blueprint/locate", params={"latitude": 95, "longitude": 0}).status_code
        == 422
    )


def test_search_context_and_feature_routes(api: TestClient) -> None:
    items = api.get("/api/v1/blueprint/search", params={"q": "hospital"}).json()["items"]
    assert items and all("hospital" in i["name"].lower() for i in items)
    ctx = api.get("/api/v1/blueprint/context", params={**INSIDE, "department": "WATER"}).json()
    assert ctx["location"]["district_id"] == "DIST-CBD"
    feature = api.get("/api/v1/blueprint/features/WP-0100").json()
    assert feature["feature"]["properties"]["feature_type"] == "water_pipeline"
    assert feature["linked_features"]
    assert api.get("/api/v1/blueprint/features/NOPE-1").status_code == 404


def test_blueprint_routes_answer_503_without_the_dataset(tmp_path: Path) -> None:
    _, client = build_client(CITY_BLUEPRINT_DATA_DIR=tmp_path)
    response = client.get("/api/v1/blueprint")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "city_blueprint_unavailable"


# -------------------------------------------------------------- incident location rules


@pytest.fixture
def captured(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Replace the database write; record what the endpoint passed to the service."""
    calls: list[dict[str, Any]] = []

    def fake_submit(session: object, user: object, body: IncidentSubmit, **kwargs: Any) -> object:
        calls.append({"body": body, **kwargs})
        raise _StopError

    monkeypatch.setattr(incidents_endpoint.incident_service, "submit", fake_submit)
    return calls


class _StopError(Exception):
    """Ends the request after the service call (no database to load a response from)."""


def enforcing_client(**overrides: object) -> TestClient:
    app, _ = build_client(CITY_BLUEPRINT_ENFORCE_BOUNDARY=True, **overrides)
    app.dependency_overrides[get_db] = lambda: None
    return TestClient(app, raise_server_exceptions=False)


def test_location_outside_the_city_is_refused(captured: list[dict[str, Any]]) -> None:
    client = enforcing_client()
    for point in (OUTSIDE_SEA, CHENNAI):
        response = client.post("/api/v1/incidents", json=incident_body(**point))
        assert response.status_code == 422, response.text
        assert response.json()["error"]["code"] == "location_outside_city"
    assert captured == []


def test_location_inside_the_city_is_passed_with_the_blueprint(
    captured: list[dict[str, Any]],
) -> None:
    client = enforcing_client()
    client.post("/api/v1/incidents", json=incident_body(selected_feature_id="WP-0100"))
    assert len(captured) == 1
    assert isinstance(captured[0]["blueprint"], CityBlueprint)
    assert captured[0]["body"].selected_feature_id == "WP-0100"
    # The coordinates are the selected point, unchanged.
    assert (captured[0]["body"].latitude, captured[0]["body"].longitude) == (
        INSIDE["latitude"],
        INSIDE["longitude"],
    )


@pytest.mark.parametrize("feature_id", ["WP-9999", "HLT-HOS-01", "lowercase-id"])
def test_selected_feature_must_exist_and_be_near(
    captured: list[dict[str, Any]], feature_id: str
) -> None:
    response = enforcing_client().post(
        "/api/v1/incidents", json=incident_body(selected_feature_id=feature_id)
    )
    assert response.status_code == 422, response.text
    assert captured == []


def test_submissions_are_refused_when_the_blueprint_is_missing(
    captured: list[dict[str, Any]], tmp_path: Path
) -> None:
    response = enforcing_client(CITY_BLUEPRINT_DATA_DIR=tmp_path).post(
        "/api/v1/incidents", json=incident_body()
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "city_blueprint_unavailable"
    assert captured == []


def test_planned_work_point_outside_the_city_is_refused() -> None:
    response = enforcing_client().post(
        "/api/v1/planned-works",
        json={
            "title": "Valve replacement",
            "description": "Replace 300 mm gate valve.",
            "work_type": "water-valve-replacement",
            "department": "WATER",
            "location_description": "Anna Salai junction",
            "planned_start": "2027-01-10T09:00:00+05:30",
            "expected_duration": "4_8h",
            **CHENNAI,
        },
    )
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "location_outside_city"


def test_without_enforcement_old_locations_still_work(captured: list[dict[str, Any]]) -> None:
    app, client = build_client(CITY_BLUEPRINT_ENFORCE_BOUNDARY=False)
    app.dependency_overrides[get_db] = lambda: None
    TestClient(app, raise_server_exceptions=False).post(
        "/api/v1/incidents", json=incident_body(**CHENNAI)
    )
    assert captured[0]["blueprint"] is None


# ------------------------------------------------------------- what the service stores


class FakeSession:
    def __init__(self) -> None:
        self.added: list[Any] = []

    def add(self, obj: Any) -> None:
        self.added.append(obj)

    def flush(self) -> None:
        for obj in self.added:
            if getattr(obj, "id", None) is None:
                obj.id = uuid.uuid4()
            if getattr(obj, "incident_number", None) is None:
                obj.incident_number = "INC-000001"

    def commit(self) -> None:
        pass


def submit_with(
    monkeypatch: pytest.MonkeyPatch, blueprint: CityBlueprint | None, **body: object
) -> Any:
    session = FakeSession()
    department = SimpleNamespace(id=uuid.uuid4(), code=DepartmentCode.WATER)
    monkeypatch.setattr(reports, "resolve_department", lambda *a: department)
    monkeypatch.setattr(reports, "audit", lambda *a, **k: None)
    monkeypatch.setattr(incident_service, "_load", lambda s, incident_id: session.added[0])
    data = IncidentSubmit.model_validate(incident_body(**body))
    return incident_service.submit(
        session,  # type: ignore[arg-type]
        make_user(RoleCode.FIELD_WORKER),
        data,
        blueprint=blueprint,
    )


def test_service_stores_the_city_association(
    monkeypatch: pytest.MonkeyPatch, blueprint: CityBlueprint
) -> None:
    incident = submit_with(monkeypatch, blueprint, selected_feature_id="WP-0100")
    assert incident.location_source == "CITY_BLUEPRINT"
    assert incident.city_district_id == "DIST-CBD"
    assert incident.city_feature_ids[0] == "WP-0100"
    assert "RD-0122" in incident.city_feature_ids
    assert incident.city_reference["dataset_version"] == blueprint.dataset_version
    assert incident.location_description == "Near Riverside Boulevard, Central Business District"
    assert incident.status is IncidentStatus.REPORTED


def test_service_keeps_the_reporters_description(
    monkeypatch: pytest.MonkeyPatch, blueprint: CityBlueprint
) -> None:
    incident = submit_with(monkeypatch, blueprint, location_description="Outside bank ATM")
    assert incident.location_description == "Outside bank ATM"


def test_service_without_blueprint_marks_gps(monkeypatch: pytest.MonkeyPatch) -> None:
    incident = submit_with(monkeypatch, None, **CHENNAI)
    assert incident.location_source == "GPS"
    assert incident.city_district_id is None and incident.city_reference is None


def test_settings_default_enforces_the_boundary() -> None:
    assert Settings(_env_file=None).CITY_BLUEPRINT_ENFORCE_BOUNDARY is True  # type: ignore[call-arg]
