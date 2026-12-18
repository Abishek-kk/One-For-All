"""The City Blueprint dataset, loaded read-only from the UrbanATC-CityBlueprint project.

The blueprint is the single source of the simulated city map: its `data/` folder holds one
GeoJSON FeatureCollection per layer (EPSG:4326) plus metadata. This module reads those files in
place, never copies or edits them, and answers the spatial questions the API needs: is a point
inside the city, which district is it in, which features are near it, and which features are
linked to a feature by an ID stored in the dataset.

Relationships reported here are of two kinds and are always labelled:

* `nearest` / `within_radius`: proximity, with the distance in metres. Proximity is not a
  dependency: a pipe near an incident is a candidate to check, not a confirmed affected asset.
* `linked_by_id`: the dataset itself stores the other feature's ID in a property listed as a
  reference in the blueprint's data dictionary (for example a pipe's `to_node_id`).
"""

from __future__ import annotations

import hashlib
import json
import math
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import shapely
from shapely.geometry import Point, shape
from shapely.geometry.base import BaseGeometry
from shapely.strtree import STRtree

# Local metric projection around the city (equirectangular); errors are well under 0.1 % over a
# city of this size, which is ample for "how far is the nearest pipe".
_M_PER_DEG_LAT = 110_574.0

# Layers by department, in the order their features are associated with an incident.
DEPARTMENT_LAYERS: dict[str, tuple[str, ...]] = {
    "WATER": ("water-pipelines", "water-facilities", "water-network-nodes", "water-connections"),
    "ROADS_TRAFFIC": ("road-segments", "junctions", "traffic-infrastructure"),
    "ELECTRICITY": (
        "power-lines",
        "electricity-facilities",
        "electricity-network-nodes",
        "electricity-connections",
    ),
    "WASTE_MANAGEMENT": ("waste-collection-points", "waste-facilities", "waste-routes"),
}
INFRASTRUCTURE_GROUPS: dict[str, tuple[str, ...]] = {
    "roads": ("road-segments", "junctions"),
    "traffic": ("traffic-infrastructure",),
    "water": ("water-pipelines", "water-facilities", "water-network-nodes"),
    "electricity": ("power-lines", "electricity-facilities", "electricity-network-nodes"),
    "waste": ("waste-collection-points", "waste-facilities", "waste-routes"),
}
PLACE_LAYERS: tuple[str, ...] = (
    "educational-institutions",
    "healthcare-facilities",
    "commercial-facilities",
    "public-facilities",
    "transport-facilities",
)
# Properties kept in compact layer responses (what a map needs to draw, label and search).
COMPACT_PROPERTIES = frozenset(
    {
        "id",
        "feature_type",
        "name",
        "district_id",
        "category",
        "road_id",
        "status",
        "pipeline_type",
        "line_type",
        "voltage_kv",
        "facility_type",
        "data_source",
    }
)


class BlueprintError(Exception):
    """The blueprint folder is missing or does not hold a readable dataset."""


@dataclass(frozen=True, slots=True)
class LayerInfo:
    id: str
    title: str
    group: str
    department: str
    file: str
    description: str
    geometry_types: tuple[str, ...]
    feature_types: tuple[str, ...]
    feature_count: int
    min_zoom: int | None


@dataclass(frozen=True, slots=True)
class FeatureRef:
    """A feature found by a query, with how it relates to the query point or feature."""

    feature_id: str
    layer_id: str
    feature_type: str
    name: str
    district_id: str | None
    relation: str
    distance_m: float | None = None
    via: str | None = None  # for linked_by_id: "<source feature id>.<property>"

    def as_dict(self) -> dict[str, Any]:
        return {
            "feature_id": self.feature_id,
            "layer_id": self.layer_id,
            "feature_type": self.feature_type,
            "name": self.name,
            "district_id": self.district_id,
            "relation": self.relation,
            "distance_m": self.distance_m,
            "via": self.via,
        }


@dataclass(slots=True)
class _Layer:
    info: LayerInfo
    ids: list[str]
    tree: STRtree


@dataclass(slots=True)
class _Feature:
    layer_id: str
    data: dict[str, Any]
    geometry: BaseGeometry  # projected to local metres
    lon: float  # representative point, EPSG:4326
    lat: float


@dataclass(slots=True)
class CityLocation:
    """Where a point lies in the city: district and nearest road."""

    longitude: float
    latitude: float
    inside: bool
    district_id: str | None
    district_name: str | None
    nearest_road: FeatureRef | None
    nearest_junction: FeatureRef | None

    @property
    def description(self) -> str:
        parts: list[str] = []
        if self.nearest_road is not None:
            parts.append(f"Near {self.nearest_road.name}")
        if self.district_name:
            parts.append(self.district_name)
        return ", ".join(parts) or "Navapura"

    def as_dict(self) -> dict[str, Any]:
        return {
            "longitude": self.longitude,
            "latitude": self.latitude,
            "inside_city": self.inside,
            "district_id": self.district_id,
            "district_name": self.district_name,
            "nearest_road": self.nearest_road.as_dict() if self.nearest_road else None,
            "nearest_junction": self.nearest_junction.as_dict() if self.nearest_junction else None,
            "description": self.description,
        }


@dataclass(slots=True)
class IncidentAssociation:
    """What an incident at a point is associated with in the blueprint, as stored with it."""

    location: CityLocation
    features: list[FeatureRef] = field(default_factory=list)
    dataset_id: str = ""
    dataset_version: str = ""

    @property
    def feature_ids(self) -> list[str]:
        return list(dict.fromkeys(f.feature_id for f in self.features))

    def reference(self) -> dict[str, Any]:
        """The snapshot saved on the incident (`city_reference`)."""
        return {
            "dataset_id": self.dataset_id,
            "dataset_version": self.dataset_version,
            "district_id": self.location.district_id,
            "district_name": self.location.district_name,
            "location_description": self.location.description,
            "features": [f.as_dict() for f in self.features],
            "note": "Features near the selected point, by straight-line distance, plus any "
            "feature the reporter picked. Proximity is not a confirmed dependency.",
        }


class CityBlueprint:
    """An in-memory, read-only view of the blueprint dataset with spatial indexes."""

    def __init__(self, root: Path) -> None:
        self.root = root
        try:
            self.city = _read_json(root / "metadata" / "city-metadata.json")
            layer_meta = _read_json(root / "metadata" / "layer-metadata.json")
            dictionary = _read_json(root / "metadata" / "data-dictionary.json")
        except (OSError, ValueError) as exc:
            raise BlueprintError(f"City Blueprint metadata could not be read: {exc}") from None

        self.dataset_id: str = layer_meta["dataset_id"]
        self.dataset_version: str = layer_meta["dataset_version"]
        self.crs: str = layer_meta.get("crs", "EPSG:4326")
        if self.crs != "EPSG:4326":
            raise BlueprintError(f"City Blueprint must use EPSG:4326, not {self.crs}.")
        lon0, lat0 = self.city["center"]
        self._kx = 111_320.0 * math.cos(math.radians(lat0))
        self._lon0, self._lat0 = lon0, lat0

        # Reference properties per feature type, from the blueprint's data dictionary.
        self._references: dict[str, tuple[str, ...]] = {
            ft["feature_type"]: tuple(
                p["name"] for p in ft.get("properties", []) if p.get("references")
            )
            for ft in dictionary.get("feature_types", [])
        }

        digest = hashlib.sha256()
        self.layers: dict[str, _Layer] = {}
        self.collections: dict[str, dict[str, Any]] = {}
        self.features: dict[str, _Feature] = {}
        for meta in layer_meta["layers"]:
            path = root / meta["file"]
            try:
                raw = path.read_bytes()
                collection = json.loads(raw)
            except (OSError, ValueError) as exc:
                raise BlueprintError(f"Layer {meta['id']} could not be read: {exc}") from None
            digest.update(raw)
            ids: list[str] = []
            geoms: list[BaseGeometry] = []
            for feature in collection.get("features", []):
                props = feature.get("properties") or {}
                fid = props.get("id")
                if not fid or feature.get("geometry") is None:
                    continue
                geom = shape(feature["geometry"])
                rep = geom.representative_point() if geom.geom_type != "Point" else geom
                projected = self._project(geom)
                self.features[fid] = _Feature(meta["id"], feature, projected, rep.x, rep.y)
                ids.append(fid)
                geoms.append(projected)
            info = LayerInfo(
                id=meta["id"],
                title=meta["title"],
                group=meta["group"],
                department=meta["department"],
                file=meta["file"],
                description=meta.get("description", ""),
                geometry_types=tuple(meta.get("geometryTypes", [])),
                feature_types=tuple(meta.get("featureTypes", [])),
                feature_count=len(ids),
                min_zoom=meta.get("minZoom"),
            )
            self.layers[info.id] = _Layer(info, ids, STRtree(geoms))
            self.collections[info.id] = collection

        self.version_tag = digest.hexdigest()[:16]
        self._encoded: dict[tuple[str, bool], bytes] = {}
        try:
            boundary = self.features[self.layers["city-boundary"].ids[0]]
        except (KeyError, IndexError):
            raise BlueprintError("City Blueprint has no city boundary.") from None
        self._boundary = boundary.geometry
        shapely.prepare(self._boundary)
        self.districts = (
            [(fid, self.features[fid]) for fid in self.layers["districts"].ids]
            if "districts" in self.layers
            else []
        )

    # ------------------------------------------------------------------ projection

    def _xy(self, lon: float, lat: float) -> tuple[float, float]:
        return (lon - self._lon0) * self._kx, (lat - self._lat0) * _M_PER_DEG_LAT

    def _project(self, geom: BaseGeometry) -> BaseGeometry:
        def fn(coords: Any) -> Any:
            out = coords.copy()
            out[:, 0] = (coords[:, 0] - self._lon0) * self._kx
            out[:, 1] = (coords[:, 1] - self._lat0) * _M_PER_DEG_LAT
            return out

        return shapely.transform(geom, fn)

    # ------------------------------------------------------------------ metadata

    @property
    def city_name(self) -> str:
        return str(self.city.get("city_name", "Navapura"))

    @property
    def bbox(self) -> list[float]:
        return list(self.city["bbox"])

    def summary(self) -> dict[str, Any]:
        return {
            "dataset_id": self.dataset_id,
            "dataset_version": self.dataset_version,
            "version_tag": self.version_tag,
            "city_name": self.city_name,
            "city_code": self.city.get("city_code"),
            "crs": self.crs,
            "bbox": self.bbox,
            "center": list(self.city["center"]),
            "simulated": True,
            "disclaimer": self.city.get("disclaimer"),
            "districts": [
                {
                    "id": fid,
                    "name": f.data["properties"].get("name"),
                    "district_type": f.data["properties"].get("district_type"),
                }
                for fid, f in self.districts
            ],
            "layers": [
                {
                    "id": layer.info.id,
                    "title": layer.info.title,
                    "group": layer.info.group,
                    "department": layer.info.department,
                    "description": layer.info.description,
                    "geometry_types": list(layer.info.geometry_types),
                    "feature_types": list(layer.info.feature_types),
                    "feature_count": layer.info.feature_count,
                    "min_zoom": layer.info.min_zoom,
                }
                for layer in self.layers.values()
            ],
        }

    def layer_collection(self, layer_id: str, *, compact: bool = False) -> dict[str, Any] | None:
        collection = self.collections.get(layer_id)
        if collection is None or not compact:
            return collection
        return {
            "type": "FeatureCollection",
            "name": layer_id,
            "features": [
                {
                    "type": "Feature",
                    "id": f.get("id"),
                    "geometry": f["geometry"],
                    "properties": {
                        k: v
                        for k, v in (f.get("properties") or {}).items()
                        if k in COMPACT_PROPERTIES
                    },
                }
                for f in collection.get("features", [])
            ],
        }

    def layer_bytes(self, layer_id: str, *, compact: bool = False) -> bytes | None:
        """The layer as UTF-8 JSON, encoded once and reused (the dataset is read-only)."""
        key = (layer_id, compact)
        cached = self._encoded.get(key)
        if cached is None:
            collection = self.layer_collection(layer_id, compact=compact)
            if collection is None:
                return None
            cached = json.dumps(collection, separators=(",", ":"), ensure_ascii=False).encode()
            self._encoded[key] = cached
        return cached

    def feature(self, feature_id: str) -> dict[str, Any] | None:
        found = self.features.get(feature_id)
        if found is None:
            return None
        return {**found.data, "layer_id": found.layer_id}

    # ------------------------------------------------------------------ point queries

    def contains(self, longitude: float, latitude: float) -> bool:
        x, y = self._xy(longitude, latitude)
        return bool(self._boundary.covers(Point(x, y)))

    def _ref(
        self, fid: str, relation: str, distance: float | None = None, via: str | None = None
    ) -> FeatureRef:
        f = self.features[fid]
        props = f.data["properties"]
        return FeatureRef(
            feature_id=fid,
            layer_id=f.layer_id,
            feature_type=str(props.get("feature_type", "")),
            name=str(props.get("name") or fid),
            district_id=props.get("district_id"),
            relation=relation,
            distance_m=None if distance is None else round(distance, 1),
            via=via,
        )

    def nearby(
        self,
        longitude: float,
        latitude: float,
        layer_ids: tuple[str, ...] | list[str],
        *,
        radius_m: float,
        limit: int = 10,
        feature_types: set[str] | None = None,
        relation: str = "within_radius",
    ) -> list[FeatureRef]:
        """Features of the given layers within `radius_m` of the point, nearest first."""
        point = Point(self._xy(longitude, latitude))
        hits: list[tuple[float, str]] = []
        for layer_id in layer_ids:
            layer = self.layers.get(layer_id)
            if layer is None:
                continue
            for index in layer.tree.query(point, predicate="dwithin", distance=radius_m):
                fid = layer.ids[int(index)]
                f = self.features[fid]
                if feature_types and f.data["properties"].get("feature_type") not in feature_types:
                    continue
                hits.append((f.geometry.distance(point), fid))
        hits.sort()
        return [self._ref(fid, relation, d) for d, fid in hits[:limit]]

    def nearest(
        self, longitude: float, latitude: float, layer_id: str, *, max_distance_m: float
    ) -> FeatureRef | None:
        found = self.nearby(
            longitude, latitude, (layer_id,), radius_m=max_distance_m, limit=1, relation="nearest"
        )
        return found[0] if found else None

    def locate(self, longitude: float, latitude: float) -> CityLocation:
        inside = self.contains(longitude, latitude)
        point = Point(self._xy(longitude, latitude))
        district_id = district_name = None
        for fid, f in self.districts:
            if f.geometry.covers(point):
                district_id, district_name = fid, f.data["properties"].get("name")
                break
        return CityLocation(
            longitude=longitude,
            latitude=latitude,
            inside=inside,
            district_id=district_id,
            district_name=district_name,
            nearest_road=self.nearest(longitude, latitude, "road-segments", max_distance_m=400)
            if inside
            else None,
            nearest_junction=self.nearest(longitude, latitude, "junctions", max_distance_m=400)
            if inside
            else None,
        )

    def linked(self, feature_id: str) -> list[FeatureRef]:
        """Features whose IDs this feature stores in a reference property of the dictionary."""
        f = self.features.get(feature_id)
        if f is None:
            return []
        props = f.data["properties"]
        out: list[FeatureRef] = []
        seen: set[str] = set()
        for name in self._references.get(str(props.get("feature_type")), ()):
            value = props.get(name)
            values = value if isinstance(value, list) else [value]
            for target in values:
                if isinstance(target, str) and target in self.features and target not in seen:
                    seen.add(target)
                    out.append(self._ref(target, "linked_by_id", via=f"{feature_id}.{name}"))
        return out

    # ------------------------------------------------------------------ incidents

    def associate(
        self,
        longitude: float,
        latitude: float,
        department_code: str | None,
        *,
        selected_feature_id: str | None = None,
        radius_m: float = 60,
    ) -> IncidentAssociation:
        """The features an incident reported at this point is associated with: the feature the
        reporter picked (if any), the nearest road segment, and the nearest feature of each of
        the department's layers within `radius_m`."""
        location = self.locate(longitude, latitude)
        refs: list[FeatureRef] = []
        if selected_feature_id is not None:
            point = Point(self._xy(longitude, latitude))
            f = self.features[selected_feature_id]
            refs.append(
                self._ref(selected_feature_id, "selected_by_reporter", f.geometry.distance(point))
            )
        road = location.nearest_road
        if (
            road is not None
            and road.distance_m is not None
            and road.distance_m <= max(radius_m, 100)
        ):
            refs.append(road)
        for layer_id in DEPARTMENT_LAYERS.get(department_code or "", ()):
            found = self.nearest(longitude, latitude, layer_id, max_distance_m=radius_m)
            if found is not None:
                refs.append(found)
        unique: dict[str, FeatureRef] = {}
        for ref in refs:
            unique.setdefault(ref.feature_id, ref)
        return IncidentAssociation(
            location=location,
            features=list(unique.values()),
            dataset_id=self.dataset_id,
            dataset_version=self.dataset_version,
        )

    def context(
        self,
        longitude: float,
        latitude: float,
        *,
        department_code: str | None = None,
        radius_m: float = 250,
        place_radius_m: float = 1000,
        per_layer: int = 5,
        extra_feature_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        """Infrastructure and important places around a point, for assessment (and later the
        AI coordinating architecture). Nothing here is a confirmed impact."""
        location = self.locate(longitude, latitude)
        infrastructure: dict[str, list[dict[str, Any]]] = {}
        nearest_by_layer: list[str] = []
        for group, layer_ids in INFRASTRUCTURE_GROUPS.items():
            items: list[FeatureRef] = []
            for layer_id in layer_ids:
                found = self.nearby(
                    longitude, latitude, (layer_id,), radius_m=radius_m, limit=per_layer
                )
                if found:
                    nearest_by_layer.append(found[0].feature_id)
                items.extend(found)
            items.sort(key=lambda r: r.distance_m if r.distance_m is not None else math.inf)
            infrastructure[group] = [r.as_dict() for r in items]

        # Links stored in the dataset, from the nearest feature of each layer of the reported
        # department (or every layer when no department is given) and the stored associations.
        sources = list(extra_feature_ids or [])
        department_layers = set(DEPARTMENT_LAYERS.get(department_code or "", ()))
        for fid in nearest_by_layer:
            if not department_layers or self.features[fid].layer_id in department_layers:
                sources.append(fid)
        linked: list[dict[str, Any]] = []
        seen: set[str] = set()
        for source in dict.fromkeys(sources):
            for ref in self.linked(source):
                key = f"{ref.via}->{ref.feature_id}"
                if key not in seen:
                    seen.add(key)
                    linked.append(ref.as_dict())

        places = self.nearby(longitude, latitude, PLACE_LAYERS, radius_m=place_radius_m, limit=60)
        counts: dict[str, int] = {}
        for p in places:
            counts[p.feature_type] = counts.get(p.feature_type, 0) + 1
        return {
            "dataset_id": self.dataset_id,
            "dataset_version": self.dataset_version,
            "location": location.as_dict(),
            "radius_m": radius_m,
            "place_radius_m": place_radius_m,
            "infrastructure": infrastructure,
            "linked_features": linked,
            "places": [p.as_dict() for p in places],
            "place_counts": counts,
            "simulated": True,
            "note": "Simulated City Blueprint data. 'within_radius' is straight-line proximity, "
            "not a confirmed connection or impact; 'linked_by_id' is a relationship stored in "
            "the dataset.",
        }

    # ------------------------------------------------------------------ search

    def search(
        self, query: str, *, limit: int = 20, layer_ids: set[str] | None = None
    ) -> list[dict[str, Any]]:
        """Named features whose name or ID contains the query. Segments of one road are
        returned once, as the road."""
        q = query.strip().lower()
        if not q:
            return []
        out: list[dict[str, Any]] = []
        roads_seen: set[str] = set()
        for fid, f in self.features.items():
            if layer_ids and f.layer_id not in layer_ids:
                continue
            if f.layer_id in ("land-use", "city-boundary"):
                continue
            props = f.data["properties"]
            name = str(props.get("name") or "")
            if q not in name.lower() and q not in fid.lower():
                continue
            road_id = props.get("road_id") if f.layer_id == "road-segments" else None
            if road_id:
                if road_id in roads_seen:
                    continue
                roads_seen.add(road_id)
            out.append(
                {
                    "feature_id": fid,
                    "layer_id": f.layer_id,
                    "feature_type": props.get("feature_type"),
                    "name": name or fid,
                    "district_id": props.get("district_id"),
                    "road_id": road_id,
                    "longitude": round(f.lon, 7),
                    "latitude": round(f.lat, 7),
                }
            )
        # Names that start with the query first, then shorter names.
        out.sort(key=lambda r: (not str(r["name"]).lower().startswith(q), len(str(r["name"]))))
        return out[:limit]


def _read_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} is not a JSON object")
    return data


# One loaded copy per folder per process, reloaded when the blueprint's layer catalogue changes
# (for example after `npm run data` in the blueprint project).
_cache: dict[Path, tuple[float, CityBlueprint]] = {}
_lock = threading.Lock()


def load_blueprint(root: Path) -> CityBlueprint:
    root = root.resolve()
    marker = root / "metadata" / "layer-metadata.json"
    try:
        stamp = marker.stat().st_mtime
    except OSError:
        raise BlueprintError(f"No City Blueprint dataset at {root}.") from None
    with _lock:
        cached = _cache.get(root)
        if cached is not None and cached[0] == stamp:
            return cached[1]
        blueprint = CityBlueprint(root)
        _cache[root] = (stamp, blueprint)
        return blueprint
