"""Verifications, action plans, approvals, tasks and task progress updates."""

import uuid
from datetime import datetime
from typing import Any, Literal, Self

from pydantic import AwareDatetime, Field, model_validator

from app.models.enums import (
    ActionPlanStatus,
    ApprovalDecision,
    Priority,
    TaskStatus,
    TaskUpdateType,
    VerificationReferenceType,
    VerificationStatus,
)
from app.schemas.base import CategoryCode, InputSchema, Label255, LongText, ResponseSchema, Title
from app.schemas.geo import PointFromDB, PointGeometry

# ---------------------------------------------------------------------- verifications


class VerificationCreate(InputSchema):
    """A request to check something on site. It always starts PENDING."""

    reference_type: VerificationReferenceType
    reference_id: uuid.UUID
    department_id: uuid.UUID
    request_notes: LongText | None = None


class VerificationUpdate(InputSchema):
    """Records the verifier's decision. The verifier and time come from the request context."""

    verification_status: Literal["VERIFIED", "REJECTED", "NEEDS_MORE_INFORMATION"]
    verification_notes: LongText | None = None
    evidence_metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _explain_negative_outcomes(self) -> Self:
        if self.verification_status != "VERIFIED" and not self.verification_notes:
            raise ValueError("Explain what was found when the outcome is not VERIFIED.")
        return self


class VerificationResponse(ResponseSchema):
    id: uuid.UUID
    reference_type: VerificationReferenceType
    reference_id: uuid.UUID
    department_id: uuid.UUID
    requested_by: uuid.UUID | None
    verified_by: uuid.UUID | None
    verification_status: VerificationStatus
    request_notes: str | None
    verification_notes: str | None
    evidence_metadata: dict[str, Any]
    requested_at: datetime
    verified_at: datetime | None


# ----------------------------------------------------------------------- action plans


class ActionPlanCreate(InputSchema):
    """A plan for exactly one incident or one piece of planned work. It starts
    PENDING_APPROVAL; generating it does not approve it."""

    incident_id: uuid.UUID | None = None
    planned_work_id: uuid.UUID | None = None
    title: Title
    description: LongText

    @model_validator(mode="after")
    def _exactly_one_subject(self) -> Self:
        if (self.incident_id is None) == (self.planned_work_id is None):
            raise ValueError("Give exactly one of incident_id or planned_work_id.")
        return self


class ActionPlanUpdate(InputSchema):
    """Content edits. Status changes only through approvals and workflow actions."""

    title: Title | None = None
    description: LongText | None = None


class ActionPlanResponse(ResponseSchema):
    id: uuid.UUID
    plan_number: str
    incident_id: uuid.UUID | None
    planned_work_id: uuid.UUID | None
    title: str
    description: str
    status: ActionPlanStatus
    version: int
    approved_by: uuid.UUID | None
    approved_at: datetime | None
    generated_at: datetime
    updated_at: datetime


# -------------------------------------------------------------------------- approvals


class ApprovalCreate(InputSchema):
    """Requests a review of a plan, optionally naming the reviewer. Starts PENDING."""

    action_plan_id: uuid.UUID
    reviewed_by: uuid.UUID | None = None


class ApprovalUpdate(InputSchema):
    """Records the reviewer's decision. Rejections and change requests need comments."""

    decision: Literal["APPROVED", "REJECTED", "MODIFICATION_REQUESTED"]
    comments: LongText | None = None

    @model_validator(mode="after")
    def _explain_negative_decisions(self) -> Self:
        if self.decision != "APPROVED" and not self.comments:
            raise ValueError("Comments are required when rejecting or requesting changes.")
        return self


class ApprovalResponse(ResponseSchema):
    id: uuid.UUID
    action_plan_id: uuid.UUID
    reviewed_by: uuid.UUID | None
    decision: ApprovalDecision
    comments: str | None
    created_at: datetime
    reviewed_at: datetime | None


# ------------------------------------------------------------------------------ tasks


class TaskCreate(InputSchema):
    action_plan_id: uuid.UUID | None = None
    assigned_to: uuid.UUID
    department_id: uuid.UUID
    title: Title
    description: LongText
    location: PointGeometry | None = None
    location_description: Label255 | None = None
    priority: Priority = Priority.MEDIUM
    due_at: AwareDatetime | None = None


class TaskUpdate(InputSchema):
    """Assignment and content edits. Status changes are workflow actions (later phases)."""

    assigned_to: uuid.UUID | None = None
    title: Title | None = None
    description: LongText | None = None
    location: PointGeometry | None = None
    location_description: Label255 | None = None
    priority: Priority | None = None
    due_at: AwareDatetime | None = None


class TaskResponse(ResponseSchema):
    id: uuid.UUID
    action_plan_id: uuid.UUID | None
    assigned_to: uuid.UUID
    department_id: uuid.UUID
    title: str
    description: str
    location: PointFromDB | None
    location_description: str | None
    status: TaskStatus
    priority: Priority
    progress: int
    due_at: datetime | None
    assigned_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class TaskProgressUpdateCreate(InputSchema):
    """A timeline entry. The author comes from the signed-in user."""

    update_type: TaskUpdateType
    note: LongText
    progress: int | None = Field(default=None, ge=0, le=100)
    detail: CategoryCode | None = None

    @model_validator(mode="after")
    def _progress_given(self) -> Self:
        if self.update_type == TaskUpdateType.PROGRESS and self.progress is None:
            raise ValueError("progress is required for PROGRESS updates.")
        return self


class TaskProgressUpdateResponse(ResponseSchema):
    id: uuid.UUID
    task_id: uuid.UUID
    author_id: uuid.UUID
    update_type: TaskUpdateType
    note: str
    progress: int | None
    detail: str | None
    created_at: datetime
