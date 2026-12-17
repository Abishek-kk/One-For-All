"""Enumerations shared by models and API schemas.

Stored as VARCHAR with a CHECK constraint (see `app.models.types.enum_column`), not as native
PostgreSQL enum types: adding a value later is then a simple constraint change in a migration.
"""

from enum import StrEnum


class DepartmentCode(StrEnum):
    WATER = "WATER"
    ROADS_TRAFFIC = "ROADS_TRAFFIC"
    ELECTRICITY = "ELECTRICITY"
    WASTE_MANAGEMENT = "WASTE_MANAGEMENT"


class RoleCode(StrEnum):
    FIELD_WORKER = "FIELD_WORKER"
    DEPARTMENT_ADMIN = "DEPARTMENT_ADMIN"
    CENTRAL_ADMIN = "CENTRAL_ADMIN"


class AssetCategory(StrEnum):
    WATER_PIPELINE = "WATER_PIPELINE"
    # Towers, pumping stations, treatment works, valves.
    WATER_ASSET = "WATER_ASSET"
    ROAD = "ROAD"
    ELECTRICITY_LINE = "ELECTRICITY_LINE"
    ELECTRICITY_ASSET = "ELECTRICITY_ASSET"
    WASTE_ROUTE = "WASTE_ROUTE"
    WASTE_FACILITY = "WASTE_FACILITY"
    DRAINAGE = "DRAINAGE"


class PlaceCategory(StrEnum):
    """Public places near which incidents and works matter (from OpenStreetMap)."""

    SCHOOL = "SCHOOL"
    COLLEGE = "COLLEGE"
    HOSPITAL = "HOSPITAL"
    PARK = "PARK"
    HOTEL = "HOTEL"
    PUBLIC_FACILITY = "PUBLIC_FACILITY"


class DataReliability(StrEnum):
    """How far the source of an asset record can be trusted. UNKNOWN until assessed."""

    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    UNKNOWN = "UNKNOWN"


class AssetVerificationStatus(StrEnum):
    """Whether an asset record has been confirmed on site. Never VERIFIED by default."""

    UNVERIFIED = "UNVERIFIED"
    VERIFIED = "VERIFIED"
    DISPUTED = "DISPUTED"
    OUTDATED = "OUTDATED"


class IncidentStatus(StrEnum):
    REPORTED = "REPORTED"
    UNDER_REVIEW = "UNDER_REVIEW"
    VERIFIED = "VERIFIED"
    ANALYZING = "ANALYZING"
    PLAN_PENDING = "PLAN_PENDING"
    APPROVED = "APPROVED"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED = "RESOLVED"
    REJECTED = "REJECTED"
    CLOSED = "CLOSED"


class Severity(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class Priority(StrEnum):
    """Operational urgency set by coordinators; separate from an incident's severity."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    URGENT = "URGENT"


class IncidentSituation(StrEnum):
    """The reporter's view of how the incident is developing (mobile app incident form)."""

    ESCALATING = "ESCALATING"
    ONGOING = "ONGOING"
    CONTAINED = "CONTAINED"
    RESOLVED = "RESOLVED"


class PlannedWorkStatus(StrEnum):
    PENDING = "PENDING"
    UNDER_REVIEW = "UNDER_REVIEW"
    MODIFICATION_REQUESTED = "MODIFICATION_REQUESTED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class CoordinationRequirement(StrEnum):
    """What planned work needs from other departments (mobile app planned-work form)."""

    ROAD_CLOSURE = "ROAD_CLOSURE"
    TRAFFIC_DIVERSION = "TRAFFIC_DIVERSION"
    POWER_SHUTDOWN = "POWER_SHUTDOWN"
    WATER_INTERRUPTION = "WATER_INTERRUPTION"
    WASTE_COLLECTION_CHANGE = "WASTE_COLLECTION_CHANGE"
    HEAVY_MACHINERY = "HEAVY_MACHINERY"


class VerificationReferenceType(StrEnum):
    INCIDENT = "INCIDENT"
    PLANNED_WORK = "PLANNED_WORK"
    INFRASTRUCTURE_ASSET = "INFRASTRUCTURE_ASSET"
    TASK = "TASK"


class VerificationStatus(StrEnum):
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"
    NEEDS_MORE_INFORMATION = "NEEDS_MORE_INFORMATION"


class ActionPlanStatus(StrEnum):
    """A generated plan starts PENDING_APPROVAL; only a human approval moves it on."""

    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    MODIFICATION_REQUESTED = "MODIFICATION_REQUESTED"
    UNDER_EXECUTION = "UNDER_EXECUTION"
    COMPLETED = "COMPLETED"
    SUPERSEDED = "SUPERSEDED"
    CANCELLED = "CANCELLED"


class ApprovalDecision(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    MODIFICATION_REQUESTED = "MODIFICATION_REQUESTED"


class TaskStatus(StrEnum):
    ASSIGNED = "ASSIGNED"
    ACCEPTED = "ACCEPTED"
    IN_PROGRESS = "IN_PROGRESS"
    BLOCKED = "BLOCKED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class TaskUpdateType(StrEnum):
    """Entries a field worker posts against a task (mobile app task update form)."""

    PROGRESS = "PROGRESS"
    OBSTACLE = "OBSTACLE"
    ASSISTANCE_REQUEST = "ASSISTANCE_REQUEST"
    STATUS_CHANGE = "STATUS_CHANGE"
    NOTE = "NOTE"


class EntityType(StrEnum):
    """Entity names used by the audit log and notification links."""

    DEPARTMENT = "DEPARTMENT"
    ROLE = "ROLE"
    USER = "USER"
    INFRASTRUCTURE_ASSET = "INFRASTRUCTURE_ASSET"
    INCIDENT = "INCIDENT"
    PLANNED_WORK = "PLANNED_WORK"
    VERIFICATION = "VERIFICATION"
    ACTION_PLAN = "ACTION_PLAN"
    APPROVAL = "APPROVAL"
    TASK = "TASK"
    TASK_PROGRESS_UPDATE = "TASK_PROGRESS_UPDATE"
    EVIDENCE = "EVIDENCE"
    NOTIFICATION = "NOTIFICATION"


class NotificationType(StrEnum):
    TASK_ASSIGNED = "TASK_ASSIGNED"
    TASK_UPDATED = "TASK_UPDATED"
    PLAN_APPROVED = "PLAN_APPROVED"
    PLAN_REJECTED = "PLAN_REJECTED"
    INSTRUCTIONS_MODIFIED = "INSTRUCTIONS_MODIFIED"
    REPORT_REJECTED = "REPORT_REJECTED"
    VERIFICATION_REQUEST = "VERIFICATION_REQUEST"
    SCHEDULE_CHANGED = "SCHEDULE_CHANGED"
    REPLANNING_ALERT = "REPLANNING_ALERT"
    GENERAL = "GENERAL"
