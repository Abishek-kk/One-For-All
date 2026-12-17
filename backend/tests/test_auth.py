"""Authentication without a database. Firebase is MOCKED throughout: these tests prove how the
API reacts to verification results, not that real Firebase tokens verify."""

import logging
from pathlib import Path

import firebase_admin
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from firebase_admin import auth as firebase_auth

from app.auth import firebase as firebase_module
from app.auth.dependencies import get_current_user
from app.auth.firebase import (
    FirebaseTokenVerifier,
    InvalidTokenError,
    VerifiedToken,
    build_token_verifier,
)
from app.core.exceptions import AuthNotConfiguredError, AuthProviderUnavailableError
from app.core.security import Permission
from app.main import create_app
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


def test_unconfigured_firebase_is_503_not_a_crash(client: TestClient) -> None:
    assert client.app.state.token_verifier is None  # type: ignore[attr-defined]
    assert client.get("/api/v1/health").status_code == 200
    response = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer anything"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "authentication_not_configured"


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


def test_no_password_login_endpoint(auth_client: TestClient) -> None:
    paths = auth_client.get("/openapi.json").json()["paths"]
    assert not [p for p in paths if "login" in p or "token" in p or "register" in p]
    for path in ("/api/v1/auth/login", "/api/v1/auth/register", "/api/v1/users"):
        assert auth_client.post(path, json={}).status_code in (404, 405)


# ------------------------------------------------------------- FirebaseTokenVerifier


@pytest.fixture
def fake_firebase_app(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    """Replaces firebase_admin app setup; records each initialize_app call."""
    calls: list[object] = []

    def get_app(name: str) -> object:
        raise ValueError(name)

    def initialize_app(credential: object, options: object, name: str) -> object:
        calls.append((credential, options, name))
        return object()

    monkeypatch.setattr(firebase_admin, "get_app", get_app)
    monkeypatch.setattr(firebase_admin, "initialize_app", initialize_app)
    return calls


def _verifier_returning(
    monkeypatch: pytest.MonkeyPatch, result: dict[str, object] | Exception
) -> FirebaseTokenVerifier:
    def verify_id_token(token: str, app: object, check_revoked: bool) -> dict[str, object]:
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(firebase_auth, "verify_id_token", verify_id_token)
    return FirebaseTokenVerifier(project_id="urban-atc-test", credentials_path=None)


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (firebase_auth.ExpiredIdTokenError("expired", None), "expired"),
        (firebase_auth.RevokedIdTokenError("revoked"), "revoked"),
        (firebase_auth.UserDisabledError("disabled"), "disabled"),
        (firebase_auth.InvalidIdTokenError("bad signature"), "invalid"),
        (ValueError("not a jwt"), "invalid"),
    ],
)
def test_firebase_errors_map_to_reasons(
    monkeypatch: pytest.MonkeyPatch,
    fake_firebase_app: list[object],
    error: Exception,
    reason: str,
) -> None:
    verifier = _verifier_returning(monkeypatch, error)
    with pytest.raises(InvalidTokenError) as caught:
        verifier.verify("token")
    assert caught.value.reason == reason
    assert caught.value.__cause__ is None


def test_key_fetch_failure_is_503(
    monkeypatch: pytest.MonkeyPatch, fake_firebase_app: list[object]
) -> None:
    verifier = _verifier_returning(monkeypatch, firebase_auth.CertificateFetchError("down", None))
    with pytest.raises(AuthProviderUnavailableError):
        verifier.verify("token")


def test_only_uid_and_email_are_taken_from_the_token(
    monkeypatch: pytest.MonkeyPatch, fake_firebase_app: list[object]
) -> None:
    claims = {
        "uid": "abc123",
        "email": "a@city.gov.in",
        "email_verified": True,
        "role": "CENTRAL_ADMIN",
        "department_id": "x",
    }
    result = _verifier_returning(monkeypatch, claims).verify("token")
    assert result == VerifiedToken(uid="abc123", email="a@city.gov.in", email_verified=True)


def test_unverified_email_flag_is_false(
    monkeypatch: pytest.MonkeyPatch, fake_firebase_app: list[object]
) -> None:
    claims = {"uid": "abc", "email": "a@city.gov.in", "email_verified": "true"}
    assert _verifier_returning(monkeypatch, claims).verify("t").email_verified is False


def test_firebase_initialises_once(
    monkeypatch: pytest.MonkeyPatch, fake_firebase_app: list[object]
) -> None:
    verifier = _verifier_returning(monkeypatch, {"uid": "abc"})
    for _ in range(3):
        verifier.verify("token")
    assert fake_firebase_app == [
        (None, {"projectId": "urban-atc-test"}, firebase_module.FIREBASE_APP_NAME)
    ]


def test_missing_credentials_file_fails_closed(
    tmp_path: Path, fake_firebase_app: list[object]
) -> None:
    verifier = FirebaseTokenVerifier(
        project_id=None, credentials_path=tmp_path / "missing-service-account.json"
    )
    with pytest.raises(AuthNotConfiguredError):
        verifier.verify("token")
    assert fake_firebase_app == []


def test_app_starts_with_missing_credentials_file(tmp_path: Path) -> None:
    app = create_app(make_settings(FIREBASE_CREDENTIALS_PATH=str(tmp_path / "nope.json")))
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 200


def test_build_token_verifier() -> None:
    assert build_token_verifier(make_settings()) is None
    assert build_token_verifier(make_settings(FIREBASE_PROJECT_ID="  ")) is None
    assert isinstance(
        build_token_verifier(make_settings(FIREBASE_PROJECT_ID="urban-atc")),
        FirebaseTokenVerifier,
    )


def test_revocation_check_needs_service_account() -> None:
    with pytest.raises(ValueError, match="FIREBASE_CREDENTIALS_PATH"):
        make_settings(FIREBASE_PROJECT_ID="urban-atc", FIREBASE_CHECK_REVOKED=True)


def test_token_expiry_is_read_from_exp_claim(
    monkeypatch: pytest.MonkeyPatch, fake_firebase_app: list[object]
) -> None:
    claims = {"uid": "abc", "exp": 1_797_595_200}
    result = _verifier_returning(monkeypatch, claims).verify("t")
    assert result.expires_at is not None
    assert result.expires_at.timestamp() == 1_797_595_200
    assert result.expires_at.tzinfo is not None


def test_revoking_sessions_needs_service_account(fake_firebase_app: list[object]) -> None:
    verifier = FirebaseTokenVerifier(project_id="urban-atc-test", credentials_path=None)
    with pytest.raises(AuthNotConfiguredError):
        verifier.revoke_sessions("abc")
    assert fake_firebase_app == []
