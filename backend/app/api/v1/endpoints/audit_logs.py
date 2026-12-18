"""The audit log, read-only.

Every operational change is appended to the audit log by the service that makes it. These
endpoints only read it; there is no way to add, change or delete entries through the API.
Administrators (department_operations:monitor) see the entries in their scope.
"""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.v1.endpoints.auth import AUTH_RESPONSES
from app.auth.dependencies import require_permissions
from app.core.security import AuthenticatedUser, Permission
from app.db.session import DbSession
from app.models.enums import EntityType
from app.schemas.audit import AuditFacets, AuditLogPage
from app.services import audit_service as service

router = APIRouter(prefix="/audit-logs", tags=["Audit log"], responses=AUTH_RESPONSES)

Monitor = Annotated[
    AuthenticatedUser, Depends(require_permissions(Permission.DEPARTMENT_OPERATIONS_MONITOR))
]


@router.get("", summary="Audit log entries in your scope, newest first")
def list_audit_logs(
    user: Monitor,
    session: DbSession,
    actor_id: uuid.UUID | None = None,
    system: Annotated[
        bool, Query(description="Only entries made by Urban ATC itself (no person)")
    ] = False,
    action: Annotated[list[str] | None, Query(description="Repeatable, e.g. TASK_ASSIGNED")] = None,
    entity_type: EntityType | None = None,
    entity_id: uuid.UUID | None = None,
    since: Annotated[datetime | None, Query(description="Inclusive")] = None,
    until: Annotated[datetime | None, Query(description="Exclusive")] = None,
    q: Annotated[
        str | None, Query(max_length=100, description="Text in the action or description")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AuditLogPage:
    return AuditLogPage.model_validate(
        service.listing(
            session,
            user,
            actor_id=actor_id,
            system_only=system,
            actions=action,
            entity_type=entity_type,
            entity_id=entity_id,
            since=since,
            until=until,
            search=q,
            limit=limit,
            offset=offset,
        )
    )


@router.get("/facets", summary="Actions and entity types present in your scope, for filters")
def audit_log_facets(user: Monitor, session: DbSession) -> AuditFacets:
    return AuditFacets.model_validate(service.facets(session, user))
