"""User profile. Only the caller's own profile: user management arrives with later phases."""

from fastapi import APIRouter

from app.api.v1.endpoints.auth import AUTH_RESPONSES
from app.auth import service
from app.auth.dependencies import CurrentUser
from app.auth.schemas import UserProfileResponse
from app.db.session import DbSession

router = APIRouter(prefix="/users", tags=["Users"], responses=AUTH_RESPONSES)


@router.get("/me", summary="The signed-in user's profile")
def read_my_profile(user: CurrentUser, session: DbSession) -> UserProfileResponse:
    return UserProfileResponse.from_model(service.get_profile(session, user.user_id))
