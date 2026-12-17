"""Helpers shared by the incident and planned-work services."""

import uuid
from collections.abc import Mapping
from typing import Any

from geoalchemy2 import WKBElement
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, PermissionDeniedError, UnprocessableError
from app.core.security import AuthenticatedUser, can_access_record
from app.models import AuditLog, Department
from app.models.enums import EntityType
from app.schemas.reports import EvidenceReference
from app.utils.geo import geojson_to_db


def resolve_department(
    session: Session, department_id: uuid.UUID | None, department: str | None
) -> Department:
    """The department named by ID, code (WATER) or display name (Water Management)."""
    if department_id is not None:
        found = session.get(Department, department_id)
    else:
        text = (department or "").strip()
        found = session.scalars(
            select(Department).where(
                or_(Department.code == text.upper().replace(" ", "_"), Department.name == text)
            )
        ).first()
    if found is None:
        raise UnprocessableError("Unknown department.", code="invalid_department")
    if not found.is_active:
        raise UnprocessableError("This department is not active.", code="invalid_department")
    return found


def gps_point(latitude: float | None, longitude: float | None) -> WKBElement | None:
    """EPSG:4326 point. GeoJSON order is [longitude, latitude]."""
    if latitude is None or longitude is None:
        return None
    return geojson_to_db({"type": "Point", "coordinates": [longitude, latitude]})


def evidence_rows(
    references: list[EvidenceReference],
    *,
    uploaded_by: uuid.UUID,
    location: WKBElement | None,
    accuracy: float | None,
) -> list[dict[str, Any]]:
    return [
        {
            "uploaded_by": uploaded_by,
            "file_url": ref.file_url,
            "file_type": ref.file_type,
            "file_size": ref.file_size,
            "captured_at": ref.captured_at,
            "description": ref.description,
            "location": location,
            "location_accuracy_m": accuracy if location is not None else None,
        }
        for ref in references
    ]


def ensure_can_view(
    user: AuthenticatedUser, *, department_id: uuid.UUID, owner_id: uuid.UUID | None
) -> None:
    """Admins: their department (central: all). Field workers: their own submissions."""
    if not can_access_record(user, department_id=department_id, owner_ids=[owner_id]):
        raise PermissionDeniedError("You do not have access to this record.")


def ensure_not_own_submission(user: AuthenticatedUser, owner_id: uuid.UUID | None) -> None:
    if owner_id is not None and owner_id == user.user_id:
        raise PermissionDeniedError(
            "You cannot change the status of your own submission.", code="own_submission"
        )


def ensure_transition[S](transitions: Mapping[S, frozenset[S]], current: S, new: S) -> None:
    if new not in transitions.get(current, frozenset()):
        raise ConflictError(
            f"Status cannot change from {current} to {new}.", code="invalid_status_transition"
        )


def audit(
    session: Session,
    user: AuthenticatedUser,
    *,
    action: str,
    entity_type: EntityType,
    entity_id: uuid.UUID,
    old_status: str | None,
    new_status: str,
    description: str | None = None,
    extra: Mapping[str, Any] | None = None,
) -> None:
    """One append-only audit row: who, which record, what, previous and new status, when
    (created_at, set by the database)."""
    session.add(
        AuditLog(
            actor_id=user.user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            old_values={"status": old_status} if old_status is not None else None,
            new_values={"status": new_status, **(extra or {})},
            description=description,
        )
    )
