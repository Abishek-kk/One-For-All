"""Reading the audit log. Nothing here writes: entries are appended by the services that make
the changes, and a database trigger rejects UPDATE and DELETE on the table.

Scope:
- a central administrator sees every entry;
- a department administrator sees entries made by people in their department, and entries
  about records of their department (incidents, planned work, tasks, and action plans their
  department takes part in), including those made by Urban ATC itself;
- anyone else sees nothing.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, and_, false, func, or_, select, true
from sqlalchemy.orm import Session, aliased

from app.core.security import AccessScope, AuthenticatedUser
from app.models import ActionPlan, AuditLog, Department, Incident, PlannedWork, Task, User
from app.models.enums import EntityType


def _scope(user: AuthenticatedUser) -> ColumnElement[bool]:
    if not user.is_active:
        return false()
    if user.scope is AccessScope.CITY:
        return true()
    if user.scope is not AccessScope.DEPARTMENT or user.department_id is None:
        return false()
    dept = user.department_id
    actor = aliased(User)
    entity = AuditLog.entity_id
    conditions: list[ColumnElement[bool]] = [
        AuditLog.actor_id.in_(select(actor.id).where(actor.department_id == dept)),
        and_(
            AuditLog.entity_type == EntityType.INCIDENT,
            entity.in_(select(Incident.id).where(Incident.department_id == dept)),
        ),
        and_(
            AuditLog.entity_type == EntityType.PLANNED_WORK,
            entity.in_(select(PlannedWork.id).where(PlannedWork.department_id == dept)),
        ),
        and_(
            AuditLog.entity_type.in_([EntityType.TASK, EntityType.TASK_PROGRESS_UPDATE]),
            entity.in_(select(Task.id).where(Task.department_id == dept)),
        ),
    ]
    if user.department_code is not None:
        conditions.append(
            and_(
                AuditLog.entity_type == EntityType.ACTION_PLAN,
                entity.in_(
                    select(ActionPlan.id).where(
                        ActionPlan.participating_departments.any(str(user.department_code))
                    )
                ),
            )
        )
    return or_(*conditions)


def _filters(
    user: AuthenticatedUser,
    *,
    actor_id: uuid.UUID | None,
    system_only: bool,
    actions: list[str] | None,
    entity_type: EntityType | None,
    entity_id: uuid.UUID | None,
    since: datetime | None,
    until: datetime | None,
    search: str | None,
) -> list[ColumnElement[bool]]:
    where = [_scope(user)]
    if system_only:
        where.append(AuditLog.actor_id.is_(None))
    elif actor_id is not None:
        where.append(AuditLog.actor_id == actor_id)
    if actions:
        where.append(AuditLog.action.in_([a.upper() for a in actions]))
    if entity_type is not None:
        where.append(AuditLog.entity_type == entity_type)
    if entity_id is not None:
        where.append(AuditLog.entity_id == entity_id)
    if since is not None:
        where.append(AuditLog.created_at >= since)
    if until is not None:
        where.append(AuditLog.created_at < until)
    if search:
        pattern = f"%{search.strip()}%"
        where.append(or_(AuditLog.description.ilike(pattern), AuditLog.action.ilike(pattern)))
    return where


def _labels(session: Session, rows: list[AuditLog]) -> dict[uuid.UUID, str]:
    """Readable references (INC-000001, AP-000001, …) for the entities on one page."""
    wanted: dict[EntityType, set[uuid.UUID]] = {}
    for row in rows:
        if row.entity_id is not None:
            wanted.setdefault(row.entity_type, set()).add(row.entity_id)
    sources: list[tuple[EntityType, Any, Any]] = [
        (EntityType.INCIDENT, Incident.id, Incident.incident_number),
        (EntityType.PLANNED_WORK, PlannedWork.id, PlannedWork.work_number),
        (EntityType.ACTION_PLAN, ActionPlan.id, ActionPlan.plan_number),
        (EntityType.TASK, Task.id, Task.title),
        (EntityType.USER, User.id, User.employee_id),
        (EntityType.DEPARTMENT, Department.id, Department.name),
    ]
    labels: dict[uuid.UUID, str] = {}
    for kind, id_column, label_column in sources:
        ids = wanted.get(kind)
        if ids:
            for entity_id, label in session.execute(
                select(id_column, label_column).where(id_column.in_(ids))
            ):
                labels[entity_id] = label if len(label) <= 80 else f"{label[:77]}…"
    return labels


def _actor(user: User | None) -> dict[str, Any] | None:
    if user is None:
        return None
    return {
        "id": user.id,
        "full_name": user.full_name,
        "employee_id": user.employee_id,
        "role": user.role.name,
        "department": user.department.name if user.department else None,
    }


def listing(
    session: Session,
    user: AuthenticatedUser,
    *,
    actor_id: uuid.UUID | None = None,
    system_only: bool = False,
    actions: list[str] | None = None,
    entity_type: EntityType | None = None,
    entity_id: uuid.UUID | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    where = _filters(
        user,
        actor_id=actor_id,
        system_only=system_only,
        actions=actions,
        entity_type=entity_type,
        entity_id=entity_id,
        since=since,
        until=until,
        search=search,
    )
    total = session.scalar(select(func.count()).select_from(AuditLog).where(*where)) or 0
    rows = list(
        session.scalars(
            select(AuditLog)
            .where(*where)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    labels = _labels(session, rows)
    items = [
        {
            "id": row.id,
            "created_at": row.created_at,
            "actor": _actor(row.actor),
            "action": row.action,
            "entity_type": row.entity_type,
            "entity_id": row.entity_id,
            "entity_label": labels.get(row.entity_id) if row.entity_id else None,
            "description": row.description,
            "old_values": row.old_values,
            "new_values": row.new_values,
        }
        for row in rows
    ]
    return {"items": items, "total": total, "limit": limit, "offset": offset}


def facets(session: Session, user: AuthenticatedUser) -> dict[str, Any]:
    scope = _scope(user)
    actions = session.scalars(
        select(AuditLog.action).where(scope).distinct().order_by(AuditLog.action)
    )
    entity_types = session.scalars(
        select(AuditLog.entity_type).where(scope).distinct().order_by(AuditLog.entity_type)
    )
    return {"actions": list(actions), "entity_types": list(entity_types)}
