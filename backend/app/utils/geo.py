"""Conversion between GeoJSON (API) and PostGIS geometry values (database).

GeoJSON positions are [longitude, latitude], in that order, in EPSG:4326.
"""

from collections.abc import Mapping
from typing import Any

from geoalchemy2 import WKBElement, WKTElement
from geoalchemy2.shape import from_shape, to_shape
from shapely.geometry import mapping, shape

from app.models.types import SRID


def geojson_to_db(geojson: Mapping[str, Any]) -> WKBElement:
    """GeoJSON geometry -> value for a Geometry column. Raises ValueError if it is invalid
    (for example a self-intersecting polygon)."""
    geometry = shape(geojson)
    if not geometry.is_valid:
        raise ValueError("Geometry is not valid (check for self-intersections).")
    return from_shape(geometry, srid=SRID)


def db_to_geojson(value: object) -> object:
    """Geometry column value -> GeoJSON dict. Other values (already GeoJSON, None) pass through,
    so this works as a Pydantic before-validator on response schemas."""
    if isinstance(value, WKBElement | WKTElement):
        if value.srid not in (SRID, -1):
            raise ValueError(f"Expected SRID {SRID}, got {value.srid}.")
        return dict(mapping(to_shape(value)))
    return value
