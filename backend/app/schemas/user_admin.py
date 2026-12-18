"""Account settings, user management and department management."""

import re
import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field, StringConstraints, field_validator

from app.auth.schemas import DepartmentSummary, RoleSummary
from app.models.enums import DepartmentCode, RoleCode

PASSWORD_MIN = 8


def check_password_strength(value: str) -> str:
    if len(value) < PASSWORD_MIN:
        raise ValueError(f"Use at least {PASSWORD_MIN} characters.")
    if not re.search(r"[A-Za-z]", value) or not re.search(r"\d", value):
        raise ValueError("Use at least one letter and one number.")
    return value


Password = Annotated[str, StringConstraints(max_length=128)]
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=150)]
Phone = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^\+?[0-9 ()-]{6,20}$", max_length=20)
]
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
        max_length=254,
    ),
]
EmployeeId = Annotated[
    str,
    # Upper-cased before the pattern is checked, so "wm-1002" is accepted as "WM-1002".
    BeforeValidator(lambda v: v.strip().upper() if isinstance(v, str) else v),
    StringConstraints(pattern=r"^[A-Z0-9][A-Z0-9-]{1,19}$", max_length=20),
]


# ---------------------------------------------------------------------------- own account


class PasswordChange(BaseModel):
    current_password: Password
    new_password: Password

    @field_validator("new_password")
    @classmethod
    def _strong(cls, value: str) -> str:
        return check_password_strength(value)


# ------------------------------------------------------------------------- user management


class ManagedUser(BaseModel):
    id: uuid.UUID
    employee_id: str
    full_name: str
    email: str
    phone_number: str | None
    role: RoleSummary
    department: DepartmentSummary | None
    account_status: Literal["ACTIVE", "INACTIVE"]
    # False: the account cannot sign in until a password is set.
    has_password: bool
    created_at: datetime
    updated_at: datetime


class ManagedUserList(BaseModel):
    items: list[ManagedUser]
    total: int
    limit: int
    offset: int


class UserCreate(BaseModel):
    employee_id: EmployeeId
    full_name: FullName
    email: Email
    phone_number: Phone | None = None
    role: RoleCode
    # Required for everyone except central administrators.
    department: DepartmentCode | None = None
    password: Password

    @field_validator("password")
    @classmethod
    def _strong(cls, value: str) -> str:
        return check_password_strength(value)


class UserUpdate(BaseModel):
    """Only the fields sent are changed. Send `department: null` with a central administrator
    role."""

    full_name: FullName | None = None
    email: Email | None = None
    phone_number: Phone | None = None
    role: RoleCode | None = None
    department: DepartmentCode | None = None
    is_active: bool | None = None


class PasswordReset(BaseModel):
    new_password: Password

    @field_validator("new_password")
    @classmethod
    def _strong(cls, value: str) -> str:
        return check_password_strength(value)


# ------------------------------------------------------------------- department management


class RoleCount(BaseModel):
    role: RoleCode
    active: int
    inactive: int


class ManagedDepartment(BaseModel):
    id: uuid.UUID
    code: DepartmentCode
    name: str
    description: str | None
    is_active: bool
    users: list[RoleCount]
    open_tasks: int
    updated_at: datetime


class DepartmentUpdate(BaseModel):
    name: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
        | None
    ) = None
    description: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None
    ) = None
    is_active: bool | None = None
    # Required when deactivating, recorded in the audit log.
    reason: Annotated[str, Field(min_length=3, max_length=500)] | None = None
