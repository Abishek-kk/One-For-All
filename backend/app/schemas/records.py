"""Evidence, audit log entries and notifications."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Self

from pydantic import AwareDatetime, Field, StringConstraints, model_validator

from app.models.enums import EntityType, NotificationType
from app.schemas.base import InputSchema, LongText, ResponseSchema, Title
from app.schemas.geo import PointFromDB, PointGeometry

MimeType = Annotated[
    str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^[a-z]+/[a-z0-9.+-]+$")
]
# Object storage reference: an https URL or a storage bucket URI (gs://, s3://).
FileUrl = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=2048, pattern=r"^(https?|gs|s3)://\S+$"),
]
ActionCode = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Z][A-Z0-9_]*$", max_length=64)
]

# ---------------------------------------------------------------------------- evidence


class EvidenceCreate(InputSchema):
    """Metadata for a file already placed in storage. Attach it to exactly one record."""

    incident_id: uuid.UUID | None = None
    planned_work_id: uuid.UUID | None = None
    task_id: uuid.UUID | None = None
    verification_id: uuid.UUID | None = None
    file_url: FileUrl
    file_type: MimeType
    file_size: int = Field(gt=0)
    description: LongText | None = None
    captured_at: AwareDatetime | None = None
    location: PointGeometry | None = None
    location_accuracy_m: float | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _exactly_one_subject(self) -> Self:
        subjects = (self.incident_id, self.planned_work_id, self.task_id, self.verification_id)
        if sum(subject is not None for subject in subjects) != 1:
            raise ValueError(
                "Attach evidence to exactly one of incident_id, planned_work_id, task_id "
                "or verification_id."
            )
        return self


class EvidenceUpdate(InputSchema):
    """The file and what it is attached to are fixed; only the description can change."""

    description: LongText | None = None


class EvidenceResponse(ResponseSchema):
    id: uuid.UUID
    uploaded_by: uuid.UUID
    incident_id: uuid.UUID | None
    planned_work_id: uuid.UUID | None
    task_id: uuid.UUID | None
    verification_id: uuid.UUID | None
    file_url: str
    file_type: str
    file_size: int
    description: str | None
    captured_at: datetime | None
    uploaded_at: datetime
    location: PointFromDB | None
    location_accuracy_m: float | None


# --------------------------------------------------------------------------- audit log


class AuditLogCreate(InputSchema):
    """Written by services, never by API clients. There is no update schema: entries are
    append-only."""

    actor_id: uuid.UUID | None = None
    action: ActionCode
    entity_type: EntityType
    entity_id: uuid.UUID | None = None
    old_values: dict[str, Any] | None = None
    new_values: dict[str, Any] | None = None
    description: LongText | None = None


class AuditLogResponse(ResponseSchema):
    id: int
    actor_id: uuid.UUID | None
    action: str
    entity_type: EntityType
    entity_id: uuid.UUID | None
    old_values: dict[str, Any] | None
    new_values: dict[str, Any] | None
    description: str | None
    created_at: datetime


# ----------------------------------------------------------------------- notifications


class NotificationCreate(InputSchema):
    recipient_id: uuid.UUID
    title: Title
    message: LongText
    notification_type: NotificationType
    related_entity_type: EntityType | None = None
    related_entity_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _complete_link(self) -> Self:
        if (self.related_entity_type is None) != (self.related_entity_id is None):
            raise ValueError("Give both related_entity_type and related_entity_id, or neither.")
        return self


class NotificationUpdate(InputSchema):
    """Marks a notification read or unread; the service sets read_at to match."""

    is_read: bool


class NotificationResponse(ResponseSchema):
    id: uuid.UUID
    recipient_id: uuid.UUID
    title: str
    message: str
    notification_type: NotificationType
    related_entity_type: EntityType | None
    related_entity_id: uuid.UUID | None
    is_read: bool
    created_at: datetime
    read_at: datetime | None
