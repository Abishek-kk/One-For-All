"""SQLAlchemy models. Every model module is imported here so Alembic autogenerate sees it."""

from app.db.base import Base
from app.models.action_plan import ActionPlan, ActionPlanVersion, Approval
from app.models.agent_decision import AgentDecision
from app.models.asset import InfrastructureAsset
from app.models.audit import AuditLog
from app.models.department import Department
from app.models.escalation import EscalationEvent, PriorityChange, PriorityOverride
from app.models.evidence import Evidence
from app.models.impact_coordination import ImpactCoordination, ImpactFinding
from app.models.incident import Incident
from app.models.incident_analysis import IncidentAnalysis
from app.models.notification import Notification
from app.models.place import Place
from app.models.planned_work import PlannedWork
from app.models.prioritisation import IncidentPriority, PriorityRun
from app.models.task import Task, TaskProgressUpdate
from app.models.user import Role, User
from app.models.verification import Verification
from app.models.work_conflict import PlannedWorkConflict, WorkConflictEvent

__all__ = [
    "ActionPlan",
    "ActionPlanVersion",
    "AgentDecision",
    "Approval",
    "AuditLog",
    "Base",
    "Department",
    "EscalationEvent",
    "Evidence",
    "ImpactCoordination",
    "ImpactFinding",
    "Incident",
    "IncidentAnalysis",
    "IncidentPriority",
    "InfrastructureAsset",
    "Notification",
    "Place",
    "PlannedWork",
    "PlannedWorkConflict",
    "PriorityChange",
    "PriorityOverride",
    "PriorityRun",
    "Role",
    "Task",
    "TaskProgressUpdate",
    "User",
    "Verification",
    "WorkConflictEvent",
]
