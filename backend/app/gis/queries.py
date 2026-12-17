"""Spatial queries (PostGIS). Distances are metres on the WGS 84 spheroid (geography type).

Each radius search first narrows the candidates with a bounding box on the geometry column, so
the GiST index is used, then measures exact distances with ST_DWithin / ST_Distance on
geography.
"""

import json
import math
import uuid
from collections.abc import Sequence
from typing import Any

from geoalchemy2 import Geography
from sqlalchemy import ColumnElement, Select, cast, false, func, or_, select, true
from sqlalchemy.orm import Session

from app.core.security import AccessScope, AuthenticatedUser, scope_filter
from app.gis import sources
from app.gis.overpass import BBox
from app.models import Department, Incident, InfrastructureAsset, Place
from app.models.enums import AssetCategory, IncidentStatus, PlaceCategory
from app.models.types import SRID

Asset = InfrastructureAsset
_GEOGRAPHY = Geography(srid=SRID)
COORD_DECIMALS = 7


def point(latitude: float, longitude: float) -> ColumnElement[Any]:
    return func.ST_SetSRID(func.ST_MakePoint(longitude, latitude), SRID)


def envelope(box: BBox) -> ColumnElement[Any]:
    return func.ST_MakeEnvelope(box.min_lon, box.min_lat, box.max_lon, box.max_lat, SRID)


def search_box(latitude: float, longitude: float, radius_m: float) -> BBox:
    """A box safely containing the circle (5% margin), for the index pre-filter."""
    d_lat = radius_m / 110_574.0 * 1.05
    d_lon = radius_m / (111_320.0 * max(math.cos(math.radians(latitude)), 0.01)) * 1.05
    return BBox(
        max(longitude - d_lon, -180), max(latitude - d_lat, -90),
        min(longitude + d_lon, 180), min(latitude + d_lat, 90),
    )  # fmt: skip


def distance_m(geometry: Any, latitude: float, longitude: float) -> ColumnElement[float]:
    return func.ST_Distance(
        cast(geometry, _GEOGRAPHY), cast(point(latitude, longitude), _GEOGRAPHY)
    )


def asset_visibility(user: AuthenticatedUser) -> ColumnElement[bool]:
    """Central admins: everything. Others: public map data (OpenStreetMap) plus their own
    department's records. Official and simulated registers of other departments stay hidden."""
    if not user.is_active:
        return false()
    if user.scope is AccessScope.CITY:
        return true()
    public = Asset.data_source.in_(sources.PUBLIC_SOURCES)
    if user.department_id is None:
        return public
    return or_(public, Asset.department_id == user.department_id)


def _asset_columns(latitude: float | None = None, longitude: float | None = None) -> list[Any]:
    columns: list[Any] = [
        Asset.id,
        Asset.asset_code,
        Asset.name,
        Asset.category,
        Asset.description,
        Asset.properties,
        Asset.data_source,
        Asset.data_reliability,
        Asset.verification_status,
        Department.code.label("department_code"),
        func.ST_AsGeoJSON(Asset.geometry, COORD_DECIMALS).label("geojson"),
    ]
    if latitude is None or longitude is None:
        marker = Asset.location
    else:
        # The point of the asset nearest the search point: where to put the marker.
        marker = func.ST_ClosestPoint(Asset.geometry, point(latitude, longitude))
        columns.append(distance_m(Asset.geometry, latitude, longitude).label("distance_m"))
    columns += [func.ST_Y(marker).label("latitude"), func.ST_X(marker).label("longitude")]
    return columns


def _asset_feature(row: Any) -> dict[str, Any]:
    return {
        "type": "Feature",
        "id": row.id,
        "geometry": json.loads(row.geojson),
        "properties": {
            "id": row.id,
            "asset_code": row.asset_code,
            "name": row.name,
            "category": row.category,
            "department_code": row.department_code,
            "description": row.description,
            "data_source": row.data_source,
            "simulated": row.data_source == sources.SIMULATED,
            "data_reliability": row.data_reliability,
            "verification_status": row.verification_status,
            "latitude": row.latitude,
            "longitude": row.longitude,
            "distance_m": round(row.distance_m, 1) if "distance_m" in row._fields else None,
            "attributes": row.properties,
        },
    }


def _filters(
    statement: Select[Any],
    *,
    categories: Sequence[AssetCategory] | None,
    department_id: uuid.UUID | None,
) -> Select[Any]:
    if categories:
        statement = statement.where(Asset.category.in_(categories))
    if department_id is not None:
        statement = statement.where(Asset.department_id == department_id)
    return statement


def infrastructure_features(
    session: Session,
    user: AuthenticatedUser,
    *,
    bbox: BBox | None = None,
    categories: Sequence[AssetCategory] | None = None,
    department_id: uuid.UUID | None = None,
    limit: int = 500,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    where = [asset_visibility(user)]
    if bbox is not None:
        where.append(func.ST_Intersects(Asset.geometry, envelope(bbox)))
    count = _filters(
        select(func.count()).select_from(Asset).where(*where),
        categories=categories,
        department_id=department_id,
    )
    rows = _filters(
        select(*_asset_columns())
        .join(Department, Asset.department_id == Department.id)
        .where(*where),
        categories=categories,
        department_id=department_id,
    )
    rows = rows.order_by(Asset.category, Asset.asset_code).limit(limit).offset(offset)
    total = session.scalar(count) or 0
    return [_asset_feature(row) for row in session.execute(rows)], total


def nearby_assets(
    session: Session,
    user: AuthenticatedUser,
    *,
    latitude: float,
    longitude: float,
    radius_m: float,
    categories: Sequence[AssetCategory] | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    distance = distance_m(Asset.geometry, latitude, longitude)
    statement = (
        select(*_asset_columns(latitude, longitude))
        .join(Department, Asset.department_id == Department.id)
        .where(
            asset_visibility(user),
            Asset.geometry.op("&&")(envelope(search_box(latitude, longitude, radius_m))),
            func.ST_DWithin(
                cast(Asset.geometry, _GEOGRAPHY),
                cast(point(latitude, longitude), _GEOGRAPHY),
                radius_m,
            ),
        )
    )
    statement = _filters(statement, categories=categories, department_id=None)
    statement = statement.order_by(distance, Asset.asset_code).limit(limit)
    return [_asset_feature(row) for row in session.execute(statement)]


def nearby_places(
    session: Session,
    *,
    latitude: float,
    longitude: float,
    radius_m: float,
    categories: Sequence[PlaceCategory] | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    distance = distance_m(Place.location, latitude, longitude)
    statement = select(
        Place.id,
        Place.name,
        Place.category,
        Place.tags,
        Place.data_source,
        Place.source_ref,
        Place.updated_at,
        func.ST_Y(Place.location).label("latitude"),
        func.ST_X(Place.location).label("longitude"),
        distance.label("distance_m"),
    ).where(
        Place.location.op("&&")(envelope(search_box(latitude, longitude, radius_m))),
        func.ST_DWithin(
            cast(Place.location, _GEOGRAPHY), cast(point(latitude, longitude), _GEOGRAPHY), radius_m
        ),
    )
    if categories:
        statement = statement.where(Place.category.in_(categories))
    statement = statement.order_by(distance, Place.name).limit(limit)
    return [
        {
            "id": row.id,
            "name": row.name,
            "category": row.category,
            "latitude": row.latitude,
            "longitude": row.longitude,
            "distance_m": round(row.distance_m, 1),
            "address": _address(row.tags),
            "data_source": row.data_source,
            "source_ref": row.source_ref,
            "updated_at": row.updated_at,
        }
        for row in session.execute(statement)
    ]


def _address(tags: dict[str, Any]) -> str | None:
    if tags.get("addr:full"):
        return str(tags["addr:full"])
    parts = [tags.get(k) for k in ("addr:housenumber", "addr:street", "addr:suburb", "addr:city")]
    text = ", ".join(str(p) for p in parts if p)
    return text or None


def incident_markers(
    session: Session,
    user: AuthenticatedUser,
    *,
    bbox: BBox | None = None,
    status: IncidentStatus | None = None,
    department_id: uuid.UUID | None = None,
    limit: int = 500,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    """Incident map markers, limited by the same scope as GET /incidents."""
    where = [
        scope_filter(
            user, department_column=Incident.department_id, owner_columns=[Incident.reported_by]
        )
    ]
    if bbox is not None:
        where.append(Incident.location.op("&&")(envelope(bbox)))
    if status is not None:
        where.append(Incident.status == status)
    if department_id is not None:
        where.append(Incident.department_id == department_id)
    total = session.scalar(select(func.count()).select_from(Incident).where(*where)) or 0
    statement = (
        select(
            Incident.id,
            Incident.incident_number,
            Incident.title,
            Incident.severity,
            Incident.status,
            Incident.reported_at,
            Department.id.label("department_id"),
            Department.code.label("department_code"),
            Department.name.label("department_name"),
            func.ST_Y(Incident.location).label("latitude"),
            func.ST_X(Incident.location).label("longitude"),
        )
        .join(Department, Incident.department_id == Department.id)
        .where(*where)
        .order_by(Incident.reported_at.desc(), Incident.id)
        .limit(limit)
        .offset(offset)
    )
    items = [
        {
            "id": row.id,
            "incident_number": row.incident_number,
            "title": row.title,
            "department": {
                "id": row.department_id,
                "code": row.department_code,
                "name": row.department_name,
            },
            "severity": row.severity,
            "status": row.status,
            "latitude": row.latitude,
            "longitude": row.longitude,
            "reported_at": row.reported_at,
        }
        for row in session.execute(statement)
    ]
    return items, total
