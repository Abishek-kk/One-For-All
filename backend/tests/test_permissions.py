"""Role permissions, department isolation and role assignment rules (no database)."""

import uuid
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Column, MetaData, Table, Uuid, select
from sqlalchemy.dialects import postgresql

from app.auth.dependencies import get_current_user, require_permissions, require_roles
from app.core.exceptions import PermissionDeniedError, register_exception_handlers
from app.core.security import (
    ROLE_PERMISSIONS,
    AccessScope,
    AuthenticatedUser,
    InvalidRoleAssignmentError,
    Permission,
    can_access_department,
    can_access_record,
    ensure_can_assign_role,
    ensure_department_access,
    ensure_record_access,
    scope_filter,
)
from app.models.enums import RoleCode
from tests.auth_helpers import ELECTRICITY_ID, WATER_ID, make_user

P = Permission

# ---------------------------------------------------------------- permission matrix


def test_every_role_has_permissions_and_a_scope() -> None:
    for role in RoleCode:
        assert P.PROFILE_READ in ROLE_PERMISSIONS[role]
        assert make_user(role).scope in AccessScope


def test_field_worker_permissions() -> None:
    worker = make_user(RoleCode.FIELD_WORKER)
    assert worker.has_permission(
        P.INCIDENT_SUBMIT,
        P.PLANNED_WORK_SUBMIT,
        P.SUBMISSION_READ_OWN,
        P.TASK_READ_ASSIGNED,
        P.TASK_UPDATE_PROGRESS,
        P.EVIDENCE_UPLOAD,
    )
    for denied in (
        P.REPORT_VERIFY,
        P.ACTION_PLAN_DECIDE,
        P.TASK_ASSIGN,
        P.DEPARTMENT_RECORDS_READ,
        P.CITY_OPERATIONS_READ,
        P.USER_MANAGE,
    ):
        assert not worker.has_permission(denied), denied
    assert worker.scope is AccessScope.OWN


def test_department_admin_permissions() -> None:
    admin = make_user(RoleCode.DEPARTMENT_ADMIN)
    assert admin.has_permission(
        P.DEPARTMENT_RECORDS_READ,
        P.SUBMISSION_REVIEW,
        P.REPORT_VERIFY,
        P.ACTION_PLAN_REVIEW,
        P.ACTION_PLAN_DECIDE,
        P.TASK_ASSIGN,
        P.DEPARTMENT_OPERATIONS_MONITOR,
    )
    for denied in (
        P.CITY_OPERATIONS_READ,
        P.CROSS_DEPARTMENT_REVIEW,
        P.DEPARTMENT_ADMINISTER,
        P.USER_MANAGE,
        P.CITY_APPROVAL_WORKFLOW,
    ):
        assert not admin.has_permission(denied), denied
    assert admin.scope is AccessScope.DEPARTMENT


def test_central_admin_permissions() -> None:
    central = make_user(RoleCode.CENTRAL_ADMIN)
    assert ROLE_PERMISSIONS[RoleCode.DEPARTMENT_ADMIN] <= central.permissions
    assert central.has_permission(
        P.CITY_OPERATIONS_READ,
        P.CROSS_DEPARTMENT_REVIEW,
        P.DEPARTMENT_ADMINISTER,
        P.USER_MANAGE,
        P.CITY_APPROVAL_WORKFLOW,
    )
    assert central.scope is AccessScope.CITY


def test_inactive_user_has_no_permissions() -> None:
    for role in RoleCode:
        user = make_user(role, is_active=False)
        assert user.permissions == frozenset()
        with pytest.raises(PermissionDeniedError):
            ensure_record_access(user, P.PROFILE_READ, department_id=WATER_ID)


# ------------------------------------------------------------- department isolation


def test_department_admin_is_limited_to_own_department() -> None:
    admin = make_user(RoleCode.DEPARTMENT_ADMIN, department_id=WATER_ID)
    assert can_access_department(admin, WATER_ID)
    assert not can_access_department(admin, ELECTRICITY_ID)
    ensure_record_access(admin, P.REPORT_VERIFY, department_id=WATER_ID)
    with pytest.raises(PermissionDeniedError):
        ensure_record_access(admin, P.REPORT_VERIFY, department_id=ELECTRICITY_ID)
    with pytest.raises(PermissionDeniedError):
        ensure_department_access(admin, ELECTRICITY_ID)


def test_department_admin_cannot_reach_other_department_even_as_owner() -> None:
    admin = make_user(RoleCode.DEPARTMENT_ADMIN, department_id=WATER_ID)
    assert not can_access_record(admin, department_id=ELECTRICITY_ID, owner_ids=[admin.user_id])


def test_department_admin_without_department_sees_nothing() -> None:
    admin = make_user(RoleCode.DEPARTMENT_ADMIN, department_id=None)
    assert not can_access_record(admin, department_id=WATER_ID)


def test_field_worker_sees_only_own_records() -> None:
    worker = make_user(RoleCode.FIELD_WORKER, department_id=WATER_ID)
    colleague = uuid.uuid4()
    assert can_access_record(worker, department_id=WATER_ID, owner_ids=[worker.user_id])
    # Same department, someone else's record.
    assert not can_access_record(worker, department_id=WATER_ID, owner_ids=[colleague, None])
    assert not can_access_department(worker, WATER_ID)
    # Assigned to them in another department's task: allowed.
    ensure_record_access(
        worker, P.TASK_UPDATE_PROGRESS, department_id=ELECTRICITY_ID, owner_ids=[worker.user_id]
    )


def test_field_worker_cannot_upload_evidence_to_unassigned_task() -> None:
    worker = make_user(RoleCode.FIELD_WORKER)
    with pytest.raises(PermissionDeniedError):
        ensure_record_access(
            worker, P.EVIDENCE_UPLOAD, department_id=WATER_ID, owner_ids=[uuid.uuid4()]
        )


def test_permission_is_checked_before_scope() -> None:
    worker = make_user(RoleCode.FIELD_WORKER)
    with pytest.raises(PermissionDeniedError):
        ensure_record_access(
            worker, P.REPORT_VERIFY, department_id=WATER_ID, owner_ids=[worker.user_id]
        )


def test_central_admin_reaches_every_department() -> None:
    central = make_user(RoleCode.CENTRAL_ADMIN)
    for department in (WATER_ID, ELECTRICITY_ID):
        ensure_record_access(central, P.ACTION_PLAN_DECIDE, department_id=department)


_records = Table(
    "records",
    MetaData(),
    Column("department_id", Uuid),
    Column("reported_by", Uuid),
    Column("assigned_to", Uuid),
)


def _where(user: AuthenticatedUser) -> str:
    clause = scope_filter(
        user,
        department_column=_records.c.department_id,
        owner_columns=[_records.c.reported_by, _records.c.assigned_to],
    )
    statement = select(_records).where(clause)
    sql = str(
        statement.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True})
    )
    return sql.split("WHERE", 1)[1].strip() if "WHERE" in sql else ""


def test_scope_filter_sql() -> None:
    worker = make_user(RoleCode.FIELD_WORKER)
    admin = make_user(RoleCode.DEPARTMENT_ADMIN, department_id=WATER_ID)
    assert _where(make_user(RoleCode.CENTRAL_ADMIN)) == "true"
    assert _where(admin) == f"records.department_id = '{WATER_ID}'"
    assert _where(worker) == (
        f"records.reported_by = '{worker.user_id}' OR records.assigned_to = '{worker.user_id}'"
    )
    assert _where(make_user(RoleCode.CENTRAL_ADMIN, is_active=False)) == "false"


def test_scope_filter_fails_closed() -> None:
    assert _where(make_user(RoleCode.DEPARTMENT_ADMIN, department_id=None)) == "false"
    worker = make_user(RoleCode.FIELD_WORKER)
    assert str(scope_filter(worker)) == "false"


# ------------------------------------------------------------------- role assignment


@pytest.mark.parametrize("role", [RoleCode.FIELD_WORKER, RoleCode.DEPARTMENT_ADMIN])
def test_user_cannot_promote_themselves(role: RoleCode) -> None:
    user = make_user(role)
    with pytest.raises(PermissionDeniedError) as caught:
        ensure_can_assign_role(
            user,
            target_role=RoleCode.CENTRAL_ADMIN,
            target_department_id=None,
            target_user_id=user.user_id,
        )
    assert caught.value.code == "self_role_change"


@pytest.mark.parametrize("role", [RoleCode.FIELD_WORKER, RoleCode.DEPARTMENT_ADMIN])
def test_non_central_admin_cannot_assign_roles(role: RoleCode) -> None:
    with pytest.raises(PermissionDeniedError):
        ensure_can_assign_role(
            make_user(role),
            target_role=RoleCode.CENTRAL_ADMIN,
            target_department_id=None,
            target_user_id=uuid.uuid4(),
        )


def test_central_admin_cannot_change_own_role() -> None:
    central = make_user(RoleCode.CENTRAL_ADMIN)
    with pytest.raises(PermissionDeniedError):
        ensure_can_assign_role(
            central,
            target_role=RoleCode.FIELD_WORKER,
            target_department_id=WATER_ID,
            target_user_id=central.user_id,
        )


def test_central_admin_provisions_users() -> None:
    central = make_user(RoleCode.CENTRAL_ADMIN)
    ensure_can_assign_role(
        central, target_role=RoleCode.DEPARTMENT_ADMIN, target_department_id=WATER_ID
    )
    ensure_can_assign_role(central, target_role=RoleCode.CENTRAL_ADMIN, target_department_id=None)
    with pytest.raises(InvalidRoleAssignmentError):
        ensure_can_assign_role(
            central, target_role=RoleCode.FIELD_WORKER, target_department_id=None
        )
    with pytest.raises(InvalidRoleAssignmentError):
        ensure_can_assign_role(
            central, target_role=RoleCode.CENTRAL_ADMIN, target_department_id=WATER_ID
        )


# -------------------------------------------------------------- reusable dependencies


@pytest.fixture
def guarded_app() -> FastAPI:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/verify")
    def verify(
        user: Annotated[AuthenticatedUser, Depends(require_permissions(P.REPORT_VERIFY))],
    ) -> dict[str, str]:
        return {"role": user.role}

    @app.get("/central")
    def central(
        user: Annotated[AuthenticatedUser, Depends(require_roles(RoleCode.CENTRAL_ADMIN))],
    ) -> dict[str, str]:
        return {"role": user.role}

    return app


@pytest.mark.parametrize(
    ("role", "verify", "central"),
    [
        (RoleCode.FIELD_WORKER, 403, 403),
        (RoleCode.DEPARTMENT_ADMIN, 200, 403),
        (RoleCode.CENTRAL_ADMIN, 200, 200),
    ],
)
def test_require_dependencies(
    guarded_app: FastAPI, role: RoleCode, verify: int, central: int
) -> None:
    user = make_user(role)
    guarded_app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(guarded_app)
    assert client.get("/verify").status_code == verify
    response = client.get("/central")
    assert response.status_code == central
    if central == 403:
        assert response.json()["error"]["code"] == "forbidden"


def test_require_dependencies_reject_inactive(guarded_app: FastAPI) -> None:
    user = make_user(RoleCode.CENTRAL_ADMIN, is_active=False)
    guarded_app.dependency_overrides[get_current_user] = lambda: user
    response = TestClient(guarded_app).get("/central")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "account_inactive"
