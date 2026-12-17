"""Coordinated action plans: generation through the central agent, listing, reading, history.

    generate   incident or planned work -> central agent decision (new run, or a stored one)
               + the incident's current priority (override > prioritisation > risk level)
               -> plan_rules.build_plan (ordered, scheduled, validated) -> stored as a new plan
               or a new version of the plan still awaiting approval -> PENDING approval row,
               audit entry, notifications to the administrators concerned.

Generating never approves anything and never changes the incident or the planned work. A plan
that is already APPROVED or UNDER_EXECUTION is never regenerated: changes to it go through
adaptive replanning and a new approval.

Visibility. Central administrators see every plan. A department administrator sees the plans
their department takes part in (participating_departments, which always includes the subject's
department): a plan is the coordination document departments act on together. Field workers
see no plans; they receive the approved actions as tasks.
"""

import dataclasses
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import ColumnElement, false, func, select, true
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, UnprocessableError
from app.core.logging import get_logger
from app.core.security import (
    AccessScope,
    AuthenticatedUser,
    Permission,
    ensure_permissions,
    ensure_record_access,
)
from app.gis.dependencies import Dependency
from app.intelligence import escalation, plan_rules
from app.intelligence import service as intelligence_service
from app.intelligence.plan_rules import PlanInvalidError, PriorityInput, SubjectInput
from app.models import (
    ActionPlan,
    ActionPlanVersion,
    AgentDecision,
    Approval,
    AuditLog,
    Department,
    Notification,
)
from app.models.enums import (
    ActionPlanStatus,
    ApprovalDecision,
    DepartmentCode,
    EntityType,
    EscalationStatus,
    NotificationType,
    PlanChangeType,
    PlanPrioritySource,
    PriorityLevel,
)
from app.services import incident_service, planned_work_service, urban_state

if TYPE_CHECKING:
    from app.intelligence.decision_agent import UrbanATCDecisionAgent

logger = get_logger(__name__)

GENERATED = "ACTION_PLAN_GENERATED"
REGENERATED = "ACTION_PLAN_REGENERATED"
AWAITING_APPROVAL = frozenset(
    {ActionPlanStatus.PENDING_APPROVAL, ActionPlanStatus.MODIFICATION_REQUESTED}
)
APPROVED_ACTIVE = frozenset({ActionPlanStatus.APPROVED, ActionPlanStatus.UNDER_EXECUTION})


@dataclass(frozen=True)
class Subject:
    incident_id: uuid.UUID | None
    planned_work_id: uuid.UUID | None
    department_id: uuid.UUID
    facts: SubjectInput


@dataclass(frozen=True)
class PlanFilters:
    statuses: tuple[ActionPlanStatus, ...] = ()
    department: DepartmentCode | None = None
    incident_id: uuid.UUID | None = None
    planned_work_id: uuid.UUID | None = None
    priority_level: PriorityLevel | None = None


# ----------------------------------------------------------------------------- subject


def load_subject(
    session: Session,
    user: AuthenticatedUser,
    *,
    incident_id: uuid.UUID | None,
    planned_work_id: uuid.UUID | None,
) -> Subject:
    """The incident or planned work, checked for the caller's review access and still open."""
    if incident_id is not None:
        incident = incident_service.get_visible(session, user, incident_id)
        ensure_record_access(
            user, Permission.SUBMISSION_REVIEW, department_id=incident.department_id
        )
        if incident.status in urban_state.CLOSED_INCIDENT:
            raise ConflictError(
                f"Incident {incident.incident_number} is {incident.status}; plans are only "
                "generated for open incidents.",
                code="subject_closed",
            )
        return Subject(
            incident_id=incident.id,
            planned_work_id=None,
            department_id=incident.department_id,
            facts=SubjectInput(
                type="INCIDENT",
                id=incident.id,
                reference=incident.incident_number,
                title=incident.title,
                department=str(incident.department.code),
            ),
        )
    assert planned_work_id is not None  # noqa: S101 (schema guarantees one subject)
    work = planned_work_service.get_visible(session, user, planned_work_id)
    ensure_record_access(user, Permission.SUBMISSION_REVIEW, department_id=work.department_id)
    if work.status in urban_state.CLOSED_WORK:
        raise ConflictError(
            f"Planned work {work.work_number} is {work.status}; plans are only generated for "
            "open planned work.",
            code="subject_closed",
        )
    return Subject(
        incident_id=None,
        planned_work_id=work.id,
        department_id=work.department_id,
        facts=SubjectInput(
            type="PLANNED_WORK",
            id=work.id,
            reference=work.work_number,
            title=work.title,
            department=str(work.department.code),
            planned_start=work.planned_start,
            planned_end=work.planned_end,
        ),
    )


# ---------------------------------------------------------------------------- priority


def current_priority(
    session: Session,
    user: AuthenticatedUser,
    subject: Subject,
    decision: dict[str, Any],
) -> PriorityInput:
    """An administrator's active override first, then the incident's entry in the newest
    prioritisation within the caller's visibility, else the decision's risk level (labelled).
    Planned work is never ranked against incidents: its priority is the decision's risk."""
    fallback = plan_rules.priority_from_decision(decision)
    if subject.incident_id is None:
        return fallback
    incident_id = subject.incident_id
    override = escalation.active_overrides(session, [incident_id]).get(incident_id)
    entry = escalation.latest_entry(session, intelligence_service.visibility_of(user), incident_id)
    latest = escalation.latest_escalations(session, [incident_id]).get(incident_id)
    escalated = (
        str(latest.level)
        if latest is not None and latest.status is not EscalationStatus.SUPERSEDED
        else None
    )
    ranked: dict[str, Any] = {}
    reasons: list[str] = []
    if entry is not None:
        result = entry.result
        reasons = [result["ranking_reason"], *result.get("reasoning", [])[:4]]
        ranked = {
            "rank": entry.rank,
            "score": entry.score,
            "run_id": entry.run_id,
        }
    if override is not None:
        return PriorityInput(
            level=PriorityLevel(override.priority_level),
            source=PlanPrioritySource.OVERRIDE,
            reasons=reasons,
            override_reason=override.reason,
            escalation_level=escalated,
            **ranked,
        )
    if entry is not None:
        return PriorityInput(
            level=PriorityLevel(entry.effective_level),
            source=PlanPrioritySource.PRIORITISATION,
            reasons=reasons,
            escalation_level=escalated,
            **ranked,
        )
    return dataclasses.replace(fallback, escalation_level=escalated)


# ---------------------------------------------------------------------------- generate


def _decision(
    session: Session,
    user: AuthenticatedUser,
    agent: "UrbanATCDecisionAgent",
    subject: Subject,
    decision_id: uuid.UUID | None,
    dependencies: Sequence[Dependency],
) -> AgentDecision:
    from app.intelligence import decision_agent  # the agent module imports this service

    if decision_id is not None:
        row = decision_agent.get_decision(session, user, decision_id)
        if (row.incident_id, row.planned_work_id) != (
            subject.incident_id,
            subject.planned_work_id,
        ):
            raise UnprocessableError(
                "That decision is about a different incident or planned work.",
                code="decision_subject_mismatch",
            )
        return row
    if subject.incident_id is not None:
        return agent.decide_incident(session, user, subject.incident_id, dependencies=dependencies)
    assert subject.planned_work_id is not None  # noqa: S101
    return agent.analyze_planned_work(
        session, user, subject.planned_work_id, dependencies=dependencies
    )


def _existing_plans(session: Session, subject: Subject) -> list[ActionPlan]:
    column = (
        ActionPlan.incident_id == subject.incident_id
        if subject.incident_id is not None
        else ActionPlan.planned_work_id == subject.planned_work_id
    )
    return list(
        session.scalars(
            select(ActionPlan).where(column).order_by(ActionPlan.generated_at).with_for_update()
        ).all()
    )


def generate(
    session: Session,
    user: AuthenticatedUser,
    agent: "UrbanATCDecisionAgent",
    *,
    incident_id: uuid.UUID | None = None,
    planned_work_id: uuid.UUID | None = None,
    decision_id: uuid.UUID | None = None,
    dependencies: Sequence[Dependency],
    now: datetime | None = None,
) -> ActionPlan:
    ensure_permissions(user, Permission.ACTION_PLAN_REVIEW)
    subject = load_subject(session, user, incident_id=incident_id, planned_work_id=planned_work_id)
    # Refuse before running the agent: an approved plan is changed only by replanning.
    for plan in _existing_plans(session, subject):
        if plan.status in APPROVED_ACTIVE:
            raise ConflictError(
                f"{subject.facts.reference} already has approved plan {plan.plan_number} "
                f"({plan.status}). Changes to an approved plan go through adaptive replanning "
                "and a new approval.",
                code="plan_already_approved",
            )
    decision_row = _decision(session, user, agent, subject, decision_id, dependencies)
    decision = decision_row.decision_result
    now = now or datetime.now(UTC)
    priority = current_priority(session, user, subject, decision)
    try:
        content = plan_rules.build_plan(decision, subject.facts, priority, now=now)
    except PlanInvalidError as exc:
        # Generated content comes from validated rules: this is a defect, not user input.
        logger.error("Generated action plan failed validation", extra={"errors": exc.errors})
        raise UnprocessableError(
            "The generated plan did not pass validation: " + "; ".join(exc.errors),
            code="plan_invalid",
        ) from None

    # Locked again after the agent's own commit.
    existing = _existing_plans(session, subject)
    if any(plan.status in APPROVED_ACTIVE for plan in existing):
        raise ConflictError("A plan was approved meanwhile.", code="plan_already_approved")
    plan = next((p for p in reversed(existing) if p.status in AWAITING_APPROVAL), None)
    old: dict[str, Any] | None = None
    if plan is None:
        plan = ActionPlan(
            incident_id=subject.incident_id,
            planned_work_id=subject.planned_work_id,
            title=content["title"],
            description=content["incident_summary"],
            status=ActionPlanStatus.PENDING_APPROVAL,
            version=1,
            created_by=user.user_id,
        )
        session.add(plan)
        change = PlanChangeType.GENERATED
    else:
        old = {"version": plan.version, "status": str(plan.status)}
        plan.version += 1
        change = PlanChangeType.REGENERATED
    plan.title = content["title"]
    plan.description = content["incident_summary"]
    plan.status = ActionPlanStatus.PENDING_APPROVAL
    plan.plan_content = content
    plan.priority_level = PriorityLevel(content["recommended_priority"]["level"])
    plan.participating_departments = [d["department"] for d in content["participating_departments"]]
    plan.source_decision_id = decision_row.id
    plan.visibility = intelligence_service.visibility_of(user)
    session.flush()

    session.add(
        ActionPlanVersion(
            action_plan_id=plan.id,
            version=plan.version,
            change_type=change,
            content=content,
            source_decision_id=decision_row.id,
            created_by=user.user_id,
        )
    )
    pending = session.scalar(
        select(func.count())
        .select_from(Approval)
        .where(Approval.action_plan_id == plan.id, Approval.decision == ApprovalDecision.PENDING)
    )
    if not pending:
        session.add(Approval(action_plan_id=plan.id))
    session.add(
        AuditLog(
            actor_id=user.user_id,
            action=GENERATED if change is PlanChangeType.GENERATED else REGENERATED,
            entity_type=EntityType.ACTION_PLAN,
            entity_id=plan.id,
            old_values=old,
            new_values={
                "version": plan.version,
                "status": str(plan.status),
                "decision_id": str(decision_row.id),
                "priority_level": str(plan.priority_level),
                "priority_source": str(content["recommended_priority"]["source"]),
                "emergency": content["recommended_priority"]["emergency"],
                "actions": len(content["actions"]),
                "departments": plan.participating_departments,
                "warnings": len(content["validation"]["warnings"]),
                "approved": False,
            },
            description=f"Central agent plan for {subject.facts.reference}",
        )
    )
    _notify_reviewers(session, user, plan, content)
    session.commit()
    session.refresh(plan)
    return plan


def _notify_reviewers(
    session: Session, user: AuthenticatedUser, plan: ActionPlan, content: dict[str, Any]
) -> None:
    """Central administrators and the administrators of every participating department."""
    department_ids = session.scalars(
        select(Department.id).where(Department.code.in_(plan.participating_departments))
    ).all()
    recipients: set[uuid.UUID] = set()
    for department_id in department_ids:
        recipients.update(escalation.recipients(session, department_id))
    recipients.discard(user.user_id)
    priority = content["recommended_priority"]
    prefix = "EMERGENCY plan" if priority["emergency"] else "Plan"
    title = f"{prefix} awaiting approval: {plan.plan_number} ({priority['level']})"
    message = (
        f"The central agent recommends a coordinated plan for {content['subject']['reference']} "
        f"{content['subject']['title']}: {len(content['actions'])} action(s) for "
        f"{', '.join(plan.participating_departments)}. It needs an administrator's decision; "
        "nothing has been executed."
    )
    for recipient in sorted(recipients):
        session.add(
            Notification(
                recipient_id=recipient,
                title=title[:200],
                message=message,
                notification_type=NotificationType.PLAN_APPROVAL_REQUIRED,
                related_entity_type=EntityType.ACTION_PLAN,
                related_entity_id=plan.id,
            )
        )


# ------------------------------------------------------------------------------- read


def scope_clause(user: AuthenticatedUser) -> ColumnElement[bool]:
    """Plans the user may see. Fails closed."""
    if not user.is_active:
        return false()
    if user.scope is AccessScope.CITY:
        return true()
    if user.scope is AccessScope.DEPARTMENT and user.department_code is not None:
        return ActionPlan.participating_departments.contains([str(user.department_code)])
    return false()


def can_see(user: AuthenticatedUser, plan: ActionPlan) -> bool:
    if not user.is_active:
        return False
    if user.scope is AccessScope.CITY:
        return True
    return (
        user.scope is AccessScope.DEPARTMENT
        and user.department_code is not None
        and str(user.department_code) in plan.participating_departments
    )


def get(session: Session, user: AuthenticatedUser, plan_id: uuid.UUID) -> ActionPlan:
    ensure_permissions(user, Permission.ACTION_PLAN_REVIEW)
    plan = session.get(ActionPlan, plan_id)
    if plan is None or not can_see(user, plan):
        # Out of scope looks the same as missing: plan IDs are not revealed.
        raise NotFoundError("Action plan not found.")
    return plan


def listing(
    session: Session,
    user: AuthenticatedUser,
    filters: PlanFilters,
    *,
    limit: int,
    offset: int,
) -> tuple[list[ActionPlan], int]:
    ensure_permissions(user, Permission.ACTION_PLAN_REVIEW)
    clauses: list[ColumnElement[bool]] = [scope_clause(user)]
    if filters.statuses:
        clauses.append(ActionPlan.status.in_(filters.statuses))
    if filters.department is not None:
        clauses.append(ActionPlan.participating_departments.contains([str(filters.department)]))
    if filters.incident_id is not None:
        clauses.append(ActionPlan.incident_id == filters.incident_id)
    if filters.planned_work_id is not None:
        clauses.append(ActionPlan.planned_work_id == filters.planned_work_id)
    if filters.priority_level is not None:
        clauses.append(ActionPlan.priority_level == filters.priority_level)
    total = session.scalar(select(func.count()).select_from(ActionPlan).where(*clauses)) or 0
    rows = session.scalars(
        select(ActionPlan)
        .where(*clauses)
        .order_by(ActionPlan.updated_at.desc(), ActionPlan.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return list(rows), total


def versions(session: Session, plan: ActionPlan) -> list[ActionPlanVersion]:
    return list(
        session.scalars(
            select(ActionPlanVersion)
            .where(ActionPlanVersion.action_plan_id == plan.id)
            .order_by(ActionPlanVersion.version)
        ).all()
    )


def approvals(session: Session, plan: ActionPlan) -> list[Approval]:
    return list(
        session.scalars(
            select(Approval)
            .where(Approval.action_plan_id == plan.id)
            .order_by(Approval.created_at, Approval.id)
        ).all()
    )


# --------------------------------------------------------------------------- responses


def plan_response(plan: ActionPlan) -> dict[str, Any]:
    return {
        "plan_id": plan.id,
        "plan_number": plan.plan_number,
        "status": plan.status,
        "version": plan.version,
        "incident_id": plan.incident_id,
        "planned_work_id": plan.planned_work_id,
        "priority_level": plan.priority_level,
        "participating_departments": plan.participating_departments,
        "source_decision_id": plan.source_decision_id,
        "created_by": plan.created_by,
        "approved_by": plan.approved_by,
        "approved_at": plan.approved_at,
        "generated_at": plan.generated_at,
        "updated_at": plan.updated_at,
        "plan": plan.plan_content,
    }


def summary_response(plan: ActionPlan) -> dict[str, Any]:
    content = plan.plan_content
    return {
        "plan_id": plan.id,
        "plan_number": plan.plan_number,
        "status": plan.status,
        "version": plan.version,
        "title": plan.title,
        "subject": content["subject"],
        "priority_level": plan.priority_level,
        "emergency": content["recommended_priority"]["emergency"],
        "participating_departments": plan.participating_departments,
        "actions": len(content["actions"]),
        "valid": content["validation"]["valid"],
        "warnings": len(content["validation"]["warnings"]),
        "generated_at": plan.generated_at,
        "updated_at": plan.updated_at,
    }


def history_response(
    plan: ActionPlan, version_rows: list[ActionPlanVersion], approval_rows: list[Approval]
) -> dict[str, Any]:
    return {
        "plan_id": plan.id,
        "plan_number": plan.plan_number,
        "current_version": plan.version,
        "status": plan.status,
        "versions": [
            {
                "version": v.version,
                "change_type": v.change_type,
                "created_by": v.created_by,
                "reason": v.reason,
                "source_decision_id": v.source_decision_id,
                "created_at": v.created_at,
                "content": v.content,
            }
            for v in version_rows
        ],
        "approvals": [
            {
                "approval_id": a.id,
                "decision": a.decision,
                "reviewed_by": a.reviewed_by,
                "comments": a.comments,
                "created_at": a.created_at,
                "reviewed_at": a.reviewed_at,
            }
            for a in approval_rows
        ],
    }
