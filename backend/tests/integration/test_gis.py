"""GIS against a real PostgreSQL + PostGIS database (Firebase mocked)."""

import json
import math
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.firebase import VerifiedToken
from app.core.config import Settings
from app.db.session import get_db
from app.gis import importer
from app.main import create_app
from app.models import AuditLog, Department, Incident, InfrastructureAsset, Role, User
from app.models.enums import DepartmentCode, RoleCode
from tests.auth_helpers import FakeTokenVerifier

pytestmark = pytest.mark.integration

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
LAT, LON = 13.08, 80.27


def meridian_m(lat_a: float, lat_b: float) -> float:
    """North-south distance on the WGS 84 spheroid (metres per degree at the mid-latitude)."""
    phi = math.radians((lat_a + lat_b) / 2)
    per_degree = 111_132.954 - 559.822 * math.cos(2 * phi) + 1.175 * math.cos(4 * phi)
    return abs(lat_b - lat_a) * per_degree


def asset(code: str, geometry: dict[str, Any], category: str = "WATER_ASSET", **props: Any) -> dict:
    return {
        "type": "Feature",
        "geometry": geometry,
        "properties": {"asset_code": code, "name": code, "category": category, **props},
    }


def collection(*features: dict[str, Any]) -> dict[str, Any]:
    return {"type": "FeatureCollection", "features": list(features)}


@pytest.fixture
def people(session: Session) -> dict[str, User]:
    departments = {d.code: d for d in session.scalars(select(Department))}
    roles = {r.code: r for r in session.scalars(select(Role))}
    specs = {
        "worker": ("WM-60001", RoleCode.FIELD_WORKER, DepartmentCode.WATER),
        "water_admin": ("WM-60002", RoleCode.DEPARTMENT_ADMIN, DepartmentCode.WATER),
        "power_admin": ("EL-60003", RoleCode.DEPARTMENT_ADMIN, DepartmentCode.ELECTRICITY),
        "central": ("CA-60004", RoleCode.CENTRAL_ADMIN, None),
    }
    users = {}
    for key, (employee_id, role, department) in specs.items():
        users[key] = User(
            employee_id=employee_id,
            full_name=key.title(),
            email=f"{key}.p6@city.gov.in",
            role=roles[role],
            department=departments[department] if department else None,
            firebase_uid=f"uid-{key}",
        )
        session.add(users[key])
    session.flush()
    return users


@pytest.fixture
def api(session: Session, db_settings: Settings, people: dict[str, User]) -> Iterator[TestClient]:
    app = create_app(db_settings)
    app.state.token_verifier = FakeTokenVerifier(
        {key: VerifiedToken(uid=f"uid-{key}", email=None, email_verified=False) for key in people}
    )
    app.dependency_overrides[get_db] = lambda: session
    with TestClient(app) as client:
        yield client


def call(api: TestClient, who: str, method: str, path: str, **kwargs: Any) -> Any:
    response = api.request(
        method, f"/api/v1/gis{path}", headers={"Authorization": f"Bearer {who}"}, **kwargs
    )
    return response


def import_via_api(api: TestClient, data: dict[str, Any], source: str) -> dict[str, Any]:
    response = call(
        api, "central", "POST", "/import/geojson", json={"data_source": source, "geojson": data}
    )
    assert response.status_code == 200, response.text
    return response.json()


def count_assets(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(InfrastructureAsset)) or 0


# ---------------------------------------------------------------------------- import


def test_import_simulated_dataset(
    api: TestClient, session: Session, people: dict[str, User]
) -> None:
    data = json.loads(
        (DATA_DIR / "simulated" / "chennai_simulated_assets.geojson").read_text("utf-8")
    )
    report = import_via_api(api, data, "simulated")
    assert report == {
        "data_source": "SIMULATED",
        "total": 38,
        "imported": 38,
        "updated": 0,
        "duplicates": 0,
        "rejected": 0,
        "errors": [],
    }
    stored = session.scalars(
        select(InfrastructureAsset).where(InfrastructureAsset.asset_code.like("SIM-%"))
    ).all()
    assert len(stored) == 38
    for row in stored:
        assert row.data_source == "SIMULATED"
        assert row.verification_status == "UNVERIFIED"
        assert row.data_reliability == "LOW"
        assert row.name.startswith("[SIMULATED] ")
        assert row.location is not None  # computed by PostGIS
    audit = session.scalars(
        select(AuditLog).where(AuditLog.action == "INFRASTRUCTURE_IMPORTED")
    ).all()[-1]
    assert audit.actor_id == people["central"].id
    assert audit.new_values["imported"] == 38  # type: ignore[index]


def test_repeated_import_inserts_no_duplicates(api: TestClient, session: Session) -> None:
    data = collection(
        asset("DUP-1", {"type": "Point", "coordinates": [LON, LAT]}),
        asset("DUP-2", {"type": "Point", "coordinates": [LON, LAT + 0.001]}),
        asset("DUP-1", {"type": "Point", "coordinates": [LON, LAT + 0.002]}),  # repeated in file
    )
    first = import_via_api(api, data, "OFFICIAL:TEST")
    assert (first["imported"], first["duplicates"]) == (2, 1)
    before = count_assets(session)
    second = import_via_api(api, data, "OFFICIAL:TEST")
    assert (second["imported"], second["duplicates"], second["rejected"]) == (0, 3, 0)
    assert count_assets(session) == before


def test_invalid_features_are_rejected_with_reasons(api: TestClient, session: Session) -> None:
    before = count_assets(session)
    bowtie = {
        "type": "Polygon",
        "coordinates": [
            [[LON, LAT], [LON + 0.01, LAT + 0.01], [LON + 0.01, LAT], [LON, LAT + 0.01], [LON, LAT]]
        ],
    }
    report = import_via_api(
        api,
        collection(
            asset("OK-1", {"type": "LineString", "coordinates": [[LON, LAT], [LON + 0.01, LAT]]}),
            asset("BAD-1", bowtie),
            asset("BAD-2", {"type": "Point", "coordinates": [LON, 95]}),
            asset("BAD-3", {"type": "Point", "coordinates": [LON, LAT]}, name=None),
        ),
        "OFFICIAL:TEST",
    )
    assert (report["imported"], report["rejected"]) == (1, 3)
    reasons = {error["ref"]: error["reason"] for error in report["errors"]}
    assert "Self-intersection" in reasons["BAD-1"]
    assert "Invalid geometry" in reasons["BAD-2"]
    assert "name" in reasons["BAD-3"]
    assert count_assets(session) == before + 1


# ---------------------------------------------------------- infrastructure + access


@pytest.fixture
def mixed_assets(session: Session) -> None:
    road = {"type": "LineString", "coordinates": [[LON, LAT], [LON + 0.005, LAT]]}
    importer.import_assets(
        session,
        collection(asset("OSM-W1", road, category="ROAD", attribution="© OpenStreetMap")),
        data_source="OPENSTREETMAP",
    )
    importer.import_assets(
        session,
        collection(
            asset("SIM-W-1", {"type": "Point", "coordinates": [LON, LAT]}),
            asset(
                "SIM-E-1",
                {"type": "Point", "coordinates": [LON + 0.001, LAT]},
                category="ELECTRICITY_ASSET",
            ),
            asset("SIM-FAR", {"type": "Point", "coordinates": [80.0, 12.5]}),
        ),
        data_source="SIMULATED",
    )


def _codes(features: list[dict[str, Any]]) -> set[str]:
    return {f["properties"]["asset_code"] for f in features}


def test_infrastructure_map_respects_visibility(api: TestClient, mixed_assets: None) -> None:
    mine = {"OSM-W1", "SIM-W-1", "SIM-E-1", "SIM-FAR"}

    def visible(who: str) -> set[str]:
        response = call(api, who, "GET", "/infrastructure", params={"limit": 2000})
        assert response.status_code == 200
        return _codes(response.json()["features"]) & mine

    assert visible("central") == mine
    assert visible("worker") == {"OSM-W1", "SIM-W-1", "SIM-FAR"}  # public + own dept
    assert visible("water_admin") == {"OSM-W1", "SIM-W-1", "SIM-FAR"}
    assert visible("power_admin") == {"OSM-W1", "SIM-E-1"}


def test_infrastructure_map_geojson_and_bbox(api: TestClient, mixed_assets: None) -> None:
    bbox = f"{LON - 0.01},{LAT - 0.01},{LON + 0.01},{LAT + 0.01}"
    body = call(api, "central", "GET", "/infrastructure", params={"bbox": bbox}).json()
    features = {f["properties"]["asset_code"]: f for f in body["features"]}
    assert {"OSM-W1", "SIM-W-1", "SIM-E-1"} <= set(features)
    assert "SIM-FAR" not in features
    assert body["type"] == "FeatureCollection"
    assert "OpenStreetMap" in body["attribution"]
    road = features["OSM-W1"]
    assert road["geometry"]["type"] == "LineString"
    assert road["properties"]["simulated"] is False
    assert road["properties"]["verification_status"] == "UNVERIFIED"
    sim = features["SIM-W-1"]
    assert sim["properties"]["simulated"] is True
    assert (sim["properties"]["latitude"], sim["properties"]["longitude"]) == (LAT, LON)
    filtered = call(
        api, "central", "GET", "/infrastructure", params={"bbox": bbox, "category": "ROAD"}
    ).json()
    assert {f["properties"]["category"] for f in filtered["features"]} == {"ROAD"}


# -------------------------------------------------------------------- nearby assets


@pytest.fixture
def ring_assets(session: Session) -> None:
    importer.import_assets(
        session,
        collection(
            asset("NEAR-100", {"type": "Point", "coordinates": [LON, LAT + 0.0009]}),
            asset(
                "NEAR-LINE-200",
                {
                    "type": "LineString",
                    "coordinates": [[LON - 0.01, LAT + 0.0018], [LON + 0.01, LAT + 0.0018]],
                },
                category="WATER_PIPELINE",
            ),
            asset("NEAR-1000", {"type": "Point", "coordinates": [LON, LAT + 0.009]}),
        ),
        data_source="OFFICIAL:TEST",
    )


def test_nearby_assets_distances_and_order(api: TestClient, ring_assets: None) -> None:
    params = {"latitude": LAT, "longitude": LON, "radius_m": 500}
    body = call(api, "worker", "GET", "/nearby-assets", params=params).json()
    found = [f for f in body["features"] if f["properties"]["asset_code"].startswith("NEAR-")]
    assert [f["properties"]["asset_code"] for f in found] == ["NEAR-100", "NEAR-LINE-200"]
    point, line = (f["properties"] for f in found)
    assert point["distance_m"] == pytest.approx(meridian_m(LAT, LAT + 0.0009), abs=0.5)
    assert line["distance_m"] == pytest.approx(meridian_m(LAT, LAT + 0.0018), abs=0.5)
    # A line's marker is its nearest point to the search position.
    assert (line["latitude"], line["longitude"]) == pytest.approx((LAT + 0.0018, LON), abs=1e-6)
    assert body["center"] == {"latitude": LAT, "longitude": LON}

    wide = call(api, "worker", "GET", "/nearby-assets", params={**params, "radius_m": 1200}).json()
    assert "NEAR-1000" in _codes(wide["features"])
    far = next(f for f in wide["features"] if f["properties"]["asset_code"] == "NEAR-1000")
    assert far["properties"]["distance_m"] == pytest.approx(meridian_m(LAT, LAT + 0.009), abs=0.5)
    assert 990 < far["properties"]["distance_m"] < 1000

    pipes = call(
        api, "worker", "GET", "/nearby-assets", params={**params, "category": "WATER_PIPELINE"}
    ).json()
    assert _codes(pipes["features"]) & {"NEAR-100", "NEAR-LINE-200"} == {"NEAR-LINE-200"}


def test_nearby_assets_hide_other_departments_records(api: TestClient, ring_assets: None) -> None:
    params = {"latitude": LAT, "longitude": LON, "radius_m": 1500}
    power = call(api, "power_admin", "GET", "/nearby-assets", params=params).json()
    assert not _codes(power["features"]) & {"NEAR-100", "NEAR-LINE-200", "NEAR-1000"}
    central = call(api, "central", "GET", "/nearby-assets", params=params).json()
    assert {"NEAR-100", "NEAR-LINE-200", "NEAR-1000"} <= _codes(central["features"])


# ------------------------------------------------------------------------ places


def test_nearby_places(api: TestClient, session: Session) -> None:
    def place(ref: str, category: str, north_deg: float) -> dict[str, Any]:
        return {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [LON, LAT + north_deg]},
            "properties": {
                "source_ref": ref,
                "name": f"{category.title()} {ref}",
                "category": category,
                "tags": {"addr:street": "Anna Salai"},
            },
        }

    data = collection(
        place("node/1", "HOSPITAL", 0.0027),  # ~300 m
        place("node/2", "SCHOOL", 0.0072),  # ~800 m
        place("node/3", "PARK", 0.027),  # ~3 km
    )
    first = importer.import_places(session, data)
    assert (first.imported, first.updated) == (3, 0)
    again = importer.import_places(session, data)
    assert (again.imported, again.updated) == (0, 3)

    params = {"latitude": LAT, "longitude": LON, "radius_m": 1000}
    body = call(api, "worker", "GET", "/nearby-places", params=params).json()
    ours = [item for item in body["items"] if item["source_ref"] in {"node/1", "node/2", "node/3"}]
    assert [item["source_ref"] for item in ours] == ["node/1", "node/2"]
    assert ours[0]["distance_m"] == pytest.approx(meridian_m(LAT, LAT + 0.0027), abs=0.5)
    assert ours[0]["address"] == "Anna Salai"
    assert "OpenStreetMap" in body["attribution"]

    schools = call(
        api, "worker", "GET", "/nearby-places", params={**params, "category": "SCHOOL"}
    ).json()
    assert {item["category"] for item in schools["items"]} == {"SCHOOL"}


# ---------------------------------------------------------------------- incidents


def test_incident_map_markers(api: TestClient, session: Session, people: dict[str, User]) -> None:
    def incident(reporter: User, department: str, lon: float) -> Incident:
        row = Incident(
            title=f"Leak {lon}",
            description="d",
            incident_type="WATER_PIPELINE_LEAKAGE",
            department_id=session.scalars(
                select(Department.id).where(Department.code == department)
            ).one(),
            reported_by=reporter.id,
            severity="HIGH",
            location=f"SRID=4326;POINT({lon} {LAT})",
        )
        session.add(row)
        return row

    water = incident(people["worker"], "WATER", LON)
    power = incident(people["power_admin"], "ELECTRICITY", LON + 0.002)
    far = incident(people["worker"], "WATER", 80.0)
    session.flush()
    ids = {str(water.id), str(power.id), str(far.id)}

    def markers(who: str, **params: Any) -> dict[str, dict[str, Any]]:
        response = call(api, who, "GET", "/incidents", params={"limit": 2000, **params})
        assert response.status_code == 200
        return {m["id"]: m for m in response.json()["items"] if m["id"] in ids}

    assert set(markers("central")) == ids
    assert set(markers("worker")) == {str(water.id), str(far.id)}
    assert set(markers("water_admin")) == {str(water.id), str(far.id)}
    assert set(markers("power_admin")) == {str(power.id)}

    bbox = f"{LON - 0.01},{LAT - 0.01},{LON + 0.01},{LAT + 0.01}"
    in_box = markers("central", bbox=bbox)
    assert set(in_box) == {str(water.id), str(power.id)}
    marker = in_box[str(water.id)]
    assert marker["incident_number"].startswith("INC-")
    assert marker["department"]["code"] == "WATER"
    assert (marker["severity"], marker["status"]) == ("HIGH", "REPORTED")
    assert (marker["latitude"], marker["longitude"]) == pytest.approx((LAT, LON))
