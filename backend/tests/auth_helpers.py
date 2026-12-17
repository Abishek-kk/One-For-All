"""Test doubles for authentication. These MOCK Firebase: no real ID token is verified."""

import uuid

from app.auth.firebase import InvalidTokenError, VerifiedToken
from app.core.security import AuthenticatedUser
from app.models.enums import DepartmentCode, RoleCode

WATER_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
ELECTRICITY_ID = uuid.UUID("00000000-0000-4000-8000-000000000002")


class FakeTokenVerifier:
    """Stands in for FirebaseTokenVerifier. `tokens` maps a token string to the identity it
    proves, or to the failure reason Firebase would report."""

    def __init__(self, tokens: dict[str, VerifiedToken | str] | None = None) -> None:
        self.tokens = tokens or {}
        self.seen: list[str] = []

    def verify(self, id_token: str) -> VerifiedToken:
        self.seen.append(id_token)
        result = self.tokens.get(id_token, "invalid")
        if isinstance(result, str):
            raise InvalidTokenError(result)  # type: ignore[arg-type]
        return result


def make_user(
    role: RoleCode,
    *,
    department_id: uuid.UUID | None = WATER_ID,
    is_active: bool = True,
    user_id: uuid.UUID | None = None,
) -> AuthenticatedUser:
    if role is RoleCode.CENTRAL_ADMIN:
        department_id = None
    department_code = {WATER_ID: DepartmentCode.WATER, ELECTRICITY_ID: DepartmentCode.ELECTRICITY}
    return AuthenticatedUser(
        user_id=user_id or uuid.uuid4(),
        full_name=f"Test {role.title()}",
        email=f"{role.lower()}@city.gov.in",
        role=role,
        role_name=role.replace("_", " ").title(),
        department_id=department_id,
        department_code=department_code.get(department_id) if department_id else None,
        department_name="Water Management" if department_id == WATER_ID else None,
        is_active=is_active,
    )
