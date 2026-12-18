"""Incidents and planned work: the two kinds of report submitted from the field."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Self

from pydantic import AwareDatetime, BeforeValidator, Field, model_validator

from app.models.enums import (
    CoordinationRequirement,
    IncidentSituation,
    IncidentStatus,
    PlannedWorkStatus,
    Priority,
    Severity,
)
from app.schemas.base import CategoryCode, InputSchema, Label255, LongText, ResponseSchema, Title
from app.schemas.geo import Geometry, GeometryFromDB, PointFromDB, PointGeometry

# -------------------------------------------------------------------------- incidents


class IncidentCreate(InputSchema):
    """The reporter comes from the signed-in user, not the request body. Status starts
    REPORTED and priority is set by coordinators."""

    title: Title
    description: LongText
    incident_type: CategoryCode
    department_id: uuid.UUID
    severity: Severity
    situation: IncidentSituation | None = None
    location: PointGeometry
    location_description: Label255 | None = None
    geometry: Geometry | None = None


class IncidentUpdate(InputSchema):
    """Descriptive changes. Status changes go through workflow actions (later phases)."""

    title: Title | None = None
    description: LongText | None = None
    incident_type: CategoryCode | None = None
    severity: Severity | None = None
    priority: Priority | None = None
    situation: IncidentSituation | None = None
    location_description: Label255 | None = None
    geometry: Geometry | None = None


class IncidentResponse(ResponseSchema):
    id: uuid.UUID
    incident_number: str
    title: str
    description: str
    incident_type: str
    department_id: uuid.UUID
    reported_by: uuid.UUID | None
    status: IncidentStatus
    severity: Severity
    priority: Priority
    situation: IncidentSituation | None
    location: PointFromDB
    location_description: str | None
    geometry: GeometryFromDB | None
    reported_at: datetime
    updated_at: datetime
    resolved_at: datetime | None
    # City Blueprint (simulated city map) references; empty for older incidents.
    location_source: str | None = None
    city_district_id: str | None = None
    city_feature_ids: Annotated[list[str], BeforeValidator(lambda v: v or [])] = Field(
        default_factory=list
    )
    city_reference: dict[str, Any] | None = None


# ----------------------------------------------------------------------- planned work


def _check_window(start: datetime | None, end: datetime | None) -> None:
    if start is not None and end is not None and end <= start:
        raise ValueError("planned_end must be later than planned_start.")


class PlannedWorkCreate(InputSchema):
    title: Title
    description: LongText
    department_id: uuid.UUID
    work_type: CategoryCode
    location: PointGeometry | None = None
    location_description: Label255
    geometry: Geometry | None = None
    planned_start: AwareDatetime
    planned_end: AwareDatetime
    coordination_requirements: list[CoordinationRequirement] = Field(default_factory=list)
    notes: LongText | None = None

    @model_validator(mode="after")
    def _valid_window(self) -> Self:
        _check_window(self.planned_start, self.planned_end)
        self.coordination_requirements = list(dict.fromkeys(self.coordination_requirements))
        return self


class PlannedWorkUpdate(InputSchema):
    """When only one end of the window changes, the service must check it against the
    stored other end; the database constraint is the final guard."""

    title: Title | None = None
    description: LongText | None = None
    work_type: CategoryCode | None = None
    location: PointGeometry | None = None
    location_description: Label255 | None = None
    geometry: Geometry | None = None
    planned_start: AwareDatetime | None = None
    planned_end: AwareDatetime | None = None
    coordination_requirements: list[CoordinationRequirement] | None = None
    notes: LongText | None = None

    @model_validator(mode="after")
    def _valid_window(self) -> Self:
        _check_window(self.planned_start, self.planned_end)
        return self


class PlannedWorkResponse(ResponseSchema):
    id: uuid.UUID
    work_number: str
    title: str
    description: str
    department_id: uuid.UUID
    submitted_by: uuid.UUID
    work_type: str
    location: PointFromDB | None
    location_description: str
    geometry: GeometryFromDB | None
    planned_start: datetime
    planned_end: datetime
    coordination_requirements: list[CoordinationRequirement]
    notes: str | None
    status: PlannedWorkStatus
    created_at: datetime
    updated_at: datetime
