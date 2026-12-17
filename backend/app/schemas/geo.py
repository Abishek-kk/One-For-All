"""GeoJSON geometry schemas (RFC 7946), 2D, EPSG:4326, positions as [longitude, latitude]."""

from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator

from app.utils.geo import db_to_geojson

Longitude = Annotated[float, Field(ge=-180, le=180)]
Latitude = Annotated[float, Field(ge=-90, le=90)]
Position = tuple[Longitude, Latitude]
LineCoordinates = Annotated[list[Position], Field(min_length=2)]
LinearRing = Annotated[list[Position], Field(min_length=4)]
PolygonCoordinates = Annotated[list[LinearRing], Field(min_length=1)]


def _check_rings_closed(rings: list[list[Position]]) -> list[list[Position]]:
    for ring in rings:
        if ring[0] != ring[-1]:
            raise ValueError("Each polygon ring must end at its first position.")
    return rings


class _Geometry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class PointGeometry(_Geometry):
    type: Literal["Point"]
    coordinates: Position


class LineStringGeometry(_Geometry):
    type: Literal["LineString"]
    coordinates: LineCoordinates


class PolygonGeometry(_Geometry):
    type: Literal["Polygon"]
    coordinates: PolygonCoordinates

    _closed = field_validator("coordinates")(_check_rings_closed)


class MultiPointGeometry(_Geometry):
    type: Literal["MultiPoint"]
    coordinates: Annotated[list[Position], Field(min_length=1)]


class MultiLineStringGeometry(_Geometry):
    type: Literal["MultiLineString"]
    coordinates: Annotated[list[LineCoordinates], Field(min_length=1)]


class MultiPolygonGeometry(_Geometry):
    type: Literal["MultiPolygon"]
    coordinates: Annotated[list[PolygonCoordinates], Field(min_length=1)]

    @field_validator("coordinates")
    @classmethod
    def _closed(cls, polygons: list[list[list[Position]]]) -> list[list[list[Position]]]:
        for rings in polygons:
            _check_rings_closed(rings)
        return polygons


Geometry = Annotated[
    PointGeometry
    | LineStringGeometry
    | PolygonGeometry
    | MultiPointGeometry
    | MultiLineStringGeometry
    | MultiPolygonGeometry,
    Field(discriminator="type"),
]

# Response fields: accept the PostGIS value loaded by the ORM and return GeoJSON.
PointFromDB = Annotated[PointGeometry, BeforeValidator(db_to_geojson)]
GeometryFromDB = Annotated[Geometry, BeforeValidator(db_to_geojson)]
