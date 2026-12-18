"""FastAPI dependencies for authentication and authorization.

    @router.get("/things")
    def list_things(user: CurrentUser, session: DbSession): ...

    @router.post("/verifications/{id}/decision")
    def decide(user: Annotated[AuthenticatedUser, Depends(require_permissions(
        Permission.REPORT_VERIFY))], ...): ...

401: no token, or a token that fails verification. 403: a verified caller without an active,
provisioned account, or without the permission. Endpoints must still call
`ensure_record_access` / `scope_filter` for the records they touch (department isolation).
"""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.auth import service
from app.auth.tokens import InvalidTokenError, TokenVerifier, VerifiedToken
from app.core.exceptions import AuthenticationError, AuthNotConfiguredError
from app.core.logging import get_logger
from app.core.security import (
    AuthenticatedUser,
    Permission,
    ensure_active,
    ensure_admin,
    ensure_permissions,
    ensure_roles,
    ensure_system_admin,
)
from app.db.session import DbSession
from app.models.enums import RoleCode

logger = get_logger(__name__)

# auto_error=False: missing or non-Bearer credentials get the API's own 401 body.
bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="AccessToken",
    description="An access token from `POST /api/v1/auth/login`: `Authorization: Bearer <token>`.",
)

_TOKEN_ERRORS = {
    "invalid": ("invalid_token", "The sign-in token is not valid."),
    "expired": ("token_expired", "The sign-in token has expired. Sign in again."),
    "revoked": ("token_revoked", "The sign-in token has been revoked. Sign in again."),
    "disabled": ("account_disabled", "This sign-in account is disabled."),
}


def get_token_verifier(request: Request) -> TokenVerifier | None:
    return request.app.state.token_verifier


def get_verified_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    verifier: Annotated[TokenVerifier | None, Depends(get_token_verifier)],
) -> VerifiedToken:
    if credentials is None or not credentials.credentials.strip():
        raise AuthenticationError("Authentication is required.")
    if verifier is None:
        raise AuthNotConfiguredError()
    try:
        return verifier.verify(credentials.credentials.strip())
    except InvalidTokenError as exc:
        code, message = _TOKEN_ERRORS[exc.reason]
        logger.info("ID token rejected", extra={"reason": exc.reason})
        raise AuthenticationError(message, code=code) from None


# The token parameter comes first, so a request without credentials gets 401 before any
# database work.
def get_current_user(
    token: Annotated[VerifiedToken, Depends(get_verified_token)], session: DbSession
) -> AuthenticatedUser:
    """The provisioned user behind the token, active or not."""
    return service.authenticate(session, token)


def get_current_active_user(
    user: Annotated[AuthenticatedUser, Depends(get_current_user)],
) -> AuthenticatedUser:
    ensure_active(user)
    return user


CurrentUser = Annotated[AuthenticatedUser, Depends(get_current_active_user)]


def require_permissions(*permissions: Permission) -> Callable[..., AuthenticatedUser]:
    """Dependency: the current active user, who must hold every one of `permissions`."""

    def dependency(user: CurrentUser) -> AuthenticatedUser:
        ensure_permissions(user, *permissions)
        return user

    return dependency


def require_roles(*roles: RoleCode) -> Callable[..., AuthenticatedUser]:
    """Dependency: the current active user, whose role must be one of `roles`."""

    def dependency(user: CurrentUser) -> AuthenticatedUser:
        ensure_roles(user, *roles)
        return user

    return dependency


def get_current_admin(user: CurrentUser) -> AuthenticatedUser:
    """Dependency: an active department or system administrator (403 `admin_access_required`
    for field workers)."""
    ensure_admin(user)
    return user


def get_current_system_admin(user: CurrentUser) -> AuthenticatedUser:
    ensure_system_admin(user)
    return user


AdminUser = Annotated[AuthenticatedUser, Depends(get_current_admin)]
SystemAdminUser = Annotated[AuthenticatedUser, Depends(get_current_system_admin)]


def require_admin_permissions(*permissions: Permission) -> Callable[..., AuthenticatedUser]:
    """Dependency: an administrator who also holds every one of `permissions`."""

    def dependency(user: AdminUser) -> AuthenticatedUser:
        ensure_permissions(user, *permissions)
        return user

    return dependency
