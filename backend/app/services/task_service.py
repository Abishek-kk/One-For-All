"""Field tasks: created from approved action plans, assigned to field workers, updated from
the mobile app.

Rules
* Only an action of an APPROVED (or UNDER_EXECUTION) plan becomes a task, and only an action
  addressed to a department (not central coordination). One live task per plan action.
* The assignee is an active field worker of that action's department. A department
  administrator assigns within their own department; a central administrator anywhere.
* Workers see and update only their own tasks. Status moves forward only:
  ASSIGNED -> ACCEPTED -> IN_PROGRESS <-> BLOCKED -> COMPLETED. Every change is a timeline
  entry (task_progress_updates), never an edit.
* The first task moves its plan to UNDER_EXECUTION; when every assignable action of the plan has
  a completed task, the plan becomes COMPLETED.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from geoalchemy2.shape import to_shape
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, UnprocessableError
from app.core.security import (
    AuthenticatedUser,
    Permission,
    ensure_permissions,
    ensure_record_access,
    scope_filter,
)
from app.intelligence import escalation
from app.models import (
    ActionPlan,
    AuditLog,
    Department,
    Incident,
    Notification,
    PlannedWork,
    Role,
    Task,
    TaskProgressUpdate,
    User,
)
from app.models.enums import (
    ActionPlanStatus,
    DepartmentCode,
    EntityType,
    NotificationType,
    Priority,
    RoleCode,
    TaskStatus,
    TaskUpdateType,
)
from app.services import action_plan_service

ACTION_PRIORITY = {
    "IMMEDIATE": Priority.URGENT,
    "HIGH": Priority.HIGH,
    "MEDIUM": Priority.MEDIUM,
    "LOW": Priority.LOW,
}
NEXT_STATUS: dict[TaskStatus, frozenset[TaskStatus]] = {
    TaskStatus.ASSIGNED: frozenset({TaskStatus.ACCEPTED, TaskStatus.IN_PROGRESS}),
    TaskStatus.ACCEPTED: frozenset({TaskStatus.IN_PROGRESS}),
    TaskStatus.IN_PROGRESS: frozenset({TaskStatus.BLOCKED, TaskStatus.COMPLETED}),
    TaskStatus.BLOCKED: frozenset({TaskStatus.IN_PROGRESS, TaskStatus.COMPLETED}),
    TaskStatus.COMPLETED: frozenset(),
    TaskStatus.CANCELLED: frozenset(),
}
OPEN = (TaskStatus.ASSIGNED, TaskStatus.ACCEPTED, TaskStatus.IN_PROGRESS, TaskStatus.BLOCKED)


# ------------------------------------------------------------------------------ helpers


def _person(user: User) -> dict[str, Any]:
    return {"id": user.id, "full_name": user.full_name, "employee_id": user.employee_id}


def task_response(session: Session, task: Task) -> dict[str, Any]:
    lat = lon = None
    if task.location is not None:
        point = to_shape(task.location)
        lon, lat = point.x, point.y
    plan = task.action_plan
    last = session.scalars(
        select(TaskProgressUpdate.note)
        .where(TaskProgressUpdate.task_id == task.id)
        .order_by(TaskProgressUpdate.created_at.desc())
        .limit(1)
    ).first()
    return {
        "id": task.id,
        "title": task.title,
        "description": task.description,
        "status": task.status,
        "priority": task.priority,
        "progress": task.progress,
        "department": task.department.code,
        "assignee": _person(task.assignee),
        "action_plan_id": task.action_plan_id,
        "plan_number": plan.plan_number if plan else None,
        "plan_action_id": task.plan_action_id,
        "subject_reference": (plan.plan_content.get("subject") or {}).get("reference")
        if plan
        else None,
        "latitude": lat,
        "longitude": lon,
        "location_description": task.location_description,
        "due_at": task.due_at,
        "assigned_at": task.assigned_at,
        "started_at": task.started_at,
        "completed_at": task.completed_at,
        "updated_at": task.updated_at,
        "last_update": last,
    }


def _field_worker(session: Session, user_id: uuid.UUID, department_id: uuid.UUID) -> User:
    worker = session.scalars(
        select(User).join(Role, User.role_id == Role.id).where(User.id == user_id)
    ).one_or_none()
    if (
        worker is None
        or worker.role.code is not RoleCode.FIELD_WORKER
        or worker.department_id != department_id
        or not worker.is_active
    ):
        raise UnprocessableError(
            "Choose an active field worker of the department responsible for this action.",
            code="invalid_assignee",
        )
    return worker


def _notify(
    session: Session,
    recipients: set[uuid.UUID],
    kind: NotificationType,
    task: Task,
    title: str,
    message: str,
) -> None:
    for recipient in sorted(recipients):
        session.add(
            Notification(
                recipient_id=recipient,
                title=title[:200],
                message=message,
                notification_type=kind,
                related_entity_type=EntityType.TASK,
                related_entity_id=task.id,
            )
        )


def _audit(
    session: Session,
    user: AuthenticatedUser,
    task: Task,
    action: str,
    old: dict[str, Any] | None,
    new: dict[str, Any],
    description: str,
) -> None:
    session.add(
        AuditLog(
            actor_id=user.user_id,
            action=action,
            entity_type=EntityType.TASK,
            entity_id=task.id,
            old_values=old,
            new_values=new,
            description=description,
        )
    )


def _parse_time(value: object) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str) and value:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


# --------------------------------------------------------------------------------- read


def get(session: Session, user: AuthenticatedUser, task_id: uuid.UUID) -> Task:
    task = session.scalars(
        select(Task).where(
            Task.id == task_id,
            scope_filter(
                user, department_column=Task.department_id, owner_columns=[Task.assigned_to]
            ),
        )
    ).one_or_none()
    if task is None:
        raise NotFoundError("Task not found.")
    return task


def listing(
    session: Session,
    user: AuthenticatedUser,
    *,
    statuses: tuple[TaskStatus, ...] = (),
    action_plan_id: uuid.UUID | None = None,
    assigned_to: uuid.UUID | None = None,
    mine: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Task], int]:
    if not user.has_permission(Permission.TASK_ASSIGN):
        ensure_permissions(user, Permission.TASK_READ_ASSIGNED)
        mine = True
    criteria = [
        scope_filter(user, department_column=Task.department_id, owner_columns=[Task.assigned_to])
    ]
    if mine:
        criteria.append(Task.assigned_to == user.user_id)
    if statuses:
        criteria.append(Task.status.in_(statuses))
    if action_plan_id:
        criteria.append(Task.action_plan_id == action_plan_id)
    if assigned_to:
        criteria.append(Task.assigned_to == assigned_to)
    total = session.scalar(select(func.count()).select_from(Task).where(*criteria)) or 0
    rows = session.scalars(
        select(Task).where(*criteria).order_by(Task.updated_at.desc()).limit(limit).offset(offset)
    ).all()
    return list(rows), total


def updates(
    session: Session, user: AuthenticatedUser, task_id: uuid.UUID
) -> list[TaskProgressUpdate]:
    task = get(session, user, task_id)
    return list(
        session.scalars(
            select(TaskProgressUpdate)
            .where(TaskProgressUpdate.task_id == task.id)
            .order_by(TaskProgressUpdate.created_at)
        )
    )


def field_workers(
    session: Session, user: AuthenticatedUser, department: DepartmentCode | None
) -> list[dict[str, Any]]:
    """Field workers an administrator may assign: their own department, or any for central."""
    ensure_permissions(user, Permission.TASK_ASSIGN)
    query = (
        select(User, Department.code)
        .join(Role, User.role_id == Role.id)
        .join(Department, User.department_id == Department.id)
        .where(
            Role.code == RoleCode.FIELD_WORKER,
            User.is_active.is_(True),
            scope_filter(user, department_column=User.department_id),
        )
        .order_by(Department.code, User.full_name)
    )
    if department is not None:
        query = query.where(Department.code == department)
    rows = session.execute(query).all()
    counts = dict(
        session.execute(
            select(Task.assigned_to, func.count())
            .where(Task.status.in_(OPEN))
            .group_by(Task.assigned_to)
        ).all()
    )
    return [
        {
            "id": worker.id,
            "full_name": worker.full_name,
            "employee_id": worker.employee_id,
            "department": code,
            "open_tasks": counts.get(worker.id, 0),
        }
        for worker, code in rows
    ]


# -------------------------------------------------------------------------------- write


def create(
    session: Session,
    user: AuthenticatedUser,
    *,
    action_plan_id: uuid.UUID,
    action_id: str,
    assigned_to: uuid.UUID,
    priority: Priority | None = None,
    due_at: datetime | None = None,
) -> Task:
    ensure_permissions(user, Permission.TASK_ASSIGN)
    plan = action_plan_service.get(session, user, action_plan_id)
    if plan.status not in action_plan_service.APPROVED_ACTIVE:
        raise ConflictError(
            f"{plan.plan_number} is {plan.status}. Only an approved plan's actions become tasks.",
            code="plan_not_approved",
        )
    action = next((a for a in plan.plan_content["actions"] if a["action_id"] == action_id), None)
    if action is None:
        raise NotFoundError(f"{plan.plan_number} has no action {action_id}.")
    if not action.get("executable", False):
        raise UnprocessableError(
            "This action is central coordination, not field work: it cannot become a task.",
            code="action_not_executable",
        )
    department = session.scalars(
        select(Department).where(Department.code == action["department"])
    ).one()
    ensure_record_access(user, Permission.TASK_ASSIGN, department_id=department.id)
    worker = _field_worker(session, assigned_to, department.id)

    location = description = None
    if plan.incident_id:
        subject = session.get(Incident, plan.incident_id)
        location = subject.location if subject else None
        description = subject.location_description if subject else None
    elif plan.planned_work_id:
        work = session.get(PlannedWork, plan.planned_work_id)
        location = work.location if work else None
        description = work.location_description if work else None

    instructions = (action.get("instructions") or "").strip()
    task = Task(
        action_plan_id=plan.id,
        plan_action_id=action_id,
        assigned_to=worker.id,
        department_id=department.id,
        title=f"{plan.plan_number} {action_id}: {action['description']}"[:200],
        description=action["description"]
        + (f"\n\nInstructions: {instructions}" if instructions else "")
        + (
            f"\n\nVerify: {action['verification_requirement']}"
            if action.get("verification_requirement")
            else ""
        ),
        location=location,
        location_description=(description or None) and description[:255],
        priority=priority or ACTION_PRIORITY.get(action.get("priority", ""), Priority.MEDIUM),
        due_at=due_at or _parse_time((action.get("schedule") or {}).get("target_by")),
    )
    session.add(task)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        raise ConflictError(
            f"Action {action_id} of {plan.plan_number} already has a task. Reassign it instead.",
            code="task_exists",
        ) from None
    if plan.status is ActionPlanStatus.APPROVED:
        plan.status = ActionPlanStatus.UNDER_EXECUTION
    _audit(
        session,
        user,
        task,
        "TASK_ASSIGNED",
        None,
        {"plan": plan.plan_number, "action": action_id, "assigned_to": str(worker.id)},
        f"Task for {plan.plan_number} {action_id} assigned to {worker.full_name}",
    )
    _notify(
        session,
        {worker.id},
        NotificationType.TASK_ASSIGNED,
        task,
        f"New task: {task.title}",
        f"Assigned by {user.full_name}. {action['description']}",
    )
    session.commit()
    session.refresh(task)
    return task


def reassign(
    session: Session,
    user: AuthenticatedUser,
    task_id: uuid.UUID,
    assigned_to: uuid.UUID,
    reason: str,
) -> Task:
    ensure_permissions(user, Permission.TASK_ASSIGN)
    task = get(session, user, task_id)
    ensure_record_access(user, Permission.TASK_ASSIGN, department_id=task.department_id)
    if task.status in (TaskStatus.COMPLETED, TaskStatus.CANCELLED):
        raise ConflictError(f"The task is {task.status}.", code="task_closed")
    worker = _field_worker(session, assigned_to, task.department_id)
    if worker.id == task.assigned_to:
        raise UnprocessableError(
            "The task is already assigned to this worker.", code="same_assignee"
        )
    previous = task.assignee
    task.assigned_to = worker.id
    session.add(
        TaskProgressUpdate(
            task_id=task.id,
            author_id=user.user_id,
            update_type=TaskUpdateType.NOTE,
            note=f"Reassigned from {previous.full_name} to {worker.full_name}: {reason.strip()}",
        )
    )
    _audit(
        session,
        user,
        task,
        "TASK_REASSIGNED",
        {"assigned_to": str(previous.id)},
        {"assigned_to": str(worker.id), "reason": reason.strip()},
        f"Task reassigned to {worker.full_name}",
    )
    _notify(
        session,
        {worker.id},
        NotificationType.TASK_ASSIGNED,
        task,
        f"Task reassigned to you: {task.title}",
        f"By {user.full_name}: {reason.strip()}",
    )
    _notify(
        session,
        {previous.id},
        NotificationType.TASK_UPDATED,
        task,
        f"Task moved to {worker.full_name}: {task.title}",
        reason.strip(),
    )
    session.commit()
    session.refresh(task)
    return task


def add_update(
    session: Session,
    user: AuthenticatedUser,
    task_id: uuid.UUID,
    *,
    update_type: TaskUpdateType,
    note: str,
    progress: int | None = None,
    status: str | None = None,
    detail: str | None = None,
    now: datetime | None = None,
) -> Task:
    """A field worker's progress entry on their own task."""
    ensure_permissions(user, Permission.TASK_UPDATE_PROGRESS)
    task = get(session, user, task_id)
    if task.assigned_to != user.user_id:
        raise NotFoundError("Task not found.")
    if task.status in (TaskStatus.COMPLETED, TaskStatus.CANCELLED):
        raise ConflictError(f"The task is {task.status}.", code="task_closed")
    now = now or datetime.now(UTC)
    old = {"status": str(task.status), "progress": task.progress}
    if status is not None:
        target = TaskStatus(status)
        if target not in NEXT_STATUS[task.status]:
            raise ConflictError(
                f"A task that is {task.status} cannot become {target}.", code="invalid_transition"
            )
        if target in (TaskStatus.IN_PROGRESS, TaskStatus.BLOCKED) and task.started_at is None:
            task.started_at = now
        if target is TaskStatus.COMPLETED:
            if task.started_at is None:
                task.started_at = now
            task.completed_at = now
            progress = 100
        task.status = target
        if update_type is TaskUpdateType.PROGRESS and progress is None:
            update_type = TaskUpdateType.STATUS_CHANGE
    if update_type is TaskUpdateType.PROGRESS and progress is None:
        raise UnprocessableError("Give the progress (0-100).", code="progress_required")
    if progress is not None:
        task.progress = progress
    session.add(
        TaskProgressUpdate(
            task_id=task.id,
            author_id=user.user_id,
            update_type=update_type,
            note=note.strip(),
            progress=progress,
            detail=detail,
        )
    )
    _audit(
        session,
        user,
        task,
        "TASK_PROGRESS",
        old,
        {"status": str(task.status), "progress": task.progress, "type": str(update_type)},
        f"Progress on task {task.title}",
    )
    if task.status in (TaskStatus.BLOCKED, TaskStatus.COMPLETED) or update_type in (
        TaskUpdateType.OBSTACLE,
        TaskUpdateType.ASSISTANCE_REQUEST,
    ):
        recipients = set(escalation.recipients(session, task.department_id))
        recipients.discard(user.user_id)
        _notify(
            session,
            recipients,
            NotificationType.TASK_UPDATED,
            task,
            f"Task {task.status.lower().replace('_', ' ')}: {task.title}",
            f"{user.full_name}: {note.strip()}",
        )
    if task.status is TaskStatus.COMPLETED and task.action_plan_id:
        _complete_plan_if_done(session, task.action_plan_id)
    session.commit()
    session.refresh(task)
    return task


def _complete_plan_if_done(session: Session, plan_id: uuid.UUID) -> None:
    session.flush()  # the session does not autoflush: make this task's completion visible
    plan = session.get(ActionPlan, plan_id)
    if plan is None or plan.status is not ActionPlanStatus.UNDER_EXECUTION:
        return
    needed = {a["action_id"] for a in plan.plan_content["actions"] if a.get("executable")}
    done = set(
        session.scalars(
            select(Task.plan_action_id).where(
                Task.action_plan_id == plan.id, Task.status == TaskStatus.COMPLETED
            )
        )
    )
    if needed and needed <= done:
        plan.status = ActionPlanStatus.COMPLETED
