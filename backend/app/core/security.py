"""Authorization policy: who may do what, and on which records.

Everything here works on `AuthenticatedUser`, which is built from the PostgreSQL user row after
the Firebase ID token has been verified. Role and department are never taken from the client
or from token claims.

Two checks apply to every protected operation:

1. Permission: does the user's role allow the action at all? (`ROLE_PERMISSIONS`)
2. Scope: may the user touch this particular record? (`ensure_record_access`,
   `scope_filter`) This is what stops one department reading or changing another
   department's records by guessing IDs (IDOR).

    CENTRAL_ADMIN     CITY        every department
    DEPARTMENT_ADMIN  DEPARTMENT  records whose department_id is the admin's department
    FIELD_WORKER      OWN         records the worker reported, submitted, uploaded or was
                                  assigned (owner columns), whatever their department
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy import ColumnElement, false, or_, true

from app.core.exceptions import AppError, PermissionDeniedError
from app.models.enums import DepartmentCode, RoleCode


class Permission(StrEnum):
    # Everyone
    PROFILE_READ = "profile:read"
    # Field work
    INCIDENT_SUBMIT = "incident:submit"
    PLANNED_WORK_SUBMIT = "planned_work:submit"
    SUBMISSION_READ_OWN = "submission:read_own"
    TASK_READ_ASSIGNED = "task:read_assigned"
    TASK_UPDATE_PROGRESS = "task:update_progress"
    EVIDENCE_UPLOAD = "evidence:upload"
    # Department administration (within the scope of the user's department)
    DEPARTMENT_RECORDS_READ = "department_records:read"
    SUBMISSION_REVIEW = "submission:review"
    REPORT_VERIFY = "report:verify"
    ACTION_PLAN_REVIEW = "action_plan:review"
    ACTION_PLAN_DECIDE = "action_plan:decide"
    TASK_ASSIGN = "task:assign"
    DEPARTMENT_OPERATIONS_MONITOR = "department_operations:monitor"
    # City-wide administration
    CITY_OPERATIONS_READ = "city_operations:read"
    CROSS_DEPARTMENT_REVIEW = "cross_department:review"
    DEPARTMENT_ADMINISTER = "department:administer"
    USER_MANAGE = "user:manage"
    CITY_APPROVAL_WORKFLOW = "city_approval:manage"


_FIELD_WORKER = frozenset(
    {
        Permission.PROFILE_READ,
        Permission.INCIDENT_SUBMIT,
        Permission.PLANNED_WORK_SUBMIT,
        Permission.SUBMISSION_READ_OWN,
        Permission.TASK_READ_ASSIGNED,
        Permission.TASK_UPDATE_PROGRESS,
        Permission.EVIDENCE_UPLOAD,
    }
)
_DEPARTMENT_ADMIN = frozenset(
    {
        Permission.PROFILE_READ,
        Permission.DEPARTMENT_RECORDS_READ,
        Permission.SUBMISSION_REVIEW,
        Permission.REPORT_VERIFY,
        Permission.ACTION_PLAN_REVIEW,
        Permission.ACTION_PLAN_DECIDE,
        Permission.TASK_ASSIGN,
        Permission.DEPARTMENT_OPERATIONS_MONITOR,
    }
)
# Department administration in every department, plus the city-wide permissions.
_CENTRAL_ADMIN = _DEPARTMENT_ADMIN | {
    Permission.CITY_OPERATIONS_READ,
    Permission.CROSS_DEPARTMENT_REVIEW,
    Permission.DEPARTMENT_ADMINISTER,
    Permission.USER_MANAGE,
    Permission.CITY_APPROVAL_WORKFLOW,
}

ROLE_PERMISSIONS: dict[RoleCode, frozenset[Permission]] = {
    RoleCode.FIELD_WORKER: _FIELD_WORKER,
    RoleCode.DEPARTMENT_ADMIN: _DEPARTMENT_ADMIN,
    RoleCode.CENTRAL_ADMIN: _CENTRAL_ADMIN,
}


class AccessScope(StrEnum):
    CITY = "CITY"
    DEPARTMENT = "DEPARTMENT"
    OWN = "OWN"


ROLE_SCOPES: dict[RoleCode, AccessScope] = {
    RoleCode.FIELD_WORKER: AccessScope.OWN,
    RoleCode.DEPARTMENT_ADMIN: AccessScope.DEPARTMENT,
    RoleCode.CENTRAL_ADMIN: AccessScope.CITY,
}


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    """The caller of a protected endpoint, as recorded in PostgreSQL."""

    user_id: uuid.UUID
    full_name: str
    email: str
    role: RoleCode
    role_name: str
    department_id: uuid.UUID | None
    department_code: DepartmentCode | None
    department_name: str | None
    # False when the user, or the user's department, is deactivated.
    is_active: bool

    @property
    def permissions(self) -> frozenset[Permission]:
        return ROLE_PERMISSIONS[self.role] if self.is_active else frozenset()

    @property
    def scope(self) -> AccessScope:
        return ROLE_SCOPES[self.role]

    def has_permission(self, *permissions: Permission) -> bool:
        return set(permissions) <= self.permissions


# ------------------------------------------------------------------------------ checks


def ensure_active(user: AuthenticatedUser) -> None:
    if not user.is_active:
        raise PermissionDeniedError("This account is deactivated.", code="account_inactive")


def ensure_permissions(user: AuthenticatedUser, *permissions: Permission) -> None:
    ensure_active(user)
    if not user.has_permission(*permissions):
        raise PermissionDeniedError()


def ensure_roles(user: AuthenticatedUser, *roles: RoleCode) -> None:
    ensure_active(user)
    if user.role not in roles:
        raise PermissionDeniedError()


def can_access_department(user: AuthenticatedUser, department_id: uuid.UUID) -> bool:
    """Department-wide access (lists, dashboards). Field workers never have it."""
    if not user.is_active:
        return False
    if user.scope is AccessScope.CITY:
        return True
    if user.scope is AccessScope.DEPARTMENT:
        return user.department_id is not None and user.department_id == department_id
    return False


def can_access_record(
    user: AuthenticatedUser,
    *,
    department_id: uuid.UUID | None,
    owner_ids: Iterable[uuid.UUID | None] = (),
) -> bool:
    """Whether `user` may access one record. `department_id` is the record's department;
    `owner_ids` are its user columns (reported_by, submitted_by, assigned_to, uploaded_by...)."""
    if not user.is_active:
        return False
    if user.scope is AccessScope.OWN:
        return user.user_id in {owner for owner in owner_ids if owner is not None}
    return department_id is not None and can_access_department(user, department_id)


def ensure_department_access(user: AuthenticatedUser, department_id: uuid.UUID) -> None:
    ensure_active(user)
    if not can_access_department(user, department_id):
        raise PermissionDeniedError()


def ensure_record_access(
    user: AuthenticatedUser,
    permission: Permission,
    *,
    department_id: uuid.UUID | None,
    owner_ids: Iterable[uuid.UUID | None] = (),
) -> None:
    """The service-level check for one record: the role allows `permission` and the record
    lies within the user's scope. Call it after loading the record, before using it."""
    ensure_permissions(user, permission)
    if not can_access_record(user, department_id=department_id, owner_ids=owner_ids):
        raise PermissionDeniedError()


def scope_filter(
    user: AuthenticatedUser,
    *,
    department_column: ColumnElement[uuid.UUID] | None = None,
    owner_columns: Iterable[ColumnElement[uuid.UUID | None]] = (),
) -> ColumnElement[bool]:
    """A WHERE clause limiting a query to the rows `user` may see. Add it to every list query,
    so out-of-scope rows are never loaded. Fails closed: anything unexpected matches nothing."""
    if not user.is_active:
        return false()
    if user.scope is AccessScope.CITY:
        return true()
    if user.scope is AccessScope.DEPARTMENT:
        if department_column is None or user.department_id is None:
            return false()
        return department_column == user.department_id
    owners = [column == user.user_id for column in owner_columns]
    return or_(*owners) if owners else false()


# ------------------------------------------------------------------- user provisioning


class InvalidRoleAssignmentError(AppError):
    status_code = 422
    code = "invalid_role_assignment"


def ensure_can_assign_role(
    actor: AuthenticatedUser,
    *,
    target_role: RoleCode,
    target_department_id: uuid.UUID | None,
    target_user_id: uuid.UUID | None = None,
) -> None:
    """Gate for creating a user or changing a user's role or department.

    Only CENTRAL_ADMIN (USER_MANAGE) provisions accounts and assigns roles, and nobody changes
    their own role or department: a user can never promote themselves."""
    ensure_active(actor)
    if target_user_id is not None and target_user_id == actor.user_id:
        raise PermissionDeniedError(
            "You cannot change your own role or department.", code="self_role_change"
        )
    ensure_permissions(actor, Permission.USER_MANAGE)
    if target_role is RoleCode.CENTRAL_ADMIN and target_department_id is not None:
        raise InvalidRoleAssignmentError("A central administrator has no department.")
    if target_role is not RoleCode.CENTRAL_ADMIN and target_department_id is None:
        raise InvalidRoleAssignmentError(f"A {target_role} must belong to a department.")


# ------------------------------------------------------------------- administrator console

# Who may use the administrator website. Field workers use the mobile app.
ADMIN_ROLES: frozenset[RoleCode] = frozenset({RoleCode.DEPARTMENT_ADMIN, RoleCode.CENTRAL_ADMIN})


class AdminRole(StrEnum):
    """The administrator website's names for the two administrator roles."""

    DEPARTMENT_ADMINISTRATOR = "DEPARTMENT_ADMINISTRATOR"
    SYSTEM_ADMINISTRATOR = "SYSTEM_ADMINISTRATOR"


_ADMIN_ROLE_BY_ROLE: dict[RoleCode, AdminRole] = {
    RoleCode.DEPARTMENT_ADMIN: AdminRole.DEPARTMENT_ADMINISTRATOR,
    RoleCode.CENTRAL_ADMIN: AdminRole.SYSTEM_ADMINISTRATOR,
}


def admin_role(user: AuthenticatedUser) -> AdminRole | None:
    return _ADMIN_ROLE_BY_ROLE.get(user.role)


def ensure_admin(user: AuthenticatedUser) -> None:
    """The caller is an active department or system administrator. A department administrator
    must also belong to a department: without one, no department record is in scope."""
    ensure_active(user)
    if user.role not in ADMIN_ROLES:
        raise PermissionDeniedError(
            "The administrator website is for department and system administrators. "
            "Field workers use the mobile app.",
            code="admin_access_required",
        )
    if user.role is RoleCode.DEPARTMENT_ADMIN and user.department_id is None:
        raise PermissionDeniedError(
            "This administrator account has no department.", code="admin_department_missing"
        )


def ensure_system_admin(user: AuthenticatedUser) -> None:
    ensure_admin(user)
    if user.role is not RoleCode.CENTRAL_ADMIN:
        raise PermissionDeniedError(
            "Only a system administrator may do this.", code="system_admin_required"
        )


def admin_department_filter(
    user: AuthenticatedUser, requested: DepartmentCode | None
) -> DepartmentCode | None:
    """The department an administrator's list or dashboard query is limited to.

    A system administrator gets what was asked for (None: every department). A department
    administrator always gets their own department; asking for another one is refused rather
    than silently answered with their own department's data."""
    ensure_admin(user)
    if user.scope is AccessScope.CITY:
        return requested
    if requested is not None and requested != user.department_code:
        raise PermissionDeniedError(
            "You can only view your own department's records.", code="department_out_of_scope"
        )
    return user.department_code
