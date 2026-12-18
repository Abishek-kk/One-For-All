"""Account settings, user management and department management.

Rules:
- Anyone signed in may change their own password, with their current password.
- Central administrators (user:manage) create users, change their details, role, department
  and status, and reset passwords. Nobody changes their own role, department or status, and
  the last active central administrator cannot be removed or deactivated.
- Department administrators may list the users of their own department (read-only).
- Central administrators (department:administer) rename, describe, activate and deactivate
  departments. Deactivating a department removes its users' permissions until reactivated.
- Users are never deleted, so reports, decisions and the audit log stay attributable.
- Every change is written to the audit log. Passwords and their hashes never are.
"""

import uuid
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.auth.passwords import hash_password, verify_password
from app.core.exceptions import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    UnprocessableError,
)
from app.core.security import (
    AccessScope,
    AuthenticatedUser,
    Permission,
    ensure_can_assign_role,
    ensure_permissions,
)
from app.models import AuditLog, Department, Role, Task, User
from app.models.enums import DepartmentCode, EntityType, RoleCode, TaskStatus
from app.schemas.user_admin import DepartmentUpdate, UserCreate, UserUpdate

OPEN_TASK_STATUSES = (
    TaskStatus.ASSIGNED,
    TaskStatus.ACCEPTED,
    TaskStatus.IN_PROGRESS,
    TaskStatus.BLOCKED,
)


def _audit(
    session: Session,
    actor: AuthenticatedUser,
    action: str,
    entity_type: EntityType,
    entity_id: uuid.UUID,
    description: str,
    old: dict[str, Any] | None = None,
    new: dict[str, Any] | None = None,
) -> None:
    session.add(
        AuditLog(
            actor_id=actor.user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            old_values=old,
            new_values=new,
            description=description,
        )
    )


def _load_user(session: Session, user_id: uuid.UUID, *, lock: bool = False) -> User:
    statement = (
        select(User)
        .options(joinedload(User.role), joinedload(User.department))
        .where(User.id == user_id)
    )
    if lock:
        statement = statement.with_for_update(of=User)
    user = session.scalars(statement).unique().one_or_none()
    if user is None:
        raise NotFoundError("User not found.")
    return user


def user_response(user: User) -> dict[str, Any]:
    department = user.department
    return {
        "id": user.id,
        "employee_id": user.employee_id,
        "full_name": user.full_name,
        "email": user.email,
        "phone_number": user.phone_number,
        "role": {"code": user.role.code, "name": user.role.name},
        "department": (
            {"id": department.id, "code": department.code, "name": department.name}
            if department
            else None
        ),
        "account_status": "ACTIVE" if user.is_active else "INACTIVE",
        "has_password": bool(user.password_hash),
        "created_at": user.created_at,
        "updated_at": user.updated_at,
    }


def _snapshot(user: User) -> dict[str, Any]:
    """What the audit log records about a user: never the password hash."""
    return {
        "employee_id": user.employee_id,
        "full_name": user.full_name,
        "email": user.email,
        "phone_number": user.phone_number,
        "role": str(user.role.code),
        "department": str(user.department.code) if user.department else None,
        "is_active": user.is_active,
    }


# ---------------------------------------------------------------------------- own account


def change_own_password(session: Session, actor: AuthenticatedUser, current: str, new: str) -> None:
    user = _load_user(session, actor.user_id, lock=True)
    if not verify_password(current, user.password_hash):
        raise UnprocessableError(
            "Your current password is not correct.", code="wrong_current_password"
        )
    if current == new:
        raise UnprocessableError(
            "Choose a password different from your current one.", code="password_unchanged"
        )
    user.password_hash = hash_password(new)
    _audit(
        session,
        actor,
        "PASSWORD_CHANGED",
        EntityType.USER,
        user.id,
        f"{user.full_name} changed their password",
    )
    session.commit()


# ------------------------------------------------------------------------- user management


def listing(
    session: Session,
    actor: AuthenticatedUser,
    *,
    search: str | None,
    role: RoleCode | None,
    department: DepartmentCode | None,
    active: bool | None,
    limit: int,
    offset: int,
) -> dict[str, Any]:
    ensure_permissions(actor, Permission.DEPARTMENT_RECORDS_READ)
    where: list[Any] = []
    if actor.scope is not AccessScope.CITY:
        if actor.department_id is None:
            return {"items": [], "total": 0, "limit": limit, "offset": offset}
        where.append(User.department_id == actor.department_id)
    if search:
        pattern = f"%{search.strip()}%"
        where.append(
            or_(
                User.full_name.ilike(pattern),
                User.email.ilike(pattern),
                User.employee_id.ilike(pattern),
            )
        )
    if role is not None:
        where.append(User.role_id == select(Role.id).where(Role.code == role).scalar_subquery())
    if department is not None:
        where.append(
            User.department_id
            == select(Department.id).where(Department.code == department).scalar_subquery()
        )
    if active is not None:
        where.append(User.is_active.is_(active))
    total = session.scalar(select(func.count()).select_from(User).where(*where)) or 0
    users = (
        session.scalars(
            select(User)
            .options(joinedload(User.role), joinedload(User.department))
            .where(*where)
            .order_by(User.is_active.desc(), User.full_name, User.id)
            .limit(limit)
            .offset(offset)
        )
        .unique()
        .all()
    )
    return {
        "items": [user_response(u) for u in users],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


def get(session: Session, actor: AuthenticatedUser, user_id: uuid.UUID) -> User:
    ensure_permissions(actor, Permission.DEPARTMENT_RECORDS_READ)
    user = _load_user(session, user_id)
    if actor.scope is not AccessScope.CITY and user.department_id != actor.department_id:
        raise NotFoundError("User not found.")
    return user


def _role(session: Session, code: RoleCode) -> Role:
    role = session.scalars(select(Role).where(Role.code == code)).one_or_none()
    if role is None:
        raise UnprocessableError(f"Role {code} does not exist.", code="unknown_role")
    return role


def _department(session: Session, code: DepartmentCode | None) -> Department | None:
    if code is None:
        return None
    department = session.scalars(select(Department).where(Department.code == code)).one_or_none()
    if department is None:
        raise UnprocessableError(f"Department {code} does not exist.", code="unknown_department")
    return department


def _ensure_unique(
    session: Session, *, email: str | None, employee_id: str | None, exclude: uuid.UUID | None
) -> None:
    if email is not None:
        clash = session.scalar(
            select(User.id).where(User.email == email.lower(), User.id != exclude)
        )
        if clash is not None:
            raise ConflictError("Another user already has this email.", code="email_taken")
    if employee_id is not None:
        clash = session.scalar(
            select(User.id).where(
                func.upper(User.employee_id) == employee_id.upper(), User.id != exclude
            )
        )
        if clash is not None:
            raise ConflictError(
                "Another user already has this employee ID.", code="employee_id_taken"
            )


def _active_central_admins(session: Session) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(User)
            .join(Role, Role.id == User.role_id)
            .where(Role.code == RoleCode.CENTRAL_ADMIN, User.is_active.is_(True))
        )
        or 0
    )


def _open_tasks(session: Session, user_id: uuid.UUID) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(Task)
            .where(Task.assigned_to == user_id, Task.status.in_(OPEN_TASK_STATUSES))
        )
        or 0
    )


def create(session: Session, actor: AuthenticatedUser, body: UserCreate) -> User:
    department = _department(session, body.department)
    ensure_can_assign_role(
        actor,
        target_role=body.role,
        target_department_id=department.id if department else None,
    )
    if department is not None and not department.is_active:
        raise UnprocessableError(
            f"{department.name} is deactivated. Reactivate it first.", code="department_inactive"
        )
    _ensure_unique(session, email=body.email, employee_id=body.employee_id, exclude=None)
    user = User(
        employee_id=body.employee_id,
        full_name=body.full_name,
        email=body.email.lower(),
        phone_number=body.phone_number,
        role_id=_role(session, body.role).id,
        department_id=department.id if department else None,
        is_active=True,
        password_hash=hash_password(body.password),
    )
    session.add(user)
    session.flush()
    user = _load_user(session, user.id)
    _audit(
        session,
        actor,
        "USER_CREATED",
        EntityType.USER,
        user.id,
        f"Account created for {user.full_name} ({user.employee_id}), {user.role.name}"
        + (f", {user.department.name}" if user.department else ""),
        new=_snapshot(user),
    )
    session.commit()
    return _load_user(session, user.id)


def update(
    session: Session, actor: AuthenticatedUser, user_id: uuid.UUID, body: UserUpdate
) -> User:
    ensure_permissions(actor, Permission.USER_MANAGE)
    user = _load_user(session, user_id, lock=True)
    sent = body.model_fields_set
    before = _snapshot(user)

    role_code = body.role if "role" in sent and body.role is not None else user.role.code
    if "department" in sent:
        department = _department(session, body.department)
    elif "role" in sent and role_code is RoleCode.CENTRAL_ADMIN:
        department = None  # A central administrator has no department.
    else:
        department = user.department
    department_id = department.id if department else None

    placement_changed = role_code != user.role.code or department_id != user.department_id
    if placement_changed:
        ensure_can_assign_role(
            actor,
            target_role=role_code,
            target_department_id=department_id,
            target_user_id=user.id,
        )
        if department is not None and not department.is_active:
            raise UnprocessableError(
                f"{department.name} is deactivated. Reactivate it first.",
                code="department_inactive",
            )
        open_tasks = _open_tasks(session, user.id)
        if open_tasks:
            raise ConflictError(
                f"{user.full_name} has {open_tasks} open task(s). Reassign them on Task "
                "management before changing their role or department.",
                code="user_has_open_tasks",
            )
    if "is_active" in sent and body.is_active is not None and body.is_active != user.is_active:
        if user.id == actor.user_id:
            raise PermissionDeniedError(
                "You cannot deactivate your own account.", code="self_deactivation"
            )
        if not body.is_active and _open_tasks(session, user.id):
            raise ConflictError(
                f"{user.full_name} has open tasks. Reassign them on Task management before "
                "deactivating the account.",
                code="user_has_open_tasks",
            )
    leaves_central = (
        user.role.code is RoleCode.CENTRAL_ADMIN
        and user.is_active
        and (role_code is not RoleCode.CENTRAL_ADMIN or body.is_active is False)
    )
    if leaves_central and _active_central_admins(session) <= 1:
        raise ConflictError(
            "This is the last active central administrator. Make someone else a central "
            "administrator first.",
            code="last_central_admin",
        )

    if "email" in sent:
        _ensure_unique(session, email=body.email, employee_id=None, exclude=user.id)
    if "full_name" in sent and body.full_name is not None:
        user.full_name = body.full_name
    if "email" in sent and body.email is not None:
        user.email = body.email.lower()
    if "phone_number" in sent:
        user.phone_number = body.phone_number
    if placement_changed:
        if role_code != user.role.code:
            user.role_id = _role(session, role_code).id
        user.department_id = department_id
    if "is_active" in sent and body.is_active is not None:
        user.is_active = body.is_active
    session.flush()
    session.expire(user)
    user = _load_user(session, user.id)
    after = _snapshot(user)
    changed = {k for k in after if after[k] != before[k]}
    if not changed:
        session.rollback()
        return _load_user(session, user_id)
    if changed == {"is_active"}:
        action = "USER_ACTIVATED" if user.is_active else "USER_DEACTIVATED"
    elif changed & {"role", "department"}:
        action = "USER_ROLE_CHANGED"
    else:
        action = "USER_UPDATED"
    _audit(
        session,
        actor,
        action,
        EntityType.USER,
        user.id,
        f"{user.full_name} ({user.employee_id}): " + ", ".join(sorted(changed)) + " changed",
        old={k: before[k] for k in changed},
        new={k: after[k] for k in changed},
    )
    session.commit()
    return _load_user(session, user.id)


def reset_password(
    session: Session, actor: AuthenticatedUser, user_id: uuid.UUID, new_password: str
) -> User:
    ensure_permissions(actor, Permission.USER_MANAGE)
    user = _load_user(session, user_id, lock=True)
    user.password_hash = hash_password(new_password)
    _audit(
        session,
        actor,
        "USER_PASSWORD_RESET",
        EntityType.USER,
        user.id,
        f"Password reset for {user.full_name} ({user.employee_id})",
    )
    session.commit()
    return _load_user(session, user.id)


# ------------------------------------------------------------------- department management


def departments(session: Session, actor: AuthenticatedUser) -> list[dict[str, Any]]:
    ensure_permissions(actor, Permission.DEPARTMENT_RECORDS_READ)
    statement = select(Department).order_by(Department.name)
    if actor.scope is not AccessScope.CITY:
        statement = statement.where(Department.id == actor.department_id)
    rows = list(session.scalars(statement))
    counts: dict[uuid.UUID, dict[RoleCode, list[int]]] = {}
    for department_id, role_code, is_active, n in session.execute(
        select(User.department_id, Role.code, User.is_active, func.count())
        .join(Role, Role.id == User.role_id)
        .where(User.department_id.is_not(None))
        .group_by(User.department_id, Role.code, User.is_active)
    ):
        slot = counts.setdefault(department_id, {}).setdefault(role_code, [0, 0])
        slot[0 if is_active else 1] += n
    open_tasks = dict(
        session.execute(
            select(Task.department_id, func.count())
            .where(Task.status.in_(OPEN_TASK_STATUSES))
            .group_by(Task.department_id)
        ).all()
    )
    return [
        {
            "id": d.id,
            "code": d.code,
            "name": d.name,
            "description": d.description,
            "is_active": d.is_active,
            "users": [
                {"role": role, "active": a, "inactive": i}
                for role, (a, i) in sorted(counts.get(d.id, {}).items())
            ],
            "open_tasks": open_tasks.get(d.id, 0),
            "updated_at": d.updated_at,
        }
        for d in rows
    ]


def update_department(
    session: Session, actor: AuthenticatedUser, department_id: uuid.UUID, body: DepartmentUpdate
) -> dict[str, Any]:
    ensure_permissions(actor, Permission.DEPARTMENT_ADMINISTER)
    department = session.get(Department, department_id, with_for_update=True)
    if department is None:
        raise NotFoundError("Department not found.")
    sent = body.model_fields_set
    before = {
        "name": department.name,
        "description": department.description,
        "is_active": department.is_active,
    }
    deactivating = "is_active" in sent and body.is_active is False and department.is_active
    if deactivating and not body.reason:
        raise UnprocessableError(
            "Give a reason for deactivating the department.", code="reason_required"
        )
    if "name" in sent and body.name and body.name != department.name:
        clash = session.scalar(
            select(Department.id).where(
                Department.name == body.name, Department.id != department.id
            )
        )
        if clash is not None:
            raise ConflictError("Another department has this name.", code="name_taken")
        department.name = body.name
    if "description" in sent:
        department.description = body.description or None
    if "is_active" in sent and body.is_active is not None:
        department.is_active = body.is_active
    after = {
        "name": department.name,
        "description": department.description,
        "is_active": department.is_active,
    }
    changed = {k for k in after if after[k] != before[k]}
    if changed:
        if changed == {"is_active"}:
            action = "DEPARTMENT_ACTIVATED" if department.is_active else "DEPARTMENT_DEACTIVATED"
        else:
            action = "DEPARTMENT_UPDATED"
        description = f"{department.name}: " + ", ".join(sorted(changed)) + " changed"
        if body.reason:
            description += f". Reason: {body.reason}"
        _audit(
            session,
            actor,
            action,
            EntityType.DEPARTMENT,
            department.id,
            description,
            old={k: before[k] for k in changed},
            new={k: after[k] for k in changed},
        )
        session.commit()
    else:
        session.rollback()
    return next(d for d in departments(session, actor) if d["id"] == department_id)
