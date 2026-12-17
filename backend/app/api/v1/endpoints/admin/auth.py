"""Administrator website sign-in handshake, identity, profile and sign-out.

The website signs in with Firebase Authentication (as the mobile app does) and sends the ID
token as `Authorization: Bearer <token>`. These endpoints accept only active DEPARTMENT_ADMIN
and CENTRAL_ADMIN accounts; a field worker gets `403 admin_access_required`. Role and department
always come from the PostgreSQL user row, never from the client or token claims.

The general `GET /auth/me`, `GET /auth/permissions` and `GET /users/me` keep working for every
role (the mobile app uses them); these add the administrator check and the admin role names.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Body, Depends, status

from app.api.v1.endpoints.auth import AUTH_RESPONSES
from app.auth import service as auth_service
from app.auth.dependencies import AdminUser, get_token_verifier, get_verified_token
from app.auth.firebase import TokenVerifier, VerifiedToken
from app.db.session import DbSession
from app.schemas.admin_auth import (
    AdminIdentity,
    AdminLogoutRequest,
    AdminLogoutResponse,
    AdminProfileResponse,
    AdminVerifyResponse,
)
from app.schemas.common import ErrorResponse
from app.services import admin_auth_service

ADMIN_AUTH_RESPONSES: dict[int | str, dict[str, object]] = {
    **AUTH_RESPONSES,
    status.HTTP_403_FORBIDDEN: {
        "model": ErrorResponse,
        "description": "`admin_access_required` (not an administrator), `account_inactive`, "
        "`account_not_provisioned` or `admin_department_missing`",
    },
}

router = APIRouter(prefix="/auth", tags=["Admin: authentication"], responses=ADMIN_AUTH_RESPONSES)
profile_router = APIRouter(tags=["Admin: authentication"], responses=ADMIN_AUTH_RESPONSES)

Token = Annotated[VerifiedToken, Depends(get_verified_token)]
Verifier = Annotated[TokenVerifier | None, Depends(get_token_verifier)]


@router.post(
    "/verify",
    summary="Verify a Firebase ID token for the administrator website",
    description="Call once after Firebase sign-in. Verifies the token on the server, finds the "
    "provisioned account and checks it is an active administrator. Returns the identity, admin "
    "role, scope and permissions, and when the token expires. `401 token_expired`: refresh the "
    "token (`getIdToken(true)`) and retry once.",
)
def verify(token: Token, user: AdminUser) -> AdminVerifyResponse:
    return AdminVerifyResponse(
        admin=AdminIdentity.from_user(user),
        token_expires_at=token.expires_at,
        verified_at=datetime.now(UTC),
    )


@router.get("/me", summary="The signed-in administrator, admin role, scope and permissions")
def me(user: AdminUser) -> AdminIdentity:
    return AdminIdentity.from_user(user)


@router.post(
    "/logout",
    summary="Sign out of the administrator website",
    description="Records the sign-out in the audit log. The client must discard its tokens. "
    "With `revoke_all_sessions`, the identity's Firebase refresh tokens are revoked on every "
    "device (including the mobile app); already-issued ID tokens are then rejected only when "
    "the server runs with FIREBASE_CHECK_REVOKED=true, otherwise when they expire (≤ 1 hour).",
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ErrorResponse,
            "description": "`session_revocation_unavailable`, `authentication_not_configured` "
            "(no service account) or `authentication_unavailable`",
        }
    },
)
def logout(
    token: Token,
    user: AdminUser,
    session: DbSession,
    verifier: Verifier,
    body: Annotated[AdminLogoutRequest | None, Body()] = None,
) -> AdminLogoutResponse:
    revoke = body.revoke_all_sessions if body else False
    revoked = admin_auth_service.logout(session, user, token, verifier, revoke_all_sessions=revoke)
    return AdminLogoutResponse(
        sessions_revoked=revoked,
        message=(
            "Signed out. Refresh tokens were revoked on every device."
            if revoked
            else "Signed out. Discard the stored tokens on this device."
        ),
    )


@profile_router.get("/profile", summary="The signed-in administrator's full profile")
def profile(user: AdminUser, session: DbSession) -> AdminProfileResponse:
    return AdminProfileResponse.from_models(auth_service.get_profile(session, user.user_id), user)
