"""Request-time access to the City Blueprint, and the location rules for reports.

Rules for a submitted point (incidents always, planned work when it has a point):

* With CITY_BLUEPRINT_ENFORCE_BOUNDARY (the default), the point must lie inside the city
  boundary. A point outside is refused with 422 `location_outside_city`; if the blueprint
  cannot be read, submissions are refused with 503 rather than accepted unchecked.
* Without enforcement, a point inside the city is still associated with the blueprint; a
  point outside is stored as before (location_source GPS).

The device's GPS position is never substituted for the point the worker selected: the server
only checks and annotates the coordinates it is given.
"""

from typing import Annotated

from fastapi import Depends, Request, status

from app.blueprint.dataset import BlueprintError, CityBlueprint, load_blueprint
from app.core.config import Settings
from app.core.exceptions import AppError, UnprocessableError
from app.core.logging import get_logger

logger = get_logger(__name__)

# How far a feature the worker picked may lie from the reported point.
MAX_SELECTED_FEATURE_DISTANCE_M = 250.0


class CityBlueprintUnavailableError(AppError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "city_blueprint_unavailable"


def blueprint_for(settings: Settings) -> CityBlueprint | None:
    try:
        return load_blueprint(settings.city_blueprint_dir)
    except BlueprintError as exc:
        logger.warning("City Blueprint unavailable", extra={"reason": str(exc)})
        return None


def get_optional_blueprint(request: Request) -> CityBlueprint | None:
    return blueprint_for(request.app.state.settings)


def get_blueprint(
    blueprint: Annotated[CityBlueprint | None, Depends(get_optional_blueprint)],
) -> CityBlueprint:
    if blueprint is None:
        raise CityBlueprintUnavailableError(
            "The City Blueprint dataset could not be loaded on the server."
        )
    return blueprint


OptionalBlueprint = Annotated[CityBlueprint | None, Depends(get_optional_blueprint)]
Blueprint = Annotated[CityBlueprint, Depends(get_blueprint)]


def gate_point(
    settings: Settings,
    blueprint: CityBlueprint | None,
    latitude: float | None,
    longitude: float | None,
    *,
    selected_feature_id: str | None = None,
) -> CityBlueprint | None:
    """Apply the location rules. Returns the blueprint when the point should be associated
    with it (point inside the city), else None."""
    if latitude is None or longitude is None:
        return None
    enforce = settings.CITY_BLUEPRINT_ENFORCE_BOUNDARY
    if blueprint is None:
        if enforce:
            raise CityBlueprintUnavailableError(
                "Locations cannot be checked because the City Blueprint dataset is not "
                "available on the server. Try again later."
            )
        if selected_feature_id is not None:
            raise UnprocessableError(
                "selected_feature_id needs the City Blueprint, which is not available.",
                code="invalid_city_feature",
            )
        return None
    if not blueprint.contains(longitude, latitude):
        if enforce:
            raise UnprocessableError(
                f"The location ({latitude:.6f}, {longitude:.6f}) is outside the "
                f"{blueprint.city_name} city boundary. Select a point on the city map.",
                code="location_outside_city",
            )
        if selected_feature_id is not None:
            raise UnprocessableError(
                "selected_feature_id is only accepted for a point inside the city.",
                code="invalid_city_feature",
            )
        return None
    if selected_feature_id is not None:
        nearby = blueprint.nearby(
            longitude,
            latitude,
            [blueprint.features[selected_feature_id].layer_id]
            if selected_feature_id in blueprint.features
            else [],
            radius_m=MAX_SELECTED_FEATURE_DISTANCE_M,
            limit=10_000,
        )
        if not any(ref.feature_id == selected_feature_id for ref in nearby):
            raise UnprocessableError(
                f"{selected_feature_id} is not a City Blueprint feature within "
                f"{MAX_SELECTED_FEATURE_DISTANCE_M:.0f} m of the location.",
                code="invalid_city_feature",
            )
    return blueprint
