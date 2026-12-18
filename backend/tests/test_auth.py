"""Authentication without a database: server-issued tokens, password hashing, and how the API
reacts to verification results (a fake verifier stands in where noted)."""

import logging
import uuid
from datetime import timedelta

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth import tokens as tokens_module
from app.auth.dependencies import get_current_user
from app.auth.passwords import hash_password, verify_password
from app.auth.tokens import (
    InvalidTokenError,
    LocalTokenVerifier,
    VerifiedToken,
    build_token_verifier,
)
from app.core.security import Permission
from app.models.enums import RoleCode
from tests.auth_helpers import WATER_ID, FakeTokenVerifier, make_user
from tests.conftest import make_settings

ENDPOINTS = ["/api/v1/auth/me", "/api/v1/auth/permissions", "/api/v1/users/me"]


@pytest.fixture
def verifier() -> FakeTokenVerifier:
    return FakeTokenVerifier(
        {
            "expired-token": "expired",
            "revoked-token": "revoked",
            "good-token": VerifiedToken(uid="uid-1", email="a@city.gov.in", email_verified=True),
        }
    )


@pytest.fixture
def auth_app(app: FastAPI, verifier: FakeTokenVerifier) -> FastAPI:
    app.state.token_verifier = verifier
    return app


@pytest.fixture
def auth_client(auth_app: FastAPI) -> TestClient:
    return TestClient(auth_app)


def as_user(app: FastAPI, role: RoleCode, **kwargs: object) -> None:
    user = make_user(role, **kwargs)  # type: ignore[arg-type]
    app.dependency_overrides[get_current_user] = lambda: user


# ------------------------------------------------------------------------ 401 / 503


@pytest.mark.parametrize("path", ENDPOINTS)
def test_missing_token_is_401(auth_client: TestClient, path: str) -> None:
    response = auth_client.get(path)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("header", ["Basic dXNlcjpwYXNz", "Bearer ", "good-token", "Token x"])
def test_malformed_authorization_header_is_401(auth_client: TestClient, header: str) -> None:
    response = auth_client.get("/api/v1/auth/me", headers={"Authorization": header})
    assert response.status_code == 401


def test_invalid_token_is_401(auth_client: TestClient) -> None:
    response = auth_client.get("/api/v1/auth/me", headers={"Authorization": "Bearer forged"})
    assert response.status_code == 401
    assert response.json()["error"] == {
        "code": "invalid_token",
        "message": "The sign-in token is not valid.",
    }


def test_expired_token_is_401(auth_client: TestClient) -> None:
    response = auth_client.get("/api/v1/auth/me", headers={"Authorization": "Bearer expired-token"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "token_expired"


def test_revoked_token_is_401(auth_client: TestClient) -> None:
    response = auth_client.get("/api/v1/auth/me", headers={"Authorization": "Bearer revoked-token"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "token_revoked"


def test_garbage_token_is_401_with_the_real_verifier(client: TestClient) -> None:
    assert isinstance(client.app.state.token_verifier, LocalTokenVerifier)  # type: ignore[attr-defined]
    assert client.get("/api/v1/health").status_code == 200
    response = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer anything"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_token"


def test_valid_token_without_database_is_503(auth_client: TestClient) -> None:
    """The token verifies; looking the user up needs PostgreSQL, which is not configured."""
    response = auth_client.get("/api/v1/auth/me", headers={"Authorization": "Bearer good-token"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "database_not_configured"


def test_tokens_are_never_logged(auth_client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    secret = "eyJhbGciOiJSUzI1NiJ9.secret-payload.signature"
    auth_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {secret}"})
    assert secret not in caplog.text
    assert "secret-payload" not in caplog.text


# --------------------------------------------------------------- endpoint responses


def test_auth_me_returns_profile_from_database_record(auth_app: FastAPI) -> None:
    as_user(auth_app, RoleCode.FIELD_WORKER)
    response = TestClient(auth_app).get("/api/v1/auth/me")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"id", "full_name", "email", "role", "department", "account_status"}
    assert body["role"] == {"code": "FIELD_WORKER", "name": "Field Worker"}
    assert body["department"] == {
        "id": str(WATER_ID),
        "code": "WATER",
        "name": "Water Management",
    }
    assert body["account_status"] == "ACTIVE"


def test_central_admin_has_no_department(auth_app: FastAPI) -> None:
    as_user(auth_app, RoleCode.CENTRAL_ADMIN)
    body = TestClient(auth_app).get("/api/v1/auth/me").json()
    assert body["department"] is None
    assert body["role"]["code"] == "CENTRAL_ADMIN"


@pytest.mark.parametrize(
    ("role", "scope"),
    [
        (RoleCode.FIELD_WORKER, "OWN"),
        (RoleCode.DEPARTMENT_ADMIN, "DEPARTMENT"),
        (RoleCode.CENTRAL_ADMIN, "CITY"),
    ],
)
def test_permissions_endpoint(auth_app: FastAPI, role: RoleCode, scope: str) -> None:
    as_user(auth_app, role)
    body = TestClient(auth_app).get("/api/v1/auth/permissions").json()
    assert body["role"] == role
    assert body["scope"] == scope
    assert "profile:read" in body["permissions"]
    assert ("user:manage" in body["permissions"]) is (role is RoleCode.CENTRAL_ADMIN)


def test_inactive_user_is_403(auth_app: FastAPI) -> None:
    as_user(auth_app, RoleCode.CENTRAL_ADMIN, is_active=False)
    client = TestClient(auth_app)
    for path in ("/api/v1/auth/me", "/api/v1/auth/permissions"):
        response = client.get(path)
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "account_inactive"


def test_client_supplied_role_is_ignored(auth_app: FastAPI) -> None:
    as_user(auth_app, RoleCode.FIELD_WORKER)
    response = TestClient(auth_app).get(
        "/api/v1/auth/permissions",
        params={"role": "CENTRAL_ADMIN", "department_id": str(WATER_ID)},
        headers={"X-Role": "CENTRAL_ADMIN", "X-Department-Id": "anything"},
    )
    body = response.json()
    assert body["role"] == "FIELD_WORKER"
    assert Permission.USER_MANAGE not in body["permissions"]


def test_login_and_refresh_exist_but_no_self_registration(auth_client: TestClient) -> None:
    paths = auth_client.get("/openapi.json").json()["paths"]
    assert "/api/v1/auth/login" in paths
    assert "/api/v1/auth/refresh" in paths
    assert not [p for p in paths if "register" in p]
    for path in ("/api/v1/auth/register", "/api/v1/users"):
        assert auth_client.post(path, json={}).status_code in (404, 405)


# ------------------------------------------------------------- server-issued tokens


SECRET = "test-secret-" + "x" * 40


def test_issued_access_token_verifies() -> None:
    verifier = LocalTokenVerifier(SECRET)
    user_id = uuid.uuid4()
    issued = verifier.issue(user_id, "a@city.gov.in")
    token = verifier.verify(issued.access_token)
    assert token.user_id == user_id
    assert token.email == "a@city.gov.in"
    assert token.expires_at == issued.expires_at.replace(microsecond=0)


def test_refresh_token_is_not_an_access_token() -> None:
    verifier = LocalTokenVerifier(SECRET)
    issued = verifier.issue(uuid.uuid4(), "a@city.gov.in")
    with pytest.raises(InvalidTokenError) as caught:
        verifier.verify(issued.refresh_token)
    assert caught.value.reason == "invalid"
    assert verifier.verify_refresh(issued.refresh_token).user_id is not None
    with pytest.raises(InvalidTokenError):
        verifier.verify_refresh(issued.access_token)


def test_token_signed_with_another_key_is_rejected() -> None:
    issued = LocalTokenVerifier("another-" + "y" * 40).issue(uuid.uuid4(), "a@city.gov.in")
    with pytest.raises(InvalidTokenError) as caught:
        LocalTokenVerifier(SECRET).verify(issued.access_token)
    assert caught.value.reason == "invalid"


def test_expired_token_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tokens_module, "ACCESS_TOKEN_TTL", timedelta(seconds=-5))
    verifier = LocalTokenVerifier(SECRET)
    issued = verifier.issue(uuid.uuid4(), "a@city.gov.in")
    with pytest.raises(InvalidTokenError) as caught:
        verifier.verify(issued.access_token)
    assert caught.value.reason == "expired"


def test_role_claims_in_a_token_are_ignored() -> None:
    forged = jwt.encode(
        {
            "iss": "urban-atc",
            "sub": str(uuid.uuid4()),
            "typ": "access",
            "exp": 9999999999,
            "role": "CENTRAL_ADMIN",
        },
        SECRET,
        algorithm="HS256",
    )
    token = LocalTokenVerifier(SECRET).verify(forged)
    assert not hasattr(token, "role")


def test_build_token_verifier_uses_secret_key() -> None:
    assert isinstance(build_token_verifier(make_settings()), LocalTokenVerifier)


def test_password_hashing() -> None:
    stored = hash_password("correct horse")
    assert stored.startswith("scrypt$")
    assert "correct horse" not in stored
    assert verify_password("correct horse", stored)
    assert not verify_password("wrong", stored)
    assert not verify_password("anything", None)
    assert not verify_password("anything", "garbage")
    assert hash_password("same") != hash_password("same")  # salted


def test_login_without_database_is_503(client: TestClient) -> None:
    response = client.post("/api/v1/auth/login", json={"identifier": "a@b.co", "password": "x"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "database_not_configured"


def test_refresh_with_bad_token_is_401(client: TestClient) -> None:
    response = client.post("/api/v1/auth/refresh", json={"refresh_token": "nope"})
    assert response.status_code in (401, 503)


def test_issued_tokens_are_never_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    verifier = LocalTokenVerifier(SECRET)
    issued = verifier.issue(uuid.uuid4(), "a@city.gov.in")
    verifier.verify(issued.access_token)
    assert issued.access_token not in caplog.text


def test_login_issues_tokens_that_the_api_accepts(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Login with a stubbed user lookup (no database here): the returned access token verifies
    with the app's own verifier, and the refresh token is not accepted as an access token."""
    from types import SimpleNamespace

    from app.auth import service
    from app.db.session import get_db

    user = SimpleNamespace(id=uuid.uuid4(), email="central.admin@urbanatc.demo")
    seen: list[tuple[str, str]] = []

    def check(_session: object, identifier: str, password: str) -> object:
        seen.append((identifier, password))
        return user

    monkeypatch.setattr(service, "check_password", check)
    client.app.dependency_overrides[get_db] = lambda: iter([None])  # type: ignore[attr-defined]
    response = client.post(
        "/api/v1/auth/login", json={"identifier": "CA-0001", "password": "UrbanATC@2026"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert seen == [("CA-0001", "UrbanATC@2026")]
    assert body["token_type"] == "Bearer"
    assert body["expires_in"] == 3600
    verifier = client.app.state.token_verifier  # type: ignore[attr-defined]
    assert verifier.verify(body["id_token"]).user_id == user.id
    with pytest.raises(InvalidTokenError):
        verifier.verify(body["refresh_token"])
