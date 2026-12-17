"""Map a verified Firebase identity to the Urban ATC user in PostgreSQL.

No endpoint creates users from a sign-in: accounts, roles and departments are provisioned by a
CENTRAL_ADMIN (see `ensure_can_assign_role`) or a trusted script. A provisioned account is
linked to its Firebase identity either by setting `firebase_uid` when provisioning, or on the
first sign-in whose Firebase email is verified and equals the account's email.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.auth.firebase import VerifiedToken
from app.core.exceptions import NotFoundError, PermissionDeniedError
from app.core.logging import get_logger
from app.core.security import AuthenticatedUser
from app.models import AuditLog, User
from app.models.enums import EntityType

logger = get_logger(__name__)

IDENTITY_LINKED_ACTION = "FIREBASE_IDENTITY_LINKED"


def _load(session: Session, *criteria: object) -> User | None:
    statement = (
        select(User).options(joinedload(User.role), joinedload(User.department)).where(*criteria)  # type: ignore[arg-type]
    )
    return session.scalars(statement).unique().one_or_none()


def find_user_by_firebase_uid(session: Session, firebase_uid: str) -> User | None:
    return _load(session, User.firebase_uid == firebase_uid)


def _link_by_verified_email(session: Session, token: VerifiedToken) -> User | None:
    """First sign-in of a provisioned account. Only with a Firebase-verified email, and only
    for an account not yet linked to any Firebase identity."""
    if not token.email or not token.email_verified:
        return None
    email = token.email.strip().lower()
    user = session.scalars(
        select(User).where(User.email == email, User.firebase_uid.is_(None)).with_for_update()
    ).one_or_none()
    if user is None:
        return None
    if not user.is_active:
        # Not linked; reported as inactive by the caller.
        return _load(session, User.id == user.id)

    user.firebase_uid = token.uid
    session.add(
        AuditLog(
            actor_id=user.id,
            action=IDENTITY_LINKED_ACTION,
            entity_type=EntityType.USER,
            entity_id=user.id,
            old_values={"firebase_uid": None},
            new_values={"firebase_uid": token.uid},
            description="Firebase identity linked on first sign-in (verified email).",
        )
    )
    try:
        session.commit()
    except IntegrityError:
        # A concurrent first sign-in linked it already.
        session.rollback()
    else:
        logger.info("Firebase identity linked", extra={"user_id": str(user.id)})
    return find_user_by_firebase_uid(session, token.uid)


def to_authenticated_user(user: User) -> AuthenticatedUser:
    department = user.department
    return AuthenticatedUser(
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=user.role.code,
        role_name=user.role.name,
        department_id=user.department_id,
        department_code=department.code if department else None,
        department_name=department.name if department else None,
        is_active=user.is_active and (department is None or department.is_active),
    )


def authenticate(session: Session, token: VerifiedToken) -> AuthenticatedUser:
    """The application user behind a verified token. Raises 403 when there is none."""
    user = find_user_by_firebase_uid(session, token.uid)
    if user is None:
        user = _link_by_verified_email(session, token)
    if user is None:
        logger.info("Sign-in without a provisioned account")
        raise PermissionDeniedError(
            "No Urban ATC account is linked to this sign-in. Ask an administrator to set one up.",
            code="account_not_provisioned",
        )
    return to_authenticated_user(user)


def get_profile(session: Session, user_id: uuid.UUID) -> User:
    user = _load(session, User.id == user_id)
    if user is None:
        raise NotFoundError("User not found.")
    return user
