"""Field tasks created from approved action plans, and their progress timeline."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import DepartmentCode, Priority, TaskStatus, TaskUpdateType


class PersonRef(BaseModel):
    id: uuid.UUID
    full_name: str
    employee_id: str


class TaskOut(BaseModel):
    id: uuid.UUID
    title: str
    description: str
    status: TaskStatus
    priority: Priority
    progress: int
    department: DepartmentCode
    assignee: PersonRef
    action_plan_id: uuid.UUID | None
    plan_number: str | None
    plan_action_id: str | None
    subject_reference: str | None
    latitude: float | None
    longitude: float | None
    location_description: str | None
    due_at: datetime | None
    assigned_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    updated_at: datetime
    last_update: str | None = None


class TaskList(BaseModel):
    items: list[TaskOut]
    total: int
    limit: int
    offset: int


class TaskCreate(BaseModel):
    action_plan_id: uuid.UUID
    action_id: str = Field(min_length=1, max_length=20, description="The plan action, e.g. A01")
    assigned_to: uuid.UUID = Field(description="A field worker of the action's department")
    priority: Priority | None = Field(
        default=None, description="Default: from the action's priority"
    )
    due_at: datetime | None = Field(default=None, description="Default: the action's target")


class TaskReassign(BaseModel):
    assigned_to: uuid.UUID
    reason: str = Field(min_length=3, max_length=1000)


class TaskUpdateIn(BaseModel):
    """A worker's entry. `status` moves the task (ACCEPTED, IN_PROGRESS, BLOCKED, COMPLETED);
    `progress` is 0-100."""

    update_type: TaskUpdateType = TaskUpdateType.PROGRESS
    note: str = Field(min_length=1, max_length=2000)
    progress: int | None = Field(default=None, ge=0, le=100)
    status: Literal["ACCEPTED", "IN_PROGRESS", "BLOCKED", "COMPLETED"] | None = None
    detail: str | None = Field(default=None, max_length=64)


class TaskUpdateOut(BaseModel):
    id: uuid.UUID
    update_type: TaskUpdateType
    note: str
    progress: int | None
    detail: str | None
    author: PersonRef
    created_at: datetime


class FieldWorkerOut(BaseModel):
    id: uuid.UUID
    full_name: str
    employee_id: str
    department: DepartmentCode
    open_tasks: int
