"""Firebase ID token verification through the Firebase Admin SDK.

The SDK checks the token's signature against Google's public keys, its expiry and issue time,
and that it was issued for this Firebase project (audience and issuer). Only the UID and email
are taken from the token; any role or department claim in it is ignored.

Tokens and credentials are never logged; failures are logged by kind only.
"""

import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol

import firebase_admin
from firebase_admin import auth, credentials, exceptions

from app.core.config import Settings
from app.core.exceptions import AuthNotConfiguredError, AuthProviderUnavailableError
from app.core.logging import get_logger

logger = get_logger(__name__)

FIREBASE_APP_NAME = "urban-atc"

TokenFailure = Literal["invalid", "expired", "revoked", "disabled"]


@dataclass(frozen=True, slots=True)
class VerifiedToken:
    """What the backend accepts from a verified ID token. Deliberately no role or department."""

    uid: str
    email: str | None
    email_verified: bool
    # When the ID token stops being accepted (its `exp` claim); None if the verifier cannot say.
    expires_at: datetime | None = None


class InvalidTokenError(Exception):
    """The token failed verification. `reason` is safe to log and to return to the client."""

    def __init__(self, reason: TokenFailure) -> None:
        super().__init__(reason)
        self.reason: TokenFailure = reason


class TokenVerifier(Protocol):
    def verify(self, id_token: str) -> VerifiedToken:
        """Return the verified identity, or raise InvalidTokenError,
        AuthNotConfiguredError or AuthProviderUnavailableError."""
        ...


class FirebaseTokenVerifier:
    """Initialises the Firebase Admin app once, on first use, so the API starts (and tests run)
    even when the credentials are missing; requests then get 503 instead."""

    def __init__(
        self,
        *,
        project_id: str | None,
        credentials_path: Path | None,
        check_revoked: bool = False,
    ) -> None:
        self._project_id = project_id
        self._credentials_path = credentials_path
        self._check_revoked = check_revoked
        self._app: firebase_admin.App | None = None
        self._lock = threading.Lock()

    def _get_app(self) -> firebase_admin.App:
        if self._app is None:
            with self._lock:
                if self._app is None:
                    self._app = self._initialize()
        return self._app

    def _initialize(self) -> firebase_admin.App:
        try:
            return firebase_admin.get_app(FIREBASE_APP_NAME)
        except ValueError:
            pass
        credential = None
        if self._credentials_path is not None:
            try:
                credential = credentials.Certificate(str(self._credentials_path))
            except (OSError, ValueError) as exc:
                # The exception type only: the message could quote the file's contents.
                logger.error(
                    "Firebase service account could not be loaded",
                    extra={"error": type(exc).__name__},
                )
                raise AuthNotConfiguredError() from None
        options = {"projectId": self._project_id} if self._project_id else None
        try:
            app = firebase_admin.initialize_app(credential, options, name=FIREBASE_APP_NAME)
        except ValueError:
            # Initialised concurrently by another verifier in this process.
            return firebase_admin.get_app(FIREBASE_APP_NAME)
        logger.info("Firebase Admin initialised", extra={"firebase_project": self._project_id})
        return app

    def verify(self, id_token: str) -> VerifiedToken:
        app = self._get_app()
        try:
            claims = auth.verify_id_token(id_token, app=app, check_revoked=self._check_revoked)
        # Expired and revoked are subclasses of InvalidIdTokenError, so they come first.
        except auth.ExpiredIdTokenError:
            raise InvalidTokenError("expired") from None
        except auth.RevokedIdTokenError:
            raise InvalidTokenError("revoked") from None
        except auth.UserDisabledError:
            raise InvalidTokenError("disabled") from None
        except auth.InvalidIdTokenError:
            raise InvalidTokenError("invalid") from None
        except auth.CertificateFetchError:
            logger.error("Could not fetch Firebase token signing keys")
            raise AuthProviderUnavailableError() from None
        except ValueError:
            # Malformed input (not a JWT, wrong type).
            raise InvalidTokenError("invalid") from None

        uid = claims.get("uid") or claims.get("sub")
        if not isinstance(uid, str) or not uid.strip():
            raise InvalidTokenError("invalid")
        email = claims.get("email")
        expiry = claims.get("exp")
        return VerifiedToken(
            uid=uid,
            email=email if isinstance(email, str) else None,
            email_verified=claims.get("email_verified") is True,
            expires_at=(
                datetime.fromtimestamp(expiry, tz=UTC) if isinstance(expiry, int | float) else None
            ),
        )

    def revoke_sessions(self, uid: str) -> None:
        """Revoke every refresh token of `uid` (all devices). Needs the service account. ID
        tokens already issued stay valid until they expire unless FIREBASE_CHECK_REVOKED=true."""
        if self._credentials_path is None:
            raise AuthNotConfiguredError()
        app = self._get_app()
        try:
            auth.revoke_refresh_tokens(uid, app=app)
        except (auth.UserNotFoundError, ValueError):
            # Nothing to revoke for an identity Firebase no longer knows.
            return
        except exceptions.FirebaseError:
            logger.error("Firebase session revocation failed")
            raise AuthProviderUnavailableError() from None


def build_token_verifier(settings: Settings) -> TokenVerifier | None:
    """None when Firebase is not configured: protected endpoints then answer 503."""
    if not settings.firebase_configured:
        return None
    return FirebaseTokenVerifier(
        project_id=settings.FIREBASE_PROJECT_ID,
        credentials_path=settings.FIREBASE_CREDENTIALS_PATH,
        check_revoked=settings.FIREBASE_CHECK_REVOKED,
    )
