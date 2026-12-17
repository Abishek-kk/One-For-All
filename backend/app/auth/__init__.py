"""Authentication (Firebase ID tokens) and the dependencies that enforce authorization."""

from app.auth.dependencies import (
    CurrentUser,
    get_current_active_user,
    get_current_user,
    get_verified_token,
    require_permissions,
    require_roles,
)
from app.auth.firebase import VerifiedToken, build_token_verifier

__all__ = [
    "CurrentUser",
    "VerifiedToken",
    "build_token_verifier",
    "get_current_active_user",
    "get_current_user",
    "get_verified_token",
    "require_permissions",
    "require_roles",
]
