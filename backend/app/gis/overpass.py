"""OpenStreetMap download through the Overpass API, cached on disk, converted to GeoJSON.

Usage policy (https://wiki.openstreetmap.org/wiki/Overpass_API#Public_Overpass_API_instances):
three queries per area, an identifying User-Agent, a server-side timeout, and a local cache so
the same area is never downloaded twice unless asked (`refresh=True`).

OSM is public map data: roads, places and the infrastructure mappers have tagged (substations,
transmission lines, water towers, waste facilities). It is NOT a utility register: it has no
complete water pipeline or electricity distribution network.
"""

import json
import time
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from app.gis import sources
from app.models.enums import AssetCategory, DepartmentCode, PlaceCategory

USER_AGENT = "UrbanATC-prototype/1.0 (hackathon prototype; low-volume cached queries)"
DEFAULT_TIMEOUT_S = 180
# Busy servers answer 429 or 5xx: wait and try again, a few times at most.
RETRY_STATUS = {429, 502, 503, 504}
RETRY_WAITS_S = (30, 90)

ROAD_CLASSES = "motorway|trunk|primary|secondary|tertiary"

QUERIES = {
    "roads": f"""
way["highway"~"^({ROAD_CLASSES})(_link)?$"]({{bbox}});
out body;
>;
out skel qt;""",
    "places": """
(
  nwr["amenity"~"^(school|college|university|hospital|townhall|police|fire_station|post_office|library|courthouse|community_centre)$"]({bbox});
  nwr["leisure"="park"]({bbox});
  nwr["tourism"="hotel"]({bbox});
);
out center tags;""",
    "utilities": """
(
  nwr["power"~"^(substation|transformer|plant|line|minor_line|cable)$"]({bbox});
  nwr["man_made"~"^(water_tower|water_works|wastewater_plant|reservoir_covered|pumping_station)$"]({bbox});
  nwr["amenity"~"^(recycling|waste_transfer_station|waste_disposal)$"]({bbox});
  nwr["landuse"="landfill"]({bbox});
  way["waterway"="drain"]({bbox});
);
out geom tags;""",
}


@dataclass(frozen=True)
class BBox:
    """GeoJSON order: min_lon, min_lat, max_lon, max_lat (EPSG:4326)."""

    min_lon: float
    min_lat: float
    max_lon: float
    max_lat: float

    @classmethod
    def parse(cls, text: str, *, max_span_deg: float | None = None) -> "BBox":
        try:
            values = [float(part) for part in text.split(",")]
        except ValueError:
            raise ValueError("bbox must be four numbers: min_lon,min_lat,max_lon,max_lat") from None
        if len(values) != 4:
            raise ValueError("bbox must be four numbers: min_lon,min_lat,max_lon,max_lat")
        box = cls(*values)
        if not (
            -180 <= box.min_lon < box.max_lon <= 180 and -90 <= box.min_lat < box.max_lat <= 90
        ):
            raise ValueError("bbox is out of range, or min is not below max.")
        if max_span_deg is not None and (
            box.max_lon - box.min_lon > max_span_deg or box.max_lat - box.min_lat > max_span_deg
        ):
            raise ValueError(f"bbox may span at most {max_span_deg} degrees.")
        return box

    def overpass(self) -> str:
        return f"{self.min_lat},{self.min_lon},{self.max_lat},{self.max_lon}"

    def as_list(self) -> list[float]:
        return [self.min_lon, self.min_lat, self.max_lon, self.max_lat]


def build_query(layer: str, bbox: BBox, timeout_s: int = DEFAULT_TIMEOUT_S) -> str:
    return f"[out:json][timeout:{timeout_s}];" + QUERIES[layer].format(bbox=bbox.overpass())


def fetch_layer(
    layer: str,
    bbox: BBox,
    cache_dir: Path,
    *,
    url: str,
    refresh: bool = False,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """The raw Overpass JSON for one layer: from the cache, or downloaded once and cached."""
    cache = cache_dir / "raw" / f"{layer}.json"
    if cache.exists() and not refresh:
        return json.loads(cache.read_text(encoding="utf-8"))
    query = build_query(layer, bbox)
    own_client = client is None
    client = client or httpx.Client(timeout=DEFAULT_TIMEOUT_S + 30)
    try:
        for wait in (*RETRY_WAITS_S, None):
            response = client.post(url, data={"data": query}, headers={"User-Agent": USER_AGENT})
            if response.status_code not in RETRY_STATUS or wait is None:
                break
            time.sleep(wait)
        response.raise_for_status()
        data = response.json()
    finally:
        if own_client:
            client.close()
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(data), encoding="utf-8")
    return data


# ------------------------------------------------------------------------- conversion


def _feature(geometry: dict[str, Any], properties: dict[str, Any]) -> dict[str, Any]:
    return {"type": "Feature", "geometry": geometry, "properties": properties}


def _collection(features: Iterable[dict[str, Any]], **meta: Any) -> dict[str, Any]:
    return {"type": "FeatureCollection", **meta, "features": list(features)}


def _osm_props(element: dict[str, Any]) -> dict[str, Any]:
    return {
        "osm_type": element["type"],
        "osm_id": element["id"],
        "osm_tags": element.get("tags", {}),
        "attribution": sources.OSM_ATTRIBUTION,
    }


def _code(element: dict[str, Any]) -> str:
    return f"OSM-{element['type'][0].upper()}{element['id']}"


def _road_label(tags: dict[str, Any]) -> str | None:
    return tags.get("name:en") or tags.get("name") or tags.get("ref")


def roads_to_geojson(raw: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Major road segments (LineString) and the junctions between different roads (Point)."""
    elements = raw.get("elements", [])
    nodes = {e["id"]: (e["lon"], e["lat"]) for e in elements if e["type"] == "node" and "lat" in e}
    roads, node_roads = [], defaultdict(set)
    for way in (e for e in elements if e["type"] == "way" and "highway" in e.get("tags", {})):
        coords = [list(nodes[n]) for n in way.get("nodes", []) if n in nodes]
        if len(coords) < 2:
            continue
        tags = way["tags"]
        label = _road_label(tags)
        roads.append(
            _feature(
                {"type": "LineString", "coordinates": coords},
                {
                    "asset_code": _code(way),
                    "name": label or f"Unnamed {tags['highway'].replace('_', ' ')} road",
                    "category": AssetCategory.ROAD.value,
                    "department": DepartmentCode.ROADS_TRAFFIC.value,
                    "feature": "road_segment",
                    "highway": tags["highway"],
                    **_osm_props(way),
                },
            )
        )
        # Ways of the same named road meet end to end; only different roads make a junction.
        identity = label or f"way/{way['id']}"
        for node_id in way.get("nodes", []):
            node_roads[node_id].add(identity)

    junctions = []
    for node_id, names in node_roads.items():
        if len(names) < 2 or node_id not in nodes:
            continue
        named = sorted(n for n in names if not n.startswith("way/"))
        label = " / ".join(named[:3]) if named else "unnamed roads"
        junctions.append(
            _feature(
                {"type": "Point", "coordinates": list(nodes[node_id])},
                {
                    "asset_code": f"OSM-N{node_id}",
                    "name": f"Junction: {label}"[:200],
                    "category": AssetCategory.ROAD.value,
                    "department": DepartmentCode.ROADS_TRAFFIC.value,
                    "feature": "intersection",
                    "roads": named,
                    "road_count": len(names),
                    "osm_type": "node",
                    "osm_id": node_id,
                    "attribution": sources.OSM_ATTRIBUTION,
                },
            )
        )
    return _collection(roads), _collection(junctions)


_PUBLIC_FACILITIES = {
    "townhall",
    "police",
    "fire_station",
    "post_office",
    "library",
    "courthouse",
    "community_centre",
}


def place_category(tags: dict[str, Any]) -> PlaceCategory | None:
    amenity = tags.get("amenity")
    if amenity == "school":
        return PlaceCategory.SCHOOL
    if amenity in ("college", "university"):
        return PlaceCategory.COLLEGE
    if amenity == "hospital":
        return PlaceCategory.HOSPITAL
    if amenity in _PUBLIC_FACILITIES:
        return PlaceCategory.PUBLIC_FACILITY
    if tags.get("leisure") == "park":
        return PlaceCategory.PARK
    if tags.get("tourism") == "hotel":
        return PlaceCategory.HOTEL
    return None


def _point_of(element: dict[str, Any]) -> list[float] | None:
    if "lat" in element:
        return [element["lon"], element["lat"]]
    if "center" in element:
        return [element["center"]["lon"], element["center"]["lat"]]
    bounds = element.get("bounds")
    if bounds:
        return [
            (bounds["minlon"] + bounds["maxlon"]) / 2,
            (bounds["minlat"] + bounds["maxlat"]) / 2,
        ]
    return None


def places_to_geojson(raw: dict[str, Any]) -> dict[str, Any]:
    features = []
    for element in raw.get("elements", []):
        tags = element.get("tags", {})
        category = place_category(tags)
        point = _point_of(element)
        if category is None or point is None:
            continue
        name = tags.get("name:en") or tags.get("name") or f"Unnamed {category.lower()}"
        features.append(
            _feature(
                {"type": "Point", "coordinates": point},
                {
                    "source_ref": f"{element['type']}/{element['id']}",
                    "name": str(name)[:200],
                    "category": category.value,
                    "tags": tags,
                },
            )
        )
    return _collection(features)


def utility_category(tags: dict[str, Any]) -> AssetCategory | None:
    power, man_made = tags.get("power"), tags.get("man_made")
    if power in ("line", "minor_line", "cable"):
        return AssetCategory.ELECTRICITY_LINE
    if power in ("substation", "transformer", "plant"):
        return AssetCategory.ELECTRICITY_ASSET
    if man_made in (
        "water_tower",
        "water_works",
        "wastewater_plant",
        "reservoir_covered",
        "pumping_station",
    ):
        return AssetCategory.WATER_ASSET
    if tags.get("amenity") in ("recycling", "waste_transfer_station", "waste_disposal"):
        return AssetCategory.WASTE_FACILITY
    if tags.get("landuse") == "landfill":
        return AssetCategory.WASTE_FACILITY
    if tags.get("waterway") == "drain":
        return AssetCategory.DRAINAGE
    return None


_LINEAR = {AssetCategory.ELECTRICITY_LINE, AssetCategory.DRAINAGE}


def _utility_geometry(element: dict[str, Any], category: AssetCategory) -> dict[str, Any] | None:
    if element["type"] == "node":
        return {"type": "Point", "coordinates": [element["lon"], element["lat"]]}
    if element["type"] == "way" and element.get("geometry"):
        coords = [[p["lon"], p["lat"]] for p in element["geometry"]]
        closed = len(coords) >= 4 and coords[0] == coords[-1]
        if closed and category not in _LINEAR:
            return {"type": "Polygon", "coordinates": [coords]}
        if len(coords) >= 2:
            return {"type": "LineString", "coordinates": coords}
        return None
    point = _point_of(element)  # relations: a representative point
    return {"type": "Point", "coordinates": point} if point else None


def utilities_to_geojson(raw: dict[str, Any]) -> dict[str, Any]:
    features = []
    for element in raw.get("elements", []):
        tags = element.get("tags", {})
        category = utility_category(tags)
        if category is None:
            continue
        geometry = _utility_geometry(element, category)
        if geometry is None:
            continue
        kind = (
            tags.get("power")
            or tags.get("man_made")
            or tags.get("amenity")
            or tags.get("landuse")
            or tags.get("waterway")
        )
        name = tags.get("name:en") or tags.get("name") or f"Unnamed {str(kind).replace('_', ' ')}"
        features.append(
            _feature(
                geometry,
                {
                    "asset_code": _code(element),
                    "name": str(name)[:200],
                    "category": category.value,
                    "feature": kind,
                    **_osm_props(element),
                },
            )
        )
    return _collection(features)


LAYER_FILES = ("roads", "intersections", "places", "utilities")


def download_area(
    area: str, bbox: BBox, data_dir: Path, *, url: str, refresh: bool = False
) -> dict[str, int]:
    """Fetch (or reuse) the raw layers and write data_dir/osm/<area>/<layer>.geojson."""
    area_dir = data_dir / "osm" / area
    roads_raw = fetch_layer("roads", bbox, area_dir, url=url, refresh=refresh)
    places_raw = fetch_layer("places", bbox, area_dir, url=url, refresh=refresh)
    utilities_raw = fetch_layer("utilities", bbox, area_dir, url=url, refresh=refresh)

    roads, intersections = roads_to_geojson(roads_raw)
    layers = {
        "roads": roads,
        "intersections": intersections,
        "places": places_to_geojson(places_raw),
        "utilities": utilities_to_geojson(utilities_raw),
    }
    meta = {
        "area": area,
        "bbox": bbox.as_list(),
        "source": sources.OPENSTREETMAP,
        "attribution": sources.OSM_ATTRIBUTION,
        "osm_base": (roads_raw.get("osm3s") or {}).get("timestamp_osm_base"),
        "converted_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    counts = {}
    for name, collection in layers.items():
        collection = {**collection, "metadata": meta}
        (area_dir / f"{name}.geojson").write_text(
            json.dumps(collection, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
        )
        counts[name] = len(collection["features"])
    (area_dir / "metadata.json").write_text(
        json.dumps({**meta, "feature_counts": counts}, indent=2), encoding="utf-8"
    )
    return counts
