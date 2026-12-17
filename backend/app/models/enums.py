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


class ReliabilityStatus(StrEnum):
    """How far a record in the shared urban state can be relied on (computed, not stored).
    A category with stated reasons, not a score."""

    # Backed by a recorded verification (who/when).
    VERIFIED = "VERIFIED"
    # Real record without verification (field reports, public map data, submissions).
    UNVERIFIED = "UNVERIFIED"
    # Synthetic sample data: never real infrastructure.
    SIMULATED = "SIMULATED"
    # Not updated or re-verified for longer than the record type allows.
    OUTDATED = "OUTDATED"
    # Source, timestamp or location missing.
    UNKNOWN = "UNKNOWN"


class RelationshipType(StrEnum):
    """Edges of the infrastructure dependency graph and potential-impact links."""

    # Within a search radius. Nearby only: says nothing about a physical connection.
    SPATIAL_PROXIMITY = "SPATIAL_PROXIMITY"
    # The asset intersects the affected area drawn on an incident.
    WITHIN_AFFECTED_AREA = "WITHIN_AFFECTED_AREA"
    # Declared in the dependency configuration (dependent -> supplier).
    DEPENDS_ON = "DEPENDS_ON"
    # Impact only: the asset depends on an asset near the incident.
    DEPENDS_ON_NEARBY_ASSET = "DEPENDS_ON_NEARBY_ASSET"
    # Impact only: an important public place near the incident.
    NEAR_IMPORTANT_PLACE = "NEAR_IMPORTANT_PLACE"


class RelationshipBasis(StrEnum):
    """What a relationship rests on."""

    SPATIAL = "SPATIAL"  # Measured by PostGIS; proximity, not dependency.
    CONFIRMED = "CONFIRMED"  # Declared with an evidence reference, between real assets.
    ASSUMED = "ASSUMED"  # Declared without evidence.
    SIMULATED = "SIMULATED"  # Involves simulated data.


class IncidentCategory(StrEnum):
    """Incident intelligence taxonomy (Phase 09). Each belongs to one department, see
    `app.intelligence.classification.CATEGORY_DEPARTMENT`."""

    PIPELINE_LEAKAGE = "PIPELINE_LEAKAGE"
    WATER_SUPPLY_DISRUPTION = "WATER_SUPPLY_DISRUPTION"
    DRAINAGE_BLOCKAGE = "DRAINAGE_BLOCKAGE"
    WATER_QUALITY_ISSUE = "WATER_QUALITY_ISSUE"
    ROAD_DAMAGE = "ROAD_DAMAGE"
    ROAD_EXCAVATION = "ROAD_EXCAVATION"
    TRAFFIC_DISRUPTION = "TRAFFIC_DISRUPTION"
    TRAFFIC_SIGNAL_FAULT = "TRAFFIC_SIGNAL_FAULT"
    POWER_DISRUPTION = "POWER_DISRUPTION"
    ELECTRICAL_INFRASTRUCTURE_DAMAGE = "ELECTRICAL_INFRASTRUCTURE_DAMAGE"
    ELECTRICAL_MAINTENANCE = "ELECTRICAL_MAINTENANCE"
    STREETLIGHT_FAULT = "STREETLIGHT_FAULT"
    WASTE_OVERFLOW = "WASTE_OVERFLOW"
    COLLECTION_DISRUPTION = "COLLECTION_DISRUPTION"
    WASTE_FACILITY_ISSUE = "WASTE_FACILITY_ISSUE"


class AnalysisStatus(StrEnum):
    """Outcome of one incident analysis run."""

    # Deterministic analysis and a validated Gemini interpretation.
    COMPLETED = "COMPLETED"
    # Deterministic analysis only: Gemini not configured, unavailable or invalid.
    COMPLETED_WITHOUT_AI = "COMPLETED_WITHOUT_AI"


class AnalysisReviewStatus(StrEnum):
    """An administrator's review of an analysis's classification."""

    PENDING_REVIEW = "PENDING_REVIEW"
    ACCEPTED = "ACCEPTED"
    CORRECTED = "CORRECTED"
    REJECTED = "REJECTED"


class DecisionType(StrEnum):
    """What the central decision agent (UrbanATCDecisionAgent) was asked to decide on."""

    # Coordinated response recommendation for a reported incident.
    INCIDENT_RESPONSE = "INCIDENT_RESPONSE"
    # Coordination check of planned work before it is approved (never an approval).
    PLANNED_WORK_PREFLIGHT = "PLANNED_WORK_PREFLIGHT"


class ImpactStatus(StrEnum):
    """How well a (cascading) impact is supported. Never a statement that it happened,
    except CONFIRMED."""

    # Supported by verified evidence: a verified incident whose drawn area covers the asset.
    CONFIRMED = "CONFIRMED"
    # Supported by real data (measured proximity, confirmed dependency, reported condition).
    POTENTIAL = "POTENTIAL"
    # Rests on unverified, assumed, outdated or simulated information.
    UNVERIFIED = "UNVERIFIED"
    # Cannot be assessed with the information available.
    UNKNOWN = "UNKNOWN"


class ConfidenceLevel(StrEnum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class RiskLevel(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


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


class IncidentLifecycle(StrEnum):
    """Groups of incident statuses, for filtering lists (not stored).

    PENDING     REPORTED, UNDER_REVIEW: waiting for review
    ACTIVE      VERIFIED, ANALYZING, PLAN_PENDING, APPROVED, IN_PROGRESS: being handled
    UNRESOLVED  PENDING and ACTIVE together
    CLOSED      RESOLVED, REJECTED, CLOSED
    ALL         every status
    """

    PENDING = "PENDING"
    ACTIVE = "ACTIVE"
    UNRESOLVED = "UNRESOLVED"
    CLOSED = "CLOSED"
    ALL = "ALL"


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


class PriorityLevel(StrEnum):
    """Advisory priority of an open incident relative to the others, from the central agent's
    prioritisation (app.intelligence.priority_rules). Separate from `Priority`, which
    coordinators set on the incident and which prioritisation never changes."""

    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class EscalationLevel(StrEnum):
    """Why an incident needs immediate administrator attention (app.intelligence.
    escalation_rules). EMERGENCY: a risk to human safety. URGENT: a critical incident."""

    EMERGENCY = "EMERGENCY"
    URGENT = "URGENT"


class EscalationStatus(StrEnum):
    """OPEN until an administrator acknowledges it; SUPERSEDED by a newer, more serious
    escalation of the same incident."""

    OPEN = "OPEN"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    SUPERSEDED = "SUPERSEDED"


class EscalationTrigger(StrEnum):
    """What checked the escalation rules."""

    PRIORITISATION = "PRIORITISATION"
    ANALYSIS = "ANALYSIS"
    SUBMISSION = "SUBMISSION"


class PriorityChangeType(StrEnum):
    """COMPUTED: a prioritisation gave the incident a new level. OVERRIDE_SET / OVERRIDE_CLEARED:
    an administrator overrode the level, or removed the override."""

    COMPUTED = "COMPUTED"
    OVERRIDE_SET = "OVERRIDE_SET"
    OVERRIDE_CLEARED = "OVERRIDE_CLEARED"


class ImpactFindingClass(StrEnum):
    """What a cross-department impact finding rests on (app.intelligence.cross_department).
    Only VERIFIED_DEPENDENCY says two assets are connected."""

    # A declared dependency with an evidence reference, between real (not simulated) assets.
    VERIFIED_DEPENDENCY = "VERIFIED_DEPENDENCY"
    # Measured by PostGIS: near the incident or inside its drawn area. Not a connection.
    SPATIAL_PROXIMITY = "SPATIAL_PROXIMITY"
    # A consequence for a department that the evidence makes possible; never a fact.
    POSSIBLE_IMPACT = "POSSIBLE_IMPACT"
    # Something that could not be determined, or data that is missing or not accessible.
    UNKNOWN = "UNKNOWN"


class ImpactUnknownReason(StrEnum):
    """Why an UNKNOWN impact finding could not be determined."""

    NO_LOCATION = "NO_LOCATION"
    CONDITION_NOT_REPORTED = "CONDITION_NOT_REPORTED"
    DEPENDENCY_NOT_VERIFIED = "DEPENDENCY_NOT_VERIFIED"
    SIMULATED_DEPENDENCY = "SIMULATED_DEPENDENCY"
    NO_DEPENDENCY_DATA = "NO_DEPENDENCY_DATA"
    RELATIONSHIP_NOT_VISIBLE = "RELATIONSHIP_NOT_VISIBLE"
    NO_MAPPED_DATA = "NO_MAPPED_DATA"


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


class ConflictCertainty(StrEnum):
    """How firmly a planned-work conflict is established (app.intelligence.conflict_rules)."""

    # The recorded schedules overlap AND a location, road or infrastructure ground rests on
    # recorded data: drawn work zones, asset codes named by both works, or a CONFIRMED
    # dependency between real assets. Never on geographical proximity alone.
    CONFIRMED = "CONFIRMED"
    # Possible, not established: approximate locations, proximity, an unknown end date,
    # an unverified or simulated dependency, or declared requirements only.
    POTENTIAL = "POTENTIAL"


class ConflictType(StrEnum):
    """One ground of a planned-work conflict. A conflict needs a time ground (overlap or a
    rework sequence) and at least one location, road, service or infrastructure ground."""

    SCHEDULE_OVERLAP = "SCHEDULE_OVERLAP"
    SCHEDULE_SEQUENCE = "SCHEDULE_SEQUENCE"
    LOCATION_OVERLAP = "LOCATION_OVERLAP"
    SAME_ROAD = "SAME_ROAD"
    SERVICE_AREA = "SERVICE_AREA"
    SHARED_INFRASTRUCTURE = "SHARED_INFRASTRUCTURE"
    DEPENDENT_INFRASTRUCTURE = "DEPENDENT_INFRASTRUCTURE"


class ConflictStatus(StrEnum):
    """OPEN when detected; administrators acknowledge, resolve or dismiss it. CLEARED when a
    later detection no longer finds it (a work closed or was changed)."""

    OPEN = "OPEN"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    RESOLVED = "RESOLVED"
    DISMISSED = "DISMISSED"
    CLEARED = "CLEARED"


class ConflictResolution(StrEnum):
    """How the departments settled a conflict. Recorded only: no planned work is changed."""

    RESCHEDULED = "RESCHEDULED"
    COMBINED = "COMBINED"
    COORDINATED = "COORDINATED"
    ACCEPTED = "ACCEPTED"


class ConflictEventType(StrEnum):
    DETECTED = "DETECTED"
    UPDATED = "UPDATED"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    RESOLVED = "RESOLVED"
    DISMISSED = "DISMISSED"
    REOPENED = "REOPENED"
    CLEARED = "CLEARED"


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


class PlanChangeType(StrEnum):
    """Why an action plan gained a version (action_plan_versions)."""

    # First version, generated by the central agent.
    GENERATED = "GENERATED"
    # Generated again by the central agent while still awaiting approval.
    REGENERATED = "REGENERATED"
    # Changed by an administrator during review.
    MODIFIED = "MODIFIED"
    # Revised by adaptive replanning after conditions changed.
    REVISED = "REVISED"


class PlanPrioritySource(StrEnum):
    """Where an action plan's recommended priority comes from."""

    # An administrator's active priority override.
    OVERRIDE = "OVERRIDE"
    # The incident's entry in the newest multi-incident prioritisation run.
    PRIORITISATION = "PRIORITISATION"
    # No prioritisation available: mapped from the agent decision's risk level.
    DECISION_RISK = "DECISION_RISK"


class ScheduleTiming(StrEnum):
    """When a plan action is proposed to happen. Targets, never confirmed crew bookings."""

    IMMEDIATE = "IMMEDIATE"
    WITHIN_RESPONSE_TARGET = "WITHIN_RESPONSE_TARGET"
    BEFORE_WORK_START = "BEFORE_WORK_START"
    DURING_WORK_WINDOW = "DURING_WORK_WINDOW"
    TO_BE_SCHEDULED = "TO_BE_SCHEDULED"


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
    EMERGENCY_ESCALATION = "EMERGENCY_ESCALATION"
    PLAN_APPROVAL_REQUIRED = "PLAN_APPROVAL_REQUIRED"
