"""Administrator sign-out. Firebase ID tokens are stateless, so the server cannot end one: the
client discards its tokens. On request the server also revokes the identity's Firebase refresh
tokens (every device), so no new ID token can be issued. Either way the sign-out is audited."""

from typing import Protocol, runtime_checkable

from sqlalchemy.orm import Session

from app.auth.firebase import TokenVerifier, VerifiedToken
from app.core.exceptions import AppError
from app.core.security import AuthenticatedUser
from app.models import AuditLog
from app.models.enums import EntityType

SIGNED_OUT_ACTION = "ADMIN_SIGNED_OUT"


@runtime_checkable
class SessionRevoker(Protocol):
    def revoke_sessions(self, uid: str) -> None: ...


class SessionRevocationUnavailableError(AppError):
    status_code = 503
    code = "session_revocation_unavailable"


def logout(
    session: Session,
    user: AuthenticatedUser,
    token: VerifiedToken,
    verifier: TokenVerifier | None,
    *,
    revoke_all_sessions: bool,
) -> bool:
    """Record the sign-out; revoke refresh tokens first when asked. Returns whether they were."""
    revoked = False
    if revoke_all_sessions:
        if not isinstance(verifier, SessionRevoker):
            raise SessionRevocationUnavailableError(
                "This server cannot revoke sign-in sessions. Sign-out still ends this session."
            )
        verifier.revoke_sessions(token.uid)
        revoked = True
    session.add(
        AuditLog(
            actor_id=user.user_id,
            action=SIGNED_OUT_ACTION,
            entity_type=EntityType.USER,
            entity_id=user.user_id,
            new_values={"sessions_revoked": revoked, "role": user.role.value},
            description="Administrator signed out of the administrator website.",
        )
    )
    session.commit()
    return revoked
