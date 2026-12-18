"""City Blueprint: the simulated city map shared by the mobile app and the admin website.

Every route needs a signed-in user. The data is read from the UrbanATC-CityBlueprint project
(one source of truth, never copied into the apps or the database) and is simulated: no route
here describes real infrastructure.
"""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request, Response, status
from geoalchemy2.shape import to_shape

from app.api.v1.endpoints.auth import AUTH_RESPONSES
from app.auth.dependencies import CurrentUser
from app.blueprint.service import Blueprint
from app.core.exceptions import NotFoundError
from app.db.session import DbSession
from app.models.enums import DepartmentCode
from app.schemas.common import ErrorResponse
from app.services import incident_service

router = APIRouter(
    prefix="/blueprint",
    tags=["City Blueprint"],
    responses={
        **AUTH_RESPONSES,
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ErrorResponse,
            "description": "The City Blueprint dataset is not available on the server",
        },
    },
)

Latitude = Annotated[float, Query(ge=-90, le=90, allow_inf_nan=False)]
Longitude = Annotated[float, Query(ge=-180, le=180, allow_inf_nan=False)]
# Layers are immutable for a dataset version: clients revalidate with the ETag.
LAYER_CACHE_CONTROL = "private, max-age=300, must-revalidate"


@router.get("", summary="City, districts and the layer catalogue")
def city(user: CurrentUser, blueprint: Blueprint) -> dict[str, Any]:
    return blueprint.summary()


@router.get(
    "/layers/{layer_id}",
    summary="One layer as a GeoJSON FeatureCollection (EPSG:4326)",
    description="`compact=true` keeps only the properties a map needs to draw, label and "
    "search (id, feature_type, name, district_id, category...). Send If-None-Match with the "
    "ETag to get 304 when the dataset has not changed.",
    response_class=Response,
    responses={
        status.HTTP_200_OK: {"content": {"application/geo+json": {}}},
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "No such layer"},
    },
)
def layer(
    layer_id: str,
    request: Request,
    user: CurrentUser,
    blueprint: Blueprint,
    compact: bool = False,
) -> Response:
    etag = f'"{blueprint.version_tag}-{layer_id}-{int(compact)}"'
    headers = {"ETag": etag, "Cache-Control": LAYER_CACHE_CONTROL}
    if layer_id not in blueprint.layers:
        raise NotFoundError(f"No City Blueprint layer {layer_id!r}.", code="layer_not_found")
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    body = blueprint.layer_bytes(layer_id, compact=compact)
    return Response(content=body, media_type="application/geo+json", headers=headers)


@router.get("/features/{feature_id}", summary="One feature and the features it links to by ID")
def feature(feature_id: str, user: CurrentUser, blueprint: Blueprint) -> dict[str, Any]:
    found = blueprint.feature(feature_id)
    if found is None:
        raise NotFoundError(f"No City Blueprint feature {feature_id!r}.", code="feature_not_found")
    return {
        "feature": found,
        "linked_features": [r.as_dict() for r in blueprint.linked(feature_id)],
    }


@router.get(
    "/locate",
    summary="Check a point against the city boundary; district and nearest road",
    description="Use before submitting a report: `inside_city` false means the server will "
    "refuse the location.",
)
def locate(
    user: CurrentUser, blueprint: Blueprint, latitude: Latitude, longitude: Longitude
) -> dict[str, Any]:
    return blueprint.locate(longitude, latitude).as_dict()


@router.get("/search", summary="Roads, places and infrastructure by name or ID")
def search(
    user: CurrentUser,
    blueprint: Blueprint,
    q: Annotated[str, Query(min_length=1, max_length=100)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    layer: Annotated[list[str] | None, Query(description="Only these layer IDs")] = None,
) -> dict[str, Any]:
    items = blueprint.search(q, limit=limit, layer_ids=set(layer) if layer else None)
    return {"query": q, "items": items}


@router.get(
    "/context",
    summary="Infrastructure and important places around a point (for assessment)",
    description="Nearby features by layer group with straight-line distances, features linked "
    "by IDs stored in the dataset, and schools, hospitals, hotels, parks and other places in "
    "`place_radius_m`. Proximity is never a confirmed dependency or impact.",
)
def context(
    user: CurrentUser,
    blueprint: Blueprint,
    latitude: Latitude,
    longitude: Longitude,
    department: DepartmentCode | None = None,
    radius_m: Annotated[float, Query(gt=0, le=2000)] = 250,
    place_radius_m: Annotated[float, Query(gt=0, le=5000)] = 1000,
) -> dict[str, Any]:
    return blueprint.context(
        longitude,
        latitude,
        department_code=department.value if department else None,
        radius_m=radius_m,
        place_radius_m=place_radius_m,
    )


@router.get(
    "/incidents/{incident_id}/context",
    summary="City Blueprint context of an incident you may see",
    description="The association stored when the incident was submitted, plus the current "
    "infrastructure and places around its location. Prepared for the coordinating "
    "architecture; nothing here is a confirmed impact.",
    responses={
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "No such incident"}
    },
)
def incident_context(
    incident_id: uuid.UUID,
    user: CurrentUser,
    session: DbSession,
    blueprint: Blueprint,
    radius_m: Annotated[float, Query(gt=0, le=2000)] = 250,
    place_radius_m: Annotated[float, Query(gt=0, le=5000)] = 1000,
) -> dict[str, Any]:
    incident = incident_service.get_visible(session, user, incident_id)
    point = to_shape(incident.location)
    department = incident.department.code.value if incident.department else None
    result = blueprint.context(
        point.x,
        point.y,
        department_code=department,
        radius_m=radius_m,
        place_radius_m=place_radius_m,
        extra_feature_ids=[f for f in incident.city_feature_ids or [] if f in blueprint.features],
    )
    return {
        "incident_id": str(incident.id),
        "incident_number": incident.incident_number,
        "department": department,
        "incident_type": incident.incident_type,
        "location_source": incident.location_source,
        "city_district_id": incident.city_district_id,
        "city_feature_ids": list(incident.city_feature_ids or []),
        "stored_reference": incident.city_reference,
        "context": result,
    }
