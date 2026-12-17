"""Map data: infrastructure, nearby assets and places, incident markers, GeoJSON import."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.v1.endpoints.auth import AUTH_RESPONSES
from app.auth.dependencies import CurrentUser, require_permissions
from app.core.exceptions import UnprocessableError
from app.core.security import AuthenticatedUser, Permission
from app.db.session import DbSession
from app.gis import importer, queries, sources
from app.gis.geojson import GeoJSONError
from app.gis.overpass import BBox
from app.models.enums import AssetCategory, IncidentStatus, PlaceCategory
from app.schemas.gis import (
    AssetFeatureCollection,
    GeoJSONImportRequest,
    ImportReportResponse,
    IncidentMapResponse,
    LatLon,
    NearbyAssetsResponse,
    NearbyPlacesResponse,
)

router = APIRouter(prefix="/gis", tags=["GIS"], responses=AUTH_RESPONSES)

Importer = Annotated[
    AuthenticatedUser, Depends(require_permissions(Permission.DEPARTMENT_ADMINISTER))
]
BBoxParam = Annotated[
    str | None,
    Query(
        description="min_lon,min_lat,max_lon,max_lat (EPSG:4326), at most 0.5 degrees across",
        examples=["80.25,13.05,80.27,13.07"],
    ),
]
Latitude = Annotated[float, Query(ge=-90, le=90)]
Longitude = Annotated[float, Query(ge=-180, le=180)]
MAX_BBOX_SPAN_DEG = 0.5


def _bbox(text: str | None) -> BBox | None:
    if text is None:
        return None
    try:
        return BBox.parse(text, max_span_deg=MAX_BBOX_SPAN_DEG)
    except ValueError as exc:
        raise UnprocessableError(str(exc), code="invalid_bbox") from None


def _attribution(features: list[dict[str, object]]) -> str | None:
    used = any(f["properties"]["data_source"] == sources.OPENSTREETMAP for f in features)  # type: ignore[index]
    return sources.OSM_ATTRIBUTION if used else None


@router.get(
    "/infrastructure",
    summary="Infrastructure features as GeoJSON (public map data + your department's)",
)
def infrastructure(
    user: CurrentUser,
    session: DbSession,
    bbox: BBoxParam = None,
    category: Annotated[list[AssetCategory] | None, Query()] = None,
    department_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=2000)] = 500,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AssetFeatureCollection:
    features, total = queries.infrastructure_features(
        session,
        user,
        bbox=_bbox(bbox),
        categories=category,
        department_id=department_id,
        limit=limit,
        offset=offset,
    )
    return AssetFeatureCollection.model_validate(
        {
            "features": features,
            "total": total,
            "limit": limit,
            "offset": offset,
            "attribution": _attribution(features),
        }
    )


@router.get("/nearby-assets", summary="Infrastructure within a radius, nearest first")
def nearby_assets(
    user: CurrentUser,
    session: DbSession,
    latitude: Latitude,
    longitude: Longitude,
    radius_m: Annotated[float, Query(gt=0, le=5000)] = 500,
    category: Annotated[list[AssetCategory] | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> NearbyAssetsResponse:
    features = queries.nearby_assets(
        session,
        user,
        latitude=latitude,
        longitude=longitude,
        radius_m=radius_m,
        categories=category,
        limit=limit,
    )
    return NearbyAssetsResponse.model_validate(
        {
            "center": LatLon(latitude=latitude, longitude=longitude),
            "radius_m": radius_m,
            "features": features,
            "attribution": _attribution(features),
        }
    )


@router.get(
    "/nearby-places", summary="Schools, colleges, hospitals, parks, hotels and public facilities"
)
def nearby_places(
    user: CurrentUser,
    session: DbSession,
    latitude: Latitude,
    longitude: Longitude,
    radius_m: Annotated[float, Query(gt=0, le=10_000)] = 1000,
    category: Annotated[list[PlaceCategory] | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> NearbyPlacesResponse:
    items = queries.nearby_places(
        session,
        latitude=latitude,
        longitude=longitude,
        radius_m=radius_m,
        categories=category,
        limit=limit,
    )
    has_osm = any(item["data_source"] == sources.OPENSTREETMAP for item in items)
    return NearbyPlacesResponse.model_validate(
        {
            "center": LatLon(latitude=latitude, longitude=longitude),
            "radius_m": radius_m,
            "items": items,
            "attribution": sources.OSM_ATTRIBUTION if has_osm else None,
        }
    )


@router.get("/incidents", summary="Incident markers you are allowed to see")
def incident_map(
    user: CurrentUser,
    session: DbSession,
    bbox: BBoxParam = None,
    status: Annotated[IncidentStatus | None, Query()] = None,
    department_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=2000)] = 500,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> IncidentMapResponse:
    items, total = queries.incident_markers(
        session,
        user,
        bbox=_bbox(bbox),
        status=status,
        department_id=department_id,
        limit=limit,
        offset=offset,
    )
    return IncidentMapResponse.model_validate(
        {"items": items, "total": total, "limit": limit, "offset": offset}
    )


@router.post(
    "/import/geojson",
    summary="Import infrastructure from GeoJSON (central admins)",
    description="Valid new features are stored UNVERIFIED; existing asset codes are skipped "
    "as duplicates; invalid features are rejected with a reason. Returns an import report.",
)
def import_geojson(
    user: Importer, session: DbSession, body: GeoJSONImportRequest
) -> ImportReportResponse:
    try:
        report = importer.import_assets(
            session, body.geojson, data_source=body.data_source, actor_id=user.user_id
        )
    except GeoJSONError as exc:
        raise UnprocessableError(str(exc), code="invalid_geojson") from None
    return ImportReportResponse.model_validate(report, from_attributes=True)
