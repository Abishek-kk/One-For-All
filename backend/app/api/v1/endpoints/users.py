"""User profiles: your own, and other people's for administrators.

Administrators (department_records:read) can look up anyone's name, employee ID, role and
department, so records show who reported, reviewed or approved something. Contact details
(email, phone) are included only for the caller themselves, for a central administrator, and
for a department administrator looking up someone in their own department. Field workers can
look up only themselves.
"""

import uuid

from fastapi import APIRouter, status
from pydantic import BaseModel

from app.api.v1.endpoints.auth import AUTH_RESPONSES
from app.auth import service
from app.auth.dependencies import CurrentUser
from app.auth.schemas import AccountStatus, DepartmentSummary, RoleSummary, UserProfileResponse
from app.core.exceptions import NotFoundError
from app.core.security import AccessScope, Permission
from app.db.session import DbSession
from app.schemas.common import ErrorResponse

router = APIRouter(prefix="/users", tags=["Users"], responses=AUTH_RESPONSES)


class UserSummaryResponse(BaseModel):
    id: uuid.UUID
    employee_id: str
    full_name: str
    role: RoleSummary
    department: DepartmentSummary | None
    account_status: AccountStatus
    # Null when the caller may not see this person's contact details.
    email: str | None
    phone_number: str | None


@router.get("/me", summary="The signed-in user's profile")
def read_my_profile(user: CurrentUser, session: DbSession) -> UserProfileResponse:
    return UserProfileResponse.from_model(service.get_profile(session, user.user_id))


@router.get(
    "/{user_id}",
    summary="Another user's name, employee ID, role and department (administrators)",
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": "Not found"}},
)
def read_user(user_id: uuid.UUID, user: CurrentUser, session: DbSession) -> UserSummaryResponse:
    is_self = user_id == user.user_id
    if not is_self and not user.has_permission(Permission.DEPARTMENT_RECORDS_READ):
        # The same answer as for an unknown ID, so workers cannot probe for accounts.
        raise NotFoundError("User not found.")
    target = service.get_profile(session, user_id)
    contact = (
        is_self
        or user.scope is AccessScope.CITY
        or (user.department_id is not None and target.department_id == user.department_id)
    )
    department = target.department
    return UserSummaryResponse(
        id=target.id,
        employee_id=target.employee_id,
        full_name=target.full_name,
        role=RoleSummary(code=target.role.code, name=target.role.name),
        department=(
            DepartmentSummary(id=department.id, code=department.code, name=department.name)
            if department
            else None
        ),
        account_status="ACTIVE" if target.is_active else "INACTIVE",
        email=target.email if contact else None,
        phone_number=target.phone_number if contact else None,
    )
