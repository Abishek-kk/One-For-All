"""GeoJSON validation for imports (no database).

Accepts RFC 7946 GeoJSON: WGS 84 longitude/latitude (EPSG:4326). A `crs` member naming any
other CRS rejects the whole file. Each feature is checked on its own, so one bad feature does
not stop the rest.
"""

from dataclasses import dataclass, field
from typing import Any

from pydantic import TypeAdapter, ValidationError
from shapely.geometry import shape
from shapely.validation import explain_validity

from app.gis import sources
from app.models.enums import AssetCategory, DataReliability, DepartmentCode, PlaceCategory
from app.schemas.geo import Geometry

MAX_FEATURES = 20_000
ACCEPTED_CRS = {
    "EPSG:4326",
    "URN:OGC:DEF:CRS:EPSG::4326",
    "URN:OGC:DEF:CRS:OGC:1.3:CRS84",
    "URN:OGC:DEF:CRS:OGC::CRS84",
    "CRS84",
}
# Feature properties with a meaning of their own; the rest are kept as asset attributes.
RESERVED = {
    "asset_code",
    "name",
    "category",
    "department",
    "description",
    "data_reliability",
    # Never taken from a file: imports are UNVERIFIED and the source is the import's.
    "verification_status",
    "last_verified_at",
    "data_source",
}

_GEOMETRY = TypeAdapter(Geometry)


class GeoJSONError(ValueError):
    """The file as a whole cannot be imported."""


class FeatureRejectedError(ValueError):
    """One feature is invalid; the reason is safe to show."""


def feature_list(data: object) -> list[Any]:
    if not isinstance(data, dict) or data.get("type") != "FeatureCollection":
        raise GeoJSONError("Expected a GeoJSON FeatureCollection.")
    crs = data.get("crs")
    if crs is not None:
        name = (crs.get("properties") or {}).get("name") if isinstance(crs, dict) else None
        if not isinstance(name, str) or name.strip().upper() not in ACCEPTED_CRS:
            raise GeoJSONError("Coordinates must be WGS 84 longitude/latitude (EPSG:4326).")
    features = data.get("features")
    if not isinstance(features, list):
        raise GeoJSONError("'features' must be a list.")
    if len(features) > MAX_FEATURES:
        raise GeoJSONError(f"At most {MAX_FEATURES} features per import.")
    return features


def _drop_altitude(coordinates: object) -> object:
    if isinstance(coordinates, list | tuple):
        if coordinates and all(isinstance(c, int | float) for c in coordinates):
            return list(coordinates[:2])
        return [_drop_altitude(c) for c in coordinates]
    return coordinates


def clean_geometry(geometry: object) -> dict[str, Any]:
    """Validated 2D GeoJSON geometry: type, coordinate ranges, ring closure, validity."""
    if not isinstance(geometry, dict):
        raise FeatureRejectedError("Missing geometry.")
    candidate = {**geometry, "coordinates": _drop_altitude(geometry.get("coordinates"))}
    try:
        parsed = _GEOMETRY.validate_python(candidate)
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        raise FeatureRejectedError(f"Invalid geometry ({where}): {first['msg']}") from None
    clean = parsed.model_dump()
    shp = shape(clean)
    if shp.is_empty:
        raise FeatureRejectedError("Empty geometry.")
    if not shp.is_valid:
        raise FeatureRejectedError(f"Invalid geometry: {explain_validity(shp)}.")
    return clean


def _text(properties: dict[str, Any], key: str, limit: int, *, required: bool) -> str | None:
    value = properties.get(key)
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise FeatureRejectedError(f"Missing required property '{key}'.")
        return None
    if not isinstance(value, str | int):
        raise FeatureRejectedError(f"Property '{key}' must be text.")
    text = str(value).strip()
    if len(text) > limit:
        raise FeatureRejectedError(f"Property '{key}' is longer than {limit} characters.")
    return text


def _required(properties: dict[str, Any], key: str, limit: int) -> str:
    value = _text(properties, key, limit, required=True)
    if value is None:
        raise FeatureRejectedError(f"Missing required property '{key}'.")
    return value


def _enum[E: (AssetCategory, DepartmentCode, DataReliability, PlaceCategory)](
    enum: type[E], value: object, key: str
) -> E:
    try:
        return enum(str(value).strip().upper().replace("-", "_").replace(" ", "_"))
    except ValueError:
        allowed = ", ".join(enum)
        raise FeatureRejectedError(f"Property '{key}' must be one of: {allowed}.") from None


@dataclass
class AssetDraft:
    asset_code: str
    name: str
    category: AssetCategory
    department: DepartmentCode
    description: str | None
    geometry: dict[str, Any]
    data_reliability: DataReliability
    properties: dict[str, Any] = field(default_factory=dict)


def parse_asset(feature: object, *, data_source: str) -> AssetDraft:
    if not isinstance(feature, dict) or feature.get("type") != "Feature":
        raise FeatureRejectedError("Not a GeoJSON Feature.")
    properties = feature.get("properties") or {}
    if not isinstance(properties, dict):
        raise FeatureRejectedError("'properties' must be an object.")

    asset_code = _required(properties, "asset_code", 64)
    name = _required(properties, "name", 200)
    category = _enum(AssetCategory, _required(properties, "category", 40), "category")
    department = (
        _enum(DepartmentCode, properties["department"], "department")
        if properties.get("department")
        else sources.CATEGORY_DEPARTMENT[category]
    )
    reliability = (
        _enum(DataReliability, properties["data_reliability"], "data_reliability")
        if properties.get("data_reliability")
        else sources.DEFAULT_RELIABILITY.get(data_source, DataReliability.UNKNOWN)
    )
    geometry = clean_geometry(feature.get("geometry"))
    attributes = {k: v for k, v in properties.items() if k not in RESERVED}

    simulated = attributes.get("simulated") is True
    if data_source == sources.SIMULATED:
        # Simulated data must stay recognisable wherever it is shown.
        if not name.startswith(sources.SIMULATED_PREFIX):
            name = (sources.SIMULATED_PREFIX + name)[:200]
        attributes["simulated"] = True
        attributes.setdefault("disclaimer", sources.SIMULATED_DISCLAIMER)
        reliability = DataReliability.LOW
    elif simulated:
        raise FeatureRejectedError(
            "Simulated features must be imported with data_source SIMULATED."
        )

    return AssetDraft(
        asset_code=asset_code,
        name=name,
        category=category,
        department=department,
        description=_text(properties, "description", 10_000, required=False),
        geometry=geometry,
        data_reliability=reliability,
        properties=attributes,
    )


@dataclass
class PlaceDraft:
    source_ref: str
    name: str
    category: PlaceCategory
    geometry: dict[str, Any]
    tags: dict[str, Any]


def parse_place(feature: object) -> PlaceDraft:
    if not isinstance(feature, dict) or feature.get("type") != "Feature":
        raise FeatureRejectedError("Not a GeoJSON Feature.")
    properties = feature.get("properties") or {}
    if not isinstance(properties, dict):
        raise FeatureRejectedError("'properties' must be an object.")
    geometry = clean_geometry(feature.get("geometry"))
    if geometry["type"] != "Point":
        raise FeatureRejectedError("A place must be a Point.")
    category = _enum(PlaceCategory, properties.get("category"), "category")
    tags = properties.get("tags") or {}
    return PlaceDraft(
        source_ref=_required(properties, "source_ref", 64),
        name=_required(properties, "name", 200),
        category=category,
        geometry=geometry,
        tags=tags if isinstance(tags, dict) else {},
    )
