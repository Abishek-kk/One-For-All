"""Account settings, user management and department management.

- POST /users/me/password: anyone signed in changes their own password.
- /admin/users: central administrators (user:manage) create and change users and reset
  passwords; department administrators list their own department's users (read-only).
- /admin/departments: administrators list departments in their scope; central administrators
  (department:administer) rename, describe, activate and deactivate them.
Users are never deleted: deactivate them instead.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.v1.endpoints.auth import AUTH_RESPONSES
from app.auth.dependencies import CurrentUser
from app.db.session import DbSession
from app.models.enums import DepartmentCode, RoleCode
from app.schemas.common import ErrorResponse
from app.schemas.user_admin import (
    DepartmentUpdate,
    ManagedDepartment,
    ManagedUser,
    ManagedUserList,
    PasswordChange,
    PasswordReset,
    UserCreate,
    UserUpdate,
)
from app.services import user_admin_service as service

_RESPONSES = {
    **AUTH_RESPONSES,
    status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Not found"},
    status.HTTP_409_CONFLICT: {"model": ErrorResponse, "description": "Conflicts with state"},
}

account_router = APIRouter(prefix="/users/me", tags=["Account"], responses=AUTH_RESPONSES)
users_router = APIRouter(prefix="/admin/users", tags=["Admin: users"], responses=_RESPONSES)
departments_router = APIRouter(
    prefix="/admin/departments", tags=["Admin: departments"], responses=_RESPONSES
)


@account_router.post(
    "/password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Change your own password (needs the current one)",
)
def change_my_password(body: PasswordChange, user: CurrentUser, session: DbSession) -> None:
    service.change_own_password(session, user, body.current_password, body.new_password)


@users_router.get("", summary="Users in your scope (central: everyone; department: your own)")
def list_users(
    user: CurrentUser,
    session: DbSession,
    q: Annotated[
        str | None, Query(max_length=100, description="Name, email or employee ID")
    ] = None,
    role: RoleCode | None = None,
    department: DepartmentCode | None = None,
    active: bool | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ManagedUserList:
    return ManagedUserList.model_validate(
        service.listing(
            session,
            user,
            search=q,
            role=role,
            department=department,
            active=active,
            limit=limit,
            offset=offset,
        )
    )


@users_router.post("", status_code=status.HTTP_201_CREATED, summary="Create a user (central)")
def create_user(body: UserCreate, user: CurrentUser, session: DbSession) -> ManagedUser:
    return ManagedUser.model_validate(service.user_response(service.create(session, user, body)))


@users_router.get("/{user_id}", summary="One user in your scope")
def read_user(user_id: uuid.UUID, user: CurrentUser, session: DbSession) -> ManagedUser:
    return ManagedUser.model_validate(service.user_response(service.get(session, user, user_id)))


@users_router.patch(
    "/{user_id}", summary="Change a user's details, role, department or status (central)"
)
def update_user(
    user_id: uuid.UUID, body: UserUpdate, user: CurrentUser, session: DbSession
) -> ManagedUser:
    return ManagedUser.model_validate(
        service.user_response(service.update(session, user, user_id, body))
    )


@users_router.post("/{user_id}/password", summary="Set a new password for a user (central)")
def reset_user_password(
    user_id: uuid.UUID, body: PasswordReset, user: CurrentUser, session: DbSession
) -> ManagedUser:
    return ManagedUser.model_validate(
        service.user_response(service.reset_password(session, user, user_id, body.new_password))
    )


@departments_router.get("", summary="Departments in your scope, with user and open-task counts")
def list_departments(user: CurrentUser, session: DbSession) -> list[ManagedDepartment]:
    return [ManagedDepartment.model_validate(d) for d in service.departments(session, user)]


@departments_router.patch(
    "/{department_id}", summary="Rename, describe, activate or deactivate a department (central)"
)
def update_department(
    department_id: uuid.UUID, body: DepartmentUpdate, user: CurrentUser, session: DbSession
) -> ManagedDepartment:
    return ManagedDepartment.model_validate(
        service.update_department(session, user, department_id, body)
    )
