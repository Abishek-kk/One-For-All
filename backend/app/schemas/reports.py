"""Request and response bodies of the incident and planned-work APIs (Phase 05).

Requests take GPS as plain `latitude` / `longitude` (what a phone reports). They also accept
the values the mobile app's forms hold, so the client needs no lookup tables:

* `department`: a code (`WATER`) or the app's display name (`Water Management`), instead of
  `department_id`.
* Enum values in any case (`critical`, `road_closure`).
* Category IDs as written in the app (`water-pipeline-leakage` -> `WATER_PIPELINE_LEAKAGE`).
* Planned work: `expected_duration` (the app's option) instead of `planned_end`.

Reporter, submitter, status, numbers and timestamps are never read from the request.
"""

import uuid
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Annotated, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    Field,
    StringConstraints,
    computed_field,
    model_validator,
)

from app.models.enums import (
    CoordinationRequirement,
    DepartmentCode,
    IncidentSituation,
    IncidentStatus,
    PlannedWorkStatus,
    Severity,
)
from app.schemas.base import CategoryCode, InputSchema, Label255, LongText, ResponseSchema, Title
from app.schemas.incident import IncidentResponse, PlannedWorkResponse


def _to_code(value: object) -> object:
    """'water-pipeline-leakage' / 'critical' / 'road closure' -> upper-case code."""
    if isinstance(value, str):
        return value.strip().upper().replace("-", "_").replace(" ", "_")
    return value


def _codes(value: object) -> object:
    return [_to_code(item) for item in value] if isinstance(value, list) else value


Code = Annotated[CategoryCode, BeforeValidator(_to_code)]
Latitude = Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
Longitude = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]
Accuracy = Annotated[float, Field(ge=0, le=100_000, allow_inf_nan=False)]
MimeType = Annotated[
    str,
    BeforeValidator(lambda v: v.strip().lower() if isinstance(v, str) else v),
    StringConstraints(pattern=r"^[a-z]+/[a-z0-9.+-]+$", max_length=100),
]
DepartmentRefText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class EvidenceReference(InputSchema):
    """A photo already stored elsewhere. Only the reference and metadata are saved; file
    upload is a later phase."""

    file_url: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2048)
    ]
    file_type: MimeType = "image/jpeg"
    file_size: int = Field(gt=0)
    captured_at: AwareDatetime | None = None
    description: LongText | None = None


class _Submission(InputSchema):
    title: Title
    description: LongText
    department_id: uuid.UUID | None = None
    department: DepartmentRefText | None = Field(
        default=None,
        description="Department code (WATER) or name (Water Management), instead of department_id.",
    )
    location_description: Label255 | None = None
    location_accuracy_m: Accuracy | None = None
    evidence: list[EvidenceReference] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def _one_department(self) -> Self:
        if (self.department_id is None) == (self.department is None):
            raise ValueError("Give exactly one of department_id or department.")
        return self


def _check_point(latitude: float | None, longitude: float | None) -> None:
    if (latitude is None) != (longitude is None):
        raise ValueError("Give both latitude and longitude, or neither.")
    if latitude == 0 and longitude == 0:
        raise ValueError("Latitude 0, longitude 0 is not a real GPS fix.")


class IncidentSubmit(_Submission):
    incident_type: Code
    severity: Annotated[Severity, BeforeValidator(_to_code)]
    situation: Annotated[IncidentSituation | None, BeforeValidator(_to_code)] = None
    # Required. With the City Blueprint, the point the worker picked on the simulated city map
    # (checked against the city boundary); otherwise a GPS fix.
    latitude: Latitude
    longitude: Longitude
    selected_feature_id: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Z0-9][A-Z0-9_-]{1,63}$")
        ]
        | None
    ) = Field(
        default=None,
        description="City Blueprint feature the worker picked on the map (e.g. WP-0100). It "
        "must exist and lie near the reported point.",
    )

    @model_validator(mode="after")
    def _valid_point(self) -> Self:
        _check_point(self.latitude, self.longitude)
        return self


class ExpectedDuration(StrEnum):
    """The planned-work form's duration options, and the window each is booked as."""

    UNDER_1H = "under_1h"
    H1_4 = "1_4h"
    H4_8 = "4_8h"
    ABOUT_1D = "about_1d"
    MULTI_DAY = "multi_day"


EXPECTED_DURATION_HOURS = {
    ExpectedDuration.UNDER_1H: 1,
    ExpectedDuration.H1_4: 4,
    ExpectedDuration.H4_8: 8,
    ExpectedDuration.ABOUT_1D: 24,
    ExpectedDuration.MULTI_DAY: 72,
}


class PlannedWorkSubmit(_Submission):
    work_type: Code
    # Optional: planned work may be submitted away from the site.
    latitude: Latitude | None = None
    longitude: Longitude | None = None
    location_description: Label255
    planned_start: AwareDatetime
    planned_end: AwareDatetime | None = None
    expected_duration: ExpectedDuration | None = Field(
        default=None, description="Instead of planned_end: the app's duration option."
    )
    coordination_requirements: Annotated[list[CoordinationRequirement], BeforeValidator(_codes)] = (
        Field(default_factory=list)
    )
    notes: LongText | None = None

    @model_validator(mode="after")
    def _valid(self) -> Self:
        _check_point(self.latitude, self.longitude)
        if (self.planned_end is None) == (self.expected_duration is None):
            raise ValueError("Give exactly one of planned_end or expected_duration.")
        end = self.planned_end
        if end is None and self.expected_duration is not None:
            end = self.planned_start + timedelta(
                hours=EXPECTED_DURATION_HOURS[self.expected_duration]
            )
            self.planned_end = end
        if end is not None and end <= self.planned_start:
            raise ValueError("planned_end must be later than planned_start.")
        self.coordination_requirements = list(dict.fromkeys(self.coordination_requirements))
        return self


class IncidentStatusUpdate(InputSchema):
    status: Annotated[IncidentStatus, BeforeValidator(_to_code)]
    note: LongText | None = Field(default=None, description="Reason, kept in the audit log.")


class PlannedWorkStatusUpdate(InputSchema):
    status: Annotated[PlannedWorkStatus, BeforeValidator(_to_code)]
    note: LongText | None = Field(default=None, description="Reason, kept in the audit log.")


# ---------------------------------------------------------------------------- responses


class DepartmentRef(ResponseSchema):
    id: uuid.UUID
    code: DepartmentCode
    name: str


class EvidenceOut(ResponseSchema):
    id: uuid.UUID
    file_url: str
    file_type: str
    file_size: int
    captured_at: datetime | None
    uploaded_at: datetime


class IncidentOut(IncidentResponse):
    department: DepartmentRef
    evidence: list[EvidenceOut]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def latitude(self) -> float:
        return self.location.coordinates[1]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def longitude(self) -> float:
        return self.location.coordinates[0]


class PlannedWorkOut(PlannedWorkResponse):
    department: DepartmentRef
    evidence: list[EvidenceOut]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def latitude(self) -> float | None:
        return self.location.coordinates[1] if self.location else None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def longitude(self) -> float | None:
        return self.location.coordinates[0] if self.location else None


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int
