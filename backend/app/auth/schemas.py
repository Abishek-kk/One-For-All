"""Responses of the authentication endpoints. No tokens, Firebase UIDs or credentials."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.core.security import AccessScope, AuthenticatedUser, Permission
from app.models import User
from app.models.enums import DepartmentCode, RoleCode

AccountStatus = Literal["ACTIVE", "INACTIVE"]


class RoleSummary(BaseModel):
    code: RoleCode
    name: str


class DepartmentSummary(BaseModel):
    id: uuid.UUID
    code: DepartmentCode
    name: str


class CurrentUserResponse(BaseModel):
    id: uuid.UUID
    full_name: str
    email: str
    role: RoleSummary
    department: DepartmentSummary | None
    account_status: AccountStatus

    @classmethod
    def from_user(cls, user: AuthenticatedUser) -> "CurrentUserResponse":
        department = None
        if user.department_id and user.department_code and user.department_name:
            department = DepartmentSummary(
                id=user.department_id, code=user.department_code, name=user.department_name
            )
        return cls(
            id=user.user_id,
            full_name=user.full_name,
            email=user.email,
            role=RoleSummary(code=user.role, name=user.role_name),
            department=department,
            account_status="ACTIVE" if user.is_active else "INACTIVE",
        )


class PermissionsResponse(BaseModel):
    role: RoleCode
    scope: AccessScope
    department_id: uuid.UUID | None
    permissions: list[Permission]

    @classmethod
    def from_user(cls, user: AuthenticatedUser) -> "PermissionsResponse":
        return cls(
            role=user.role,
            scope=user.scope,
            department_id=user.department_id,
            permissions=sorted(user.permissions),
        )


class UserProfileResponse(BaseModel):
    id: uuid.UUID
    employee_id: str
    full_name: str
    email: str
    phone_number: str | None
    role: RoleSummary
    department: DepartmentSummary | None
    account_status: AccountStatus
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_model(cls, user: User) -> "UserProfileResponse":
        department = user.department
        return cls(
            id=user.id,
            employee_id=user.employee_id,
            full_name=user.full_name,
            email=user.email,
            phone_number=user.phone_number,
            role=RoleSummary(code=user.role.code, name=user.role.name),
            department=(
                DepartmentSummary(id=department.id, code=department.code, name=department.name)
                if department
                else None
            ),
            account_status="ACTIVE" if user.is_active else "INACTIVE",
            created_at=user.created_at,
            updated_at=user.updated_at,
        )
