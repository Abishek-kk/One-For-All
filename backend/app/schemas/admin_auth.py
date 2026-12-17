"""Responses of the administrator website's authentication endpoints. No tokens, Firebase UIDs
or credentials are ever returned."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.auth.schemas import (
    AccountStatus,
    CurrentUserResponse,
    DepartmentSummary,
    RoleSummary,
    UserProfileResponse,
)
from app.core.security import AccessScope, AdminRole, AuthenticatedUser, Permission, admin_role
from app.models import User


def _admin_role(user: AuthenticatedUser) -> AdminRole:
    role = admin_role(user)
    if role is None:  # Guarded by ensure_admin before any response is built.
        raise ValueError("not an administrator")
    return role


class AdminIdentity(BaseModel):
    """The signed-in administrator and what the server lets them do."""

    id: uuid.UUID
    full_name: str
    email: str
    role: RoleSummary
    admin_role: AdminRole = Field(
        description="DEPARTMENT_ADMINISTRATOR (one department) or SYSTEM_ADMINISTRATOR (city-wide)"
    )
    department: DepartmentSummary | None = Field(
        description="The administrator's department; null for a system administrator"
    )
    scope: AccessScope = Field(description="DEPARTMENT or CITY: the records the server returns")
    permissions: list[Permission]
    account_status: AccountStatus

    @classmethod
    def from_user(cls, user: AuthenticatedUser) -> "AdminIdentity":
        base = CurrentUserResponse.from_user(user)
        return cls(
            **base.model_dump(),
            admin_role=_admin_role(user),
            scope=user.scope,
            permissions=sorted(user.permissions),
        )


class AdminVerifyResponse(BaseModel):
    authenticated: Literal[True] = True
    admin: AdminIdentity
    token_expires_at: datetime | None = Field(
        description="When this ID token stops being accepted; refresh it before then"
    )
    verified_at: datetime


class AdminProfileResponse(UserProfileResponse):
    admin_role: AdminRole
    scope: AccessScope
    permissions: list[Permission]

    @classmethod
    def from_models(cls, row: User, user: AuthenticatedUser) -> "AdminProfileResponse":
        return cls(
            **UserProfileResponse.from_model(row).model_dump(),
            admin_role=_admin_role(user),
            scope=user.scope,
            permissions=sorted(user.permissions),
        )


class AdminLogoutRequest(BaseModel):
    revoke_all_sessions: bool = Field(
        default=False,
        description="Also revoke the Firebase refresh tokens of this identity on every device "
        "(needs the backend's service account). Without it, sign-out is the client discarding "
        "its tokens; the server records the event.",
    )


class AdminLogoutResponse(BaseModel):
    signed_out: Literal[True] = True
    sessions_revoked: bool
    message: str
