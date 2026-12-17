"""Shared FastAPI dependencies."""

import uuid
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Query, Request, status

from app.core.config import Settings
from app.models.enums import DepartmentCode, IncidentLifecycle, IncidentStatus, Severity
from app.schemas.common import ErrorResponse
from app.services import incident_service
from app.services.incident_service import MAX_RADIUS_M, IncidentFilters


def get_app_settings(request: Request) -> Settings:
    """The settings the running app was created with (see `create_app`)."""
    return request.app.state.settings


SettingsDep = Annotated[Settings, Depends(get_app_settings)]

INVALID_FILTERS = {
    status.HTTP_422_UNPROCESSABLE_CONTENT: {
        "model": ErrorResponse,
        "description": "Invalid or contradictory filters (dates, statuses, location)",
    }
}


def incident_filters(
    default_lifecycle: IncidentLifecycle,
) -> Callable[..., IncidentFilters]:
    """A dependency reading the incident filters shared by GET /incidents and GET
    /decision-agent/incidents from the query string. Repeat a list parameter to match any of
    its values (`?status=REPORTED&status=VERIFIED`)."""

    def dependency(
        lifecycle: Annotated[
            IncidentLifecycle | None,
            Query(
                description="PENDING (REPORTED, UNDER_REVIEW), ACTIVE (VERIFIED to "
                "IN_PROGRESS), UNRESOLVED (both), CLOSED (RESOLVED, REJECTED, CLOSED) or ALL. "
                f"Default: {default_lifecycle}, or ALL when `status` is given."
            ),
        ] = None,
        statuses: Annotated[
            list[IncidentStatus] | None,
            Query(alias="status", description="Only these statuses"),
        ] = None,
        department_id: Annotated[
            list[uuid.UUID] | None, Query(description="Only these departments (by ID)")
        ] = None,
        department: Annotated[
            list[DepartmentCode] | None,
            Query(description="Only these departments (by code: WATER, ROADS, ...)"),
        ] = None,
        severity: Annotated[list[Severity] | None, Query(description="Only these")] = None,
        reported_from: Annotated[
            str | None,
            Query(
                description="Reported at or after: an ISO 8601 date-time, or a date "
                "(YYYY-MM-DD, from the start of that UTC day)",
                examples=["2026-12-01", "2026-12-01T06:30:00Z"],
            ),
        ] = None,
        reported_to: Annotated[
            str | None,
            Query(
                description="Reported at or before: an ISO 8601 date-time, or a date "
                "(YYYY-MM-DD, to the end of that UTC day)",
                examples=["2026-12-17"],
            ),
        ] = None,
        bbox: Annotated[
            str | None,
            Query(
                description="Incidents whose point or area meets this box: "
                "min_lon,min_lat,max_lon,max_lat (EPSG:4326)",
                examples=["80.25,13.05,80.27,13.07"],
            ),
        ] = None,
        latitude: Annotated[float | None, Query(ge=-90, le=90)] = None,
        longitude: Annotated[float | None, Query(ge=-180, le=180)] = None,
        radius_m: Annotated[
            float | None,
            Query(
                gt=0,
                le=MAX_RADIUS_M,
                description="With latitude and longitude: incidents whose point or area is "
                "within this distance",
            ),
        ] = None,
    ) -> IncidentFilters:
        statuses = statuses or []
        return IncidentFilters.build(
            lifecycle=lifecycle or (IncidentLifecycle.ALL if statuses else default_lifecycle),
            statuses=statuses,
            department_ids=department_id or [],
            departments=department or [],
            severities=severity or [],
            reported_from=(
                incident_service.time_bound(reported_from, name="reported_from", end_of_day=False)
                if reported_from is not None
                else None
            ),
            reported_to=(
                incident_service.time_bound(reported_to, name="reported_to", end_of_day=True)
                if reported_to is not None
                else None
            ),
            bbox=bbox,
            latitude=latitude,
            longitude=longitude,
            radius_m=radius_m,
        )

    return dependency
