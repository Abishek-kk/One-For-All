"""Planned-work conflict detection (app.services.work_conflict_service): requests and responses."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, StringConstraints

from app.models.enums import (
    ConflictCertainty,
    ConflictEventType,
    ConflictResolution,
    ConflictStatus,
    ConflictType,
    PlannedWorkStatus,
    Severity,
)
from app.schemas.base import InputSchema

Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=2000)]
OptionalNote = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
Association = Literal["DECLARED", "INSIDE_ZONE", "NEAR"]


class DetectRequest(InputSchema):
    """Leave work_id out for a city-wide run (central administrators)."""

    work_id: uuid.UUID | None = None


class AcknowledgeRequest(InputSchema):
    note: OptionalNote | None = None


class ResolveRequest(InputSchema):
    resolution: ConflictResolution
    note: Reason
    alternative_id: Annotated[str, StringConstraints(pattern=r"^ALT[0-9]{1,3}$")] | None = None


class DecisionRequest(InputSchema):
    """Dismiss (why it is not a real conflict) or reopen (why it needs another look)."""

    note: Reason


class ConflictWork(BaseModel):
    id: uuid.UUID
    reference: str
    title: str
    department: str
    department_id: uuid.UUID | None = None
    status: PlannedWorkStatus
    planned_start: datetime
    planned_end: datetime
    # False when the work is still IN_PROGRESS after its planned end.
    end_known: bool
    work_type: str
    coordination_requirements: list[str]
    location: dict[str, float] | None
    has_zone: bool
    # Not started yet: its schedule can still change.
    movable: bool


class ConflictAsset(BaseModel):
    id: uuid.UUID | None
    reference: str | None
    name: str | None
    category: str
    department: str
    data_source: str
    association_a: Association | None
    distance_a_m: float | None
    association_b: Association | None
    distance_b_m: float | None
    # Another department's non-public asset: identity withheld from this reader.
    restricted: bool = False


class ConflictGround(BaseModel):
    type: ConflictType
    certainty: ConflictCertainty
    basis: str
    explanation: str
    evidence: list[str]
    not_confirmed_because: list[str]
    caveats: list[str]
    data_basis: Literal["REAL", "SIMULATED", "MIXED"] | None
    assets: list[ConflictAsset]
    dependency: dict[str, Any] | None


class ConflictTime(BaseModel):
    relation: Literal["OVERLAP", "SEQUENCE"]
    start: datetime | None
    end: datetime | None
    end_known: bool
    ongoing: bool
    gap_hours: float | None


class ConflictAlternative(BaseModel):
    alternative_id: str
    kind: Literal["RESCHEDULE_AFTER", "RESCHEDULE_BEFORE", "COMBINE"]
    work_id: uuid.UUID | None
    work_reference: str
    current_start: datetime | None
    current_end: datetime | None
    proposed_start: datetime
    proposed_end: datetime
    shift_hours: float | None
    reason: str
    checked_against: list[str]
    caveats: list[str]


class ConflictExplanation(BaseModel):
    summary: str
    why: list[str]
    unconfirmed_because: list[str]
    proximity_note: str | None


class SeverityPoint(BaseModel):
    rule: str
    points: int
    detail: str


class ConflictEventOut(BaseModel):
    event_type: ConflictEventType
    from_status: ConflictStatus | None
    to_status: ConflictStatus
    actor_id: uuid.UUID | None
    note: str | None
    detail: dict[str, Any]
    created_at: datetime


class ConflictOut(BaseModel):
    conflict_id: uuid.UUID
    certainty: ConflictCertainty
    status: ConflictStatus
    severity: Severity
    severity_points: list[SeverityPoint]
    conflict_types: list[ConflictType]
    confirmed_types: list[ConflictType]
    cross_department: bool
    uses_simulated_data: bool
    works: list[ConflictWork]
    time: ConflictTime
    distance_m: float | None
    grounds: list[ConflictGround]
    explanation: ConflictExplanation
    alternatives: list[ConflictAlternative]
    alternatives_note: str | None
    first_detected_at: datetime
    last_detected_at: datetime
    detection_count: int
    status_changed_at: datetime | None
    status_changed_by: uuid.UUID | None
    status_note: str | None
    resolution: ConflictResolution | None
    chosen_alternative: str | None
    rules_version: str
    execution_status: Literal["NOT_EXECUTED"]
    events: list[ConflictEventOut] | None = None


class ConflictList(BaseModel):
    items: list[ConflictOut]
    total: int
    limit: int
    offset: int


class DetectionOut(BaseModel):
    scope: Literal["CITY", "WORK"]
    work_id: uuid.UUID | None
    detected_at: datetime
    activities_checked: int
    pairs_compared: int
    works_without_location: list[str]
    schedule_passed: list[str]
    # new, updated, reopened, unchanged, cleared, confirmed, potential
    counts: dict[str, int]
    conflicts: list[ConflictOut]
    # Conflicts found in this run that involve works outside the caller's scope.
    not_visible: int
    notes: list[str]
