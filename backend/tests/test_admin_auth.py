"""Administrator website authentication (Phase 1). Firebase and the database are MOCKED: these
tests prove the access rules and response shapes, not that real tokens verify."""

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth import service as auth_service
from app.auth.dependencies import get_current_user
from app.auth.firebase import VerifiedToken
from app.core.exceptions import PermissionDeniedError
from app.core.security import (
    AdminRole,
    admin_department_filter,
    admin_role,
    ensure_admin,
    ensure_system_admin,
)
from app.db.session import get_db
from app.models import AuditLog
from app.models.enums import DepartmentCode, RoleCode
from app.services.admin_auth_service import SIGNED_OUT_ACTION
from tests.auth_helpers import ELECTRICITY_ID, WATER_ID, FakeTokenVerifier, make_user

EXPIRES = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
GOOD = {"Authorization": "Bearer good-token"}

ADMIN_GET_ENDPOINTS = ["/api/v1/admin/auth/me", "/api/v1/admin/profile"]
ADMIN_POST_ENDPOINTS = ["/api/v1/admin/auth/verify", "/api/v1/admin/auth/logout"]


class FakeSession:
    """Records what an endpoint writes, in place of a SQLAlchemy session."""

    def __init__(self) -> None:
        self.added: list[Any] = []
        self.commits = 0

    def add(self, row: Any) -> None:
        self.added.append(row)

    def commit(self) -> None:
        self.commits += 1


class RevokingVerifier(FakeTokenVerifier):
    def __init__(self, tokens: dict[str, VerifiedToken | str]) -> None:
        super().__init__(tokens)
        self.revoked: list[str] = []

    def revoke_sessions(self, uid: str) -> None:
        self.revoked.append(uid)


def _tokens() -> dict[str, VerifiedToken | str]:
    return {
        "good-token": VerifiedToken(
            uid="uid-1", email="admin@city.gov.in", email_verified=True, expires_at=EXPIRES
        ),
        "expired-token": "expired",
    }


@pytest.fixture
def fake_session() -> FakeSession:
    return FakeSession()


@pytest.fixture
def admin_app(app: FastAPI, fake_session: FakeSession) -> FastAPI:
    app.state.token_verifier = FakeTokenVerifier(_tokens())

    def fake_db() -> Iterator[FakeSession]:
        yield fake_session

    app.dependency_overrides[get_db] = fake_db
    return app


def as_user(app: FastAPI, role: RoleCode, **kwargs: Any) -> Any:
    user = make_user(role, **kwargs)
    app.dependency_overrides[get_current_user] = lambda: user
    return user


# ------------------------------------------------------------------------ policy


def test_admin_role_names() -> None:
    assert admin_role(make_user(RoleCode.DEPARTMENT_ADMIN)) is AdminRole.DEPARTMENT_ADMINISTRATOR
    assert admin_role(make_user(RoleCode.CENTRAL_ADMIN)) is AdminRole.SYSTEM_ADMINISTRATOR
    assert admin_role(make_user(RoleCode.FIELD_WORKER)) is None


def test_field_worker_is_not_an_admin() -> None:
    with pytest.raises(PermissionDeniedError) as caught:
        ensure_admin(make_user(RoleCode.FIELD_WORKER))
    assert caught.value.code == "admin_access_required"


def test_inactive_admin_is_refused() -> None:
    with pytest.raises(PermissionDeniedError) as caught:
        ensure_admin(make_user(RoleCode.CENTRAL_ADMIN, is_active=False))
    assert caught.value.code == "account_inactive"


def test_department_admin_without_department_is_refused() -> None:
    with pytest.raises(PermissionDeniedError) as caught:
        ensure_admin(make_user(RoleCode.DEPARTMENT_ADMIN, department_id=None))
    assert caught.value.code == "admin_department_missing"


def test_only_central_admin_is_system_admin() -> None:
    ensure_system_admin(make_user(RoleCode.CENTRAL_ADMIN))
    with pytest.raises(PermissionDeniedError) as caught:
        ensure_system_admin(make_user(RoleCode.DEPARTMENT_ADMIN))
    assert caught.value.code == "system_admin_required"


def test_system_admin_department_filter_is_what_was_asked() -> None:
    central = make_user(RoleCode.CENTRAL_ADMIN)
    assert admin_department_filter(central, None) is None
    assert admin_department_filter(central, DepartmentCode.ROADS_TRAFFIC) is (
        DepartmentCode.ROADS_TRAFFIC
    )


def test_department_admin_filter_is_always_own_department() -> None:
    water = make_user(RoleCode.DEPARTMENT_ADMIN, department_id=WATER_ID)
    assert admin_department_filter(water, None) is DepartmentCode.WATER
    assert admin_department_filter(water, DepartmentCode.WATER) is DepartmentCode.WATER


def test_department_admin_cannot_ask_for_another_department() -> None:
    electricity = make_user(RoleCode.DEPARTMENT_ADMIN, department_id=ELECTRICITY_ID)
    with pytest.raises(PermissionDeniedError) as caught:
        admin_department_filter(electricity, DepartmentCode.WATER)
    assert caught.value.code == "department_out_of_scope"


# ------------------------------------------------------------------- 401 / 403


@pytest.mark.parametrize("path", ADMIN_GET_ENDPOINTS)
def test_get_endpoints_need_a_token(admin_app: FastAPI, path: str) -> None:
    response = TestClient(admin_app).get(path)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


@pytest.mark.parametrize("path", ADMIN_POST_ENDPOINTS)
def test_post_endpoints_need_a_token(admin_app: FastAPI, path: str) -> None:
    assert TestClient(admin_app).post(path).status_code == 401


def test_expired_token_is_401_token_expired(admin_app: FastAPI) -> None:
    response = TestClient(admin_app).post(
        "/api/v1/admin/auth/verify", headers={"Authorization": "Bearer expired-token"}
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "token_expired"


def test_forged_token_is_401(admin_app: FastAPI) -> None:
    response = TestClient(admin_app).post(
        "/api/v1/admin/auth/verify", headers={"Authorization": "Bearer forged"}
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"


@pytest.mark.parametrize("path", ADMIN_GET_ENDPOINTS)
def test_field_worker_gets_403_on_get(admin_app: FastAPI, path: str) -> None:
    as_user(admin_app, RoleCode.FIELD_WORKER)
    response = TestClient(admin_app).get(path, headers=GOOD)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "admin_access_required"


@pytest.mark.parametrize("path", ADMIN_POST_ENDPOINTS)
def test_field_worker_gets_403_on_post(
    admin_app: FastAPI, fake_session: FakeSession, path: str
) -> None:
    as_user(admin_app, RoleCode.FIELD_WORKER)
    response = TestClient(admin_app).post(path, headers=GOOD)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "admin_access_required"
    assert fake_session.added == []


def test_inactive_admin_gets_403(admin_app: FastAPI) -> None:
    as_user(admin_app, RoleCode.DEPARTMENT_ADMIN, is_active=False)
    response = TestClient(admin_app).get("/api/v1/admin/auth/me", headers=GOOD)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "account_inactive"


def test_client_supplied_role_is_ignored(admin_app: FastAPI) -> None:
    as_user(admin_app, RoleCode.FIELD_WORKER)
    response = TestClient(admin_app).get(
        "/api/v1/admin/auth/me",
        params={"role": "CENTRAL_ADMIN"},
        headers={**GOOD, "X-Role": "CENTRAL_ADMIN"},
    )
    assert response.status_code == 403


# ------------------------------------------------------------------- responses


def test_verify_returns_identity_and_token_expiry(admin_app: FastAPI) -> None:
    user = as_user(admin_app, RoleCode.DEPARTMENT_ADMIN, department_id=WATER_ID)
    response = TestClient(admin_app).post("/api/v1/admin/auth/verify", headers=GOOD)
    assert response.status_code == 200
    body = response.json()
    assert body["authenticated"] is True
    assert body["token_expires_at"] == "2026-12-18T12:00:00Z"
    admin = body["admin"]
    assert admin["id"] == str(user.user_id)
    assert admin["admin_role"] == "DEPARTMENT_ADMINISTRATOR"
    assert admin["scope"] == "DEPARTMENT"
    assert admin["department"]["code"] == "WATER"
    assert "action_plan:decide" in admin["permissions"]
    assert "user:manage" not in admin["permissions"]


def test_system_admin_me(admin_app: FastAPI) -> None:
    as_user(admin_app, RoleCode.CENTRAL_ADMIN)
    body = TestClient(admin_app).get("/api/v1/admin/auth/me", headers=GOOD).json()
    assert body["admin_role"] == "SYSTEM_ADMINISTRATOR"
    assert body["scope"] == "CITY"
    assert body["department"] is None
    assert "city_operations:read" in body["permissions"]


def test_no_secret_is_returned(admin_app: FastAPI) -> None:
    as_user(admin_app, RoleCode.CENTRAL_ADMIN)
    text = TestClient(admin_app).post("/api/v1/admin/auth/verify", headers=GOOD).text
    assert "uid-1" not in text
    assert "good-token" not in text
    assert "firebase" not in text.lower()


def test_profile(admin_app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    user = as_user(admin_app, RoleCode.DEPARTMENT_ADMIN, department_id=WATER_ID)
    now = datetime(2026, 12, 1, tzinfo=UTC)
    row = SimpleNamespace(
        id=user.user_id,
        employee_id="WM-00001",
        full_name=user.full_name,
        email=user.email,
        phone_number=None,
        role=SimpleNamespace(code=RoleCode.DEPARTMENT_ADMIN, name="Department Administrator"),
        department=SimpleNamespace(id=WATER_ID, code=DepartmentCode.WATER, name="Water Management"),
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    looked_up: list[uuid.UUID] = []

    def get_profile(session: object, user_id: uuid.UUID) -> object:
        looked_up.append(user_id)
        return row

    monkeypatch.setattr(auth_service, "get_profile", get_profile)
    response = TestClient(admin_app).get("/api/v1/admin/profile", headers=GOOD)
    assert response.status_code == 200
    body = response.json()
    assert looked_up == [user.user_id]
    assert body["employee_id"] == "WM-00001"
    assert body["admin_role"] == "DEPARTMENT_ADMINISTRATOR"
    assert body["scope"] == "DEPARTMENT"


def test_logout_is_audited(admin_app: FastAPI, fake_session: FakeSession) -> None:
    user = as_user(admin_app, RoleCode.CENTRAL_ADMIN)
    response = TestClient(admin_app).post("/api/v1/admin/auth/logout", headers=GOOD)
    assert response.status_code == 200
    assert response.json()["sessions_revoked"] is False
    assert fake_session.commits == 1
    [entry] = fake_session.added
    assert isinstance(entry, AuditLog)
    assert entry.action == SIGNED_OUT_ACTION
    assert entry.actor_id == user.user_id
    assert entry.new_values == {"sessions_revoked": False, "role": "CENTRAL_ADMIN"}


def test_logout_can_revoke_every_session(admin_app: FastAPI, fake_session: FakeSession) -> None:
    verifier = RevokingVerifier(_tokens())
    admin_app.state.token_verifier = verifier
    as_user(admin_app, RoleCode.DEPARTMENT_ADMIN)
    response = TestClient(admin_app).post(
        "/api/v1/admin/auth/logout", headers=GOOD, json={"revoke_all_sessions": True}
    )
    assert response.status_code == 200
    assert response.json()["sessions_revoked"] is True
    assert verifier.revoked == ["uid-1"]
    assert fake_session.added[0].new_values["sessions_revoked"] is True


def test_logout_revocation_unsupported_is_503_and_not_audited(
    admin_app: FastAPI, fake_session: FakeSession
) -> None:
    as_user(admin_app, RoleCode.DEPARTMENT_ADMIN)
    response = TestClient(admin_app).post(
        "/api/v1/admin/auth/logout", headers=GOOD, json={"revoke_all_sessions": True}
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "session_revocation_unavailable"
    assert fake_session.added == []


def test_admin_routes_are_documented(admin_app: FastAPI) -> None:
    paths = TestClient(admin_app).get("/openapi.json").json()["paths"]
    assert "post" in paths["/api/v1/admin/auth/verify"]
    assert "get" in paths["/api/v1/admin/auth/me"]
    assert "post" in paths["/api/v1/admin/auth/logout"]
    assert "get" in paths["/api/v1/admin/profile"]
