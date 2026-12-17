"""Who is signed in, and what they may do. There is no login endpoint: the client signs in with
Firebase Authentication and sends its ID token as `Authorization: Bearer <token>`."""

from fastapi import APIRouter, status

from app.auth.dependencies import CurrentUser
from app.auth.schemas import CurrentUserResponse, PermissionsResponse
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
