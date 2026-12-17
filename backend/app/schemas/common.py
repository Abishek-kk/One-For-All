from typing import Literal

from pydantic import BaseModel, Field

ApiStatus = Literal["ok"]


class RootResponse(BaseModel):
    name: str = Field(examples=["Urban ATC API"])
    description: str
    version: str = Field(examples=["1.0.0"])
    status: ApiStatus
    docs_url: str = Field(examples=["/docs"])
    health_url: str = Field(examples=["/api/v1/health"])


class HealthResponse(BaseModel):
    name: str = Field(examples=["Urban ATC API"])
    status: ApiStatus
    version: str = Field(examples=["1.0.0"])
    environment: str = Field(examples=["development"])


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[dict[str, object]] | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody


DatabaseStatus = Literal["ok", "unavailable", "not_configured"]


class ReadinessChecks(BaseModel):
    database: DatabaseStatus = Field(
        description="ok: SELECT 1 succeeded on a real connection. unavailable: the connection or "
        "query failed. not_configured: DATABASE_URL is not set."
    )


class ReadinessResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    checks: ReadinessChecks
