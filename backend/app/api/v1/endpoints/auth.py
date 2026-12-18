"""Sign-in, token refresh, and who is signed in. The client posts email (or employee ID) and
password to `/auth/login`, then sends the access token as `Authorization: Bearer <token>`."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field

from app.auth import service
from app.auth.dependencies import CurrentUser, get_token_verifier
from app.auth.schemas import CurrentUserResponse, PermissionsResponse
from app.auth.tokens import InvalidTokenError, LocalTokenVerifier
from app.core.exceptions import AuthenticationError, AuthNotConfiguredError
from app.db.session import DbSession
from app.schemas.common import ErrorResponse

AUTH_RESPONSES: dict[int | str, dict[str, object]] = {
    status.HTTP_401_UNAUTHORIZED: {
        "model": ErrorResponse,
        "description": "Missing, invalid or expired ID token",
    },
    status.HTTP_403_FORBIDDEN: {
        "model": ErrorResponse,
        "description": "No active Urban ATC account for this sign-in, or not permitted",
    },
    status.HTTP_503_SERVICE_UNAVAILABLE: {
        "model": ErrorResponse,
        "description": "Authentication or the database is unavailable or not configured",
    },
}

router = APIRouter(prefix="/auth", tags=["Authentication"], responses=AUTH_RESPONSES)


@router.get("/me", summary="The signed-in user")
def read_current_user(user: CurrentUser) -> CurrentUserResponse:
    return CurrentUserResponse.from_user(user)


@router.get("/permissions", summary="What the signed-in user may do")
def read_permissions(user: CurrentUser) -> PermissionsResponse:
    return PermissionsResponse.from_user(user)


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=1, max_length=254, description="Email or employee ID")
    password: str = Field(min_length=1, max_length=256)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=4096)


class TokenResponse(BaseModel):
    id_token: str
    refresh_token: str
    token_type: str = "Bearer"  # noqa: S105 (the scheme name, not a secret)
    expires_in: int
    expires_at: datetime


def _local(verifier: object) -> LocalTokenVerifier:
    if not isinstance(verifier, LocalTokenVerifier):
        raise AuthNotConfiguredError()
    return verifier


def _tokens(verifier: LocalTokenVerifier, user_id: object, email: str) -> TokenResponse:
    issued = verifier.issue(user_id, email)  # type: ignore[arg-type]
    return TokenResponse(
        id_token=issued.access_token,
        refresh_token=issued.refresh_token,
        expires_in=3600,
        expires_at=issued.expires_at,
    )


login_router = APIRouter(prefix="/auth", tags=["Authentication"])


@login_router.post(
    "/login",
    summary="Sign in with email (or employee ID) and password",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
def login(
    body: LoginRequest,
    session: DbSession,
    verifier: Annotated[object, Depends(get_token_verifier)],
) -> TokenResponse:
    local = _local(verifier)
    user = service.check_password(session, body.identifier, body.password)
    return _tokens(local, user.id, user.email)


@login_router.post(
    "/refresh",
    summary="Exchange a refresh token for a new access token",
    responses={401: {"model": ErrorResponse}},
)
def refresh(
    body: RefreshRequest,
    session: DbSession,
    verifier: Annotated[object, Depends(get_token_verifier)],
) -> TokenResponse:
    local = _local(verifier)
    try:
        token = local.verify_refresh(body.refresh_token)
    except InvalidTokenError:
        raise AuthenticationError(
            "Your session has expired. Sign in again.", code="token_expired"
        ) from None
    user = service.authenticate(session, token)
    if not user.is_active:
        raise AuthenticationError("This account is inactive.", code="account_inactive")
    return _tokens(local, user.user_id, user.email)
