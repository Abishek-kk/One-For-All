"""Field tasks from approved action plans.

Administrators (task:assign) create, reassign and monitor tasks in their scope: a department
administrator within their department, a central administrator everywhere. Field workers
(task:read_assigned, task:update_progress) read and update only their own tasks, from the
mobile app.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.v1.endpoints.auth import AUTH_RESPONSES
from app.auth.dependencies import CurrentUser, require_permissions
from app.core.security import AuthenticatedUser, Permission
from app.db.session import DbSession
from app.models.enums import DepartmentCode, TaskStatus
from app.schemas.common import ErrorResponse
from app.schemas.task import (
    FieldWorkerOut,
    TaskCreate,
    TaskList,
    TaskOut,
    TaskReassign,
    TaskUpdateIn,
    TaskUpdateOut,
)
from app.services import task_service as service

router = APIRouter(
    prefix="/tasks",
    tags=["Tasks"],
    responses={
        **AUTH_RESPONSES,
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Not found"},
    },
)
workers_router = APIRouter(prefix="/users", tags=["Tasks"], responses=AUTH_RESPONSES)

Assigner = Annotated[AuthenticatedUser, Depends(require_permissions(Permission.TASK_ASSIGN))]


def _out(session: DbSession, task: object) -> TaskOut:
    return TaskOut.model_validate(service.task_response(session, task))  # type: ignore[arg-type]


@router.get(
    "", summary="Tasks in your scope (field workers: your own), most recently changed first"
)
def list_tasks(
    user: CurrentUser,
    session: DbSession,
    status_filter: Annotated[
        list[TaskStatus] | None, Query(alias="status", description="Repeatable")
    ] = None,
    action_plan_id: uuid.UUID | None = None,
    assigned_to: uuid.UUID | None = None,
    mine: bool = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TaskList:
    rows, total = service.listing(
        session,
        user,
        statuses=tuple(status_filter or ()),
        action_plan_id=action_plan_id,
        assigned_to=assigned_to,
        mine=mine,
        limit=limit,
        offset=offset,
    )
    return TaskList(
        items=[_out(session, row) for row in rows], total=total, limit=limit, offset=offset
    )


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    summary="Create and assign a task from an approved plan action",
    responses={
        status.HTTP_409_CONFLICT: {
            "model": ErrorResponse,
            "description": "`plan_not_approved` or `task_exists`",
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ErrorResponse,
            "description": "`invalid_assignee` or `action_not_executable`",
        },
    },
)
def create_task(body: TaskCreate, user: Assigner, session: DbSession) -> TaskOut:
    task = service.create(
        session,
        user,
        action_plan_id=body.action_plan_id,
        action_id=body.action_id,
        assigned_to=body.assigned_to,
        priority=body.priority,
        due_at=body.due_at,
    )
    return _out(session, task)


@router.get("/{task_id}", summary="One task")
def get_task(task_id: uuid.UUID, user: CurrentUser, session: DbSession) -> TaskOut:
    return _out(session, service.get(session, user, task_id))


@router.patch("/{task_id}/assignee", summary="Reassign a task (reason required)")
def reassign_task(
    task_id: uuid.UUID, body: TaskReassign, user: Assigner, session: DbSession
) -> TaskOut:
    return _out(session, service.reassign(session, user, task_id, body.assigned_to, body.reason))


@router.get("/{task_id}/updates", summary="The task's timeline, oldest first")
def task_updates(task_id: uuid.UUID, user: CurrentUser, session: DbSession) -> list[TaskUpdateOut]:
    return [
        TaskUpdateOut(
            id=u.id,
            update_type=u.update_type,
            note=u.note,
            progress=u.progress,
            detail=u.detail,
            author={
                "id": u.author.id,
                "full_name": u.author.full_name,
                "employee_id": u.author.employee_id,
            },  # type: ignore[arg-type]
            created_at=u.created_at,
        )
        for u in service.updates(session, user, task_id)
    ]


@router.post(
    "/{task_id}/updates",
    status_code=status.HTTP_201_CREATED,
    summary="Post progress, an obstacle or a status change on your own task (field worker)",
    responses={
        status.HTTP_409_CONFLICT: {
            "model": ErrorResponse,
            "description": "`invalid_transition` or `task_closed`",
        }
    },
)
def post_update(
    task_id: uuid.UUID, body: TaskUpdateIn, user: CurrentUser, session: DbSession
) -> TaskOut:
    task = service.add_update(
        session,
        user,
        task_id,
        update_type=body.update_type,
        note=body.note,
        progress=body.progress,
        status=body.status,
        detail=body.detail,
    )
    return _out(session, task)


@workers_router.get(
    "",
    summary="Field workers you may assign (role=FIELD_WORKER only)",
)
def list_field_workers(
    user: Assigner,
    session: DbSession,
    role: Annotated[str, Query(pattern="^FIELD_WORKER$")] = "FIELD_WORKER",
    department: DepartmentCode | None = None,
) -> list[FieldWorkerOut]:
    return [
        FieldWorkerOut.model_validate(row)
        for row in service.field_workers(session, user, department)
    ]
