"""Read-only views of the audit log (GET /audit-logs)."""

import uuid
from datetime import datetime
from typing import Any

from app.models.enums import EntityType
from app.schemas.base import ResponseSchema


class AuditActor(ResponseSchema):
    id: uuid.UUID
    full_name: str
    employee_id: str
    role: str
    department: str | None


class AuditEntry(ResponseSchema):
    id: int
    created_at: datetime
    # Null: Urban ATC itself (automated analysis, scheduled jobs, rules).
    actor: AuditActor | None
    action: str
    entity_type: EntityType
    entity_id: uuid.UUID | None
    # Human reference for the entity, e.g. INC-000001 or AP-000001; null when unknown.
    entity_label: str | None
    description: str | None
    old_values: dict[str, Any] | None
    new_values: dict[str, Any] | None


class AuditLogPage(ResponseSchema):
    items: list[AuditEntry]
    total: int
    limit: int
    offset: int


class AuditFacets(ResponseSchema):
    """Values for the filter controls, within the caller's scope."""

    actions: list[str]
    entity_types: list[EntityType]
