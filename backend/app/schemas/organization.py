"""Departments, roles and users."""

import re
import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BeforeValidator, StringConstraints

from app.models.enums import DepartmentCode, RoleCode
from app.schemas.base import InputSchema, LongText, Name100, Name150, ResponseSchema

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalise_email(value: str) -> str:
    value = value.strip().lower()
    if len(value) > 254 or not _EMAIL.match(value):
        raise ValueError("Enter a valid email address.")
    return value


Email = Annotated[str, AfterValidator(_normalise_email)]


def _upper(value: object) -> object:
    return value.strip().upper() if isinstance(value, str) else value


# Normalised before the pattern check, so "wm-10482" is accepted as WM-10482.
EmployeeId = Annotated[str, BeforeValidator(_upper), StringConstraints(pattern=r"^[A-Z]{2}-\d{5}$")]
PhoneNumber = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^\+?[0-9][0-9 ()-]{5,18}[0-9]$")
]


# ------------------------------------------------------------------------ departments


class DepartmentCreate(InputSchema):
    code: DepartmentCode
    name: Name100
    description: LongText | None = None
    is_active: bool = True


class DepartmentUpdate(InputSchema):
    name: Name100 | None = None
    description: LongText | None = None
    is_active: bool | None = None


class DepartmentResponse(ResponseSchema):
    id: uuid.UUID
    code: DepartmentCode
    name: str
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


# ------------------------------------------------------------------------------ roles


class RoleUpdate(InputSchema):
    """Roles are a fixed set seeded by migration; only their labels can change."""

    name: Name100 | None = None
    description: LongText | None = None


class RoleResponse(ResponseSchema):
    id: uuid.UUID
    code: RoleCode
    name: str
    description: str | None


# ------------------------------------------------------------------------------ users


class UserCreate(InputSchema):
    """No password field: credentials are handled by authentication (Phase 04)."""

    employee_id: EmployeeId
    full_name: Name150
    email: Email
    phone_number: PhoneNumber | None = None
    department_id: uuid.UUID | None = None
    role_id: uuid.UUID


class UserUpdate(InputSchema):
    full_name: Name150 | None = None
    email: Email | None = None
    phone_number: PhoneNumber | None = None
    department_id: uuid.UUID | None = None
    role_id: uuid.UUID | None = None
    is_active: bool | None = None


class UserResponse(ResponseSchema):
    id: uuid.UUID
    employee_id: str
    full_name: str
    email: str
    phone_number: str | None
    department_id: uuid.UUID | None
    role_id: uuid.UUID
    is_active: bool
    created_at: datetime
    updated_at: datetime
