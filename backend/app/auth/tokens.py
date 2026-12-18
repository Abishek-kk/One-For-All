"""Sign-in tokens issued by this server (no external identity provider).

`POST /auth/login` checks the email (or employee ID) and password against PostgreSQL and returns
a short-lived access token and a longer-lived refresh token, both HS256 JWTs signed with
SECRET_KEY. Clients send the access token as `Authorization: Bearer <token>`, exactly as they
did with the previous identity provider, so every protected endpoint is unchanged. Role and
department are never read from the token: they are loaded from the user row on each request.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal, Protocol

import jwt

from app.core.config import Settings

TokenFailure = Literal["invalid", "expired", "revoked", "disabled"]

ACCESS_TOKEN_TTL = timedelta(hours=1)
REFRESH_TOKEN_TTL = timedelta(days=30)
_ALGORITHM = "HS256"
_ISSUER = "urban-atc"


@dataclass(frozen=True, slots=True)
class VerifiedToken:
    """What the backend accepts from a verified token. Deliberately no role or department."""

    uid: str
    email: str | None
    email_verified: bool
    # When the access token stops being accepted; None if the verifier cannot say.
    expires_at: datetime | None = None
    # The Urban ATC user the token was issued to (tokens issued by this server).
    user_id: uuid.UUID | None = None


class InvalidTokenError(Exception):
    """The token failed verification. `reason` is safe to log and to return to the client."""

    def __init__(self, reason: TokenFailure) -> None:
        super().__init__(reason)
        self.reason: TokenFailure = reason


class TokenVerifier(Protocol):
    def verify(self, id_token: str) -> VerifiedToken:
        """Return the verified identity, or raise InvalidTokenError."""
        ...


@dataclass(frozen=True, slots=True)
class IssuedTokens:
    access_token: str
    refresh_token: str
    expires_at: datetime


class LocalTokenVerifier:
    """Issues and verifies this server's own tokens."""

    def __init__(self, secret: str) -> None:
        self._secret = secret

    def _encode(
        self, user_id: uuid.UUID, email: str, kind: str, ttl: timedelta
    ) -> tuple[str, datetime]:
        now = datetime.now(UTC)
        expires = now + ttl
        claims = {
            "iss": _ISSUER,
            "sub": str(user_id),
            "email": email,
            "typ": kind,
            "iat": int(now.timestamp()),
            "exp": int(expires.timestamp()),
            "jti": uuid.uuid4().hex,
        }
        return jwt.encode(claims, self._secret, algorithm=_ALGORITHM), expires

    def issue(self, user_id: uuid.UUID, email: str) -> IssuedTokens:
        access, expires = self._encode(user_id, email, "access", ACCESS_TOKEN_TTL)
        refresh, _ = self._encode(user_id, email, "refresh", REFRESH_TOKEN_TTL)
        return IssuedTokens(access_token=access, refresh_token=refresh, expires_at=expires)

    def _decode(self, token: str, kind: str) -> VerifiedToken:
        try:
            claims = jwt.decode(
                token,
                self._secret,
                algorithms=[_ALGORITHM],
                issuer=_ISSUER,
                options={"require": ["exp", "sub", "iss", "typ"]},
            )
        except jwt.ExpiredSignatureError:
            raise InvalidTokenError("expired") from None
        except jwt.PyJWTError:
            raise InvalidTokenError("invalid") from None
        if claims.get("typ") != kind:
            raise InvalidTokenError("invalid")
        try:
            user_id = uuid.UUID(str(claims["sub"]))
        except ValueError:
            raise InvalidTokenError("invalid") from None
        email = claims.get("email")
        return VerifiedToken(
            uid=str(user_id),
            email=email if isinstance(email, str) else None,
            email_verified=True,
            expires_at=datetime.fromtimestamp(claims["exp"], tz=UTC),
            user_id=user_id,
        )

    def verify(self, id_token: str) -> VerifiedToken:
        return self._decode(id_token, "access")

    def verify_refresh(self, refresh_token: str) -> VerifiedToken:
        return self._decode(refresh_token, "refresh")


def build_token_verifier(settings: Settings) -> LocalTokenVerifier:
    return LocalTokenVerifier(settings.SECRET_KEY.get_secret_value())
