"""Application errors and the handlers that turn every error into the same safe JSON shape.

Error body: {"error": {"code": "...", "message": "...", "details": [...] (validation only)}}
"""

from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import get_logger

logger = get_logger(__name__)


class AppError(Exception):
    """Base class for errors raised deliberately by services and routes."""

    status_code: int = status.HTTP_400_BAD_REQUEST
    code: str = "bad_request"

    headers: dict[str, str] | None = None

    def __init__(self, message: str, *, code: str | None = None, status_code: int | None = None):
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code


class NotFoundError(AppError):
    status_code = status.HTTP_404_NOT_FOUND
    code = "not_found"


class ConflictError(AppError):
    """409: the request is valid but conflicts with the record's current state."""

    status_code = status.HTTP_409_CONFLICT
    code = "conflict"


class UnprocessableError(AppError):
    """422 raised by services, for input that is well-formed but refers to something unusable."""

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    code = "unprocessable"


class AuthenticationError(AppError):
    """401: no credentials, or credentials that could not be verified."""

    status_code = status.HTTP_401_UNAUTHORIZED
    code = "not_authenticated"
    headers = {"WWW-Authenticate": "Bearer"}


class PermissionDeniedError(AppError):
    """403: the caller is authenticated but may not do this."""

    status_code = status.HTTP_403_FORBIDDEN
    code = "forbidden"

    def __init__(
        self, message: str = "You do not have permission to do this.", *, code: str | None = None
    ) -> None:
        super().__init__(message, code=code)


class AuthNotConfiguredError(AppError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "authentication_not_configured"

    def __init__(self) -> None:
        super().__init__("Authentication is not configured on this server.")


class AuthProviderUnavailableError(AppError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "authentication_unavailable"

    def __init__(self) -> None:
        super().__init__("Sign-in could not be checked right now. Try again shortly.")


class DatabaseUnavailableError(AppError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "database_unavailable"

    def __init__(self, message: str = "The database is temporarily unavailable.") -> None:
        super().__init__(message)


class DatabaseNotConfiguredError(DatabaseUnavailableError):
    code = "database_not_configured"

    def __init__(self) -> None:
        super().__init__("The database is not configured.")


def _error_response(
    status_code: int,
    code: str,
    message: str,
    details: list[Any] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    error: dict[str, Any] = {"code": code, "message": message}
    if details is not None:
        error["details"] = details
    return JSONResponse(status_code=status_code, content={"error": error}, headers=headers)


def _status_code_name(status_code: int) -> str:
    try:
        return HTTPStatus(status_code).phrase.lower().replace(" ", "_").replace("-", "_")
    except ValueError:
        return "http_error"


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return _error_response(exc.status_code, exc.code, exc.message, headers=exc.headers)


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    message = exc.detail if isinstance(exc.detail, str) else HTTPStatus(exc.status_code).phrase
    return _error_response(
        exc.status_code,
        _status_code_name(exc.status_code),
        message,
        headers=exc.headers,
    )


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    # Drop the submitted values ("input") so request data is never echoed back.
    details = [
        {key: value for key, value in error.items() if key in ("loc", "msg", "type")}
        for error in exc.errors()
    ]
    return _error_response(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "validation_error",
        "The request is not valid.",
        jsonable_encoder(details),
    )


async def database_connection_error_handler(request: Request, exc: Exception) -> JSONResponse:
    # Log the error type only: driver messages can include host and connection details.
    logger.error(
        "Database unavailable",
        extra={"method": request.method, "path": request.url.path, "error": type(exc).__name__},
    )
    error = DatabaseUnavailableError()
    return _error_response(error.status_code, error.code, error.message)


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error", extra={"method": request.method, "path": request.url.path})
    return _error_response(
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        "internal_error",
        "An unexpected error occurred.",
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    # Connection failures and pool exhaustion while handling a request.
    app.add_exception_handler(OperationalError, database_connection_error_handler)
    app.add_exception_handler(PoolTimeoutError, database_connection_error_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
