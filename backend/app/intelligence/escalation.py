"""Emergency escalations, priority overrides and the priority change history: storage and
reading.

The rules deciding an escalation are in `escalation_rules` (pure, deterministic). This module:

* records escalations: at most one OPEN per incident; a new one only for a higher level or a
  rule not escalated before; each is audited and notified to the active central administrators
  and the incident department's administrators (EMERGENCY_ESCALATION notifications);
* lets an administrator acknowledge an escalation (the record that a person looked at it);
* records administrators' priority overrides, each with a mandatory reason, and their removal;
* records every computed priority change per visibility, with the factor and rule changes;
* reads all of it back within the caller's scope.

Nothing here executes an operational action or changes the incident itself.
"""

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session, contains_eager, joinedload

from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError
from app.core.security import (
    AccessScope,
    AuthenticatedUser,
    Permission,
    ensure_permissions,
    ensure_record_access,
    scope_filter,
)
from app.intelligence import escalation_rules, priority_rules
from app.intelligence import service as intelligence
from app.intelligence.priority_rules import PriorityEvidence
from app.models import (
    AuditLog,
    EscalationEvent,
    Incident,
    IncidentPriority,
    Notification,
    PriorityChange,
    PriorityOverride,
    PriorityRun,
    Role,
    User,
)
from app.models.enums import (
    EntityType,
    EscalationLevel,
    EscalationStatus,
    EscalationTrigger,
    IncidentLifecycle,
    NotificationType,
    PriorityChangeType,
    PriorityLevel,
    RoleCode,
)
from app.services import incident_service

ESCALATED = "INCIDENT_ESCALATED"
ACKNOWLEDGED = "ESCALATION_ACKNOWLEDGED"
OVERRIDDEN = "PRIORITY_OVERRIDDEN"
OVERRIDE_CLEARED = "PRIORITY_OVERRIDE_CLEARED"
REPLACED = "Replaced by a new override."
HIDDEN = (
    "Built from records outside your visibility: the rules met are shown, their evidence is not."
)
# Below this, an incident with an open EMERGENCY escalation cannot be overridden until an
# administrator has acknowledged the escalation.
SAFE_FLOOR = PriorityLevel.HIGH


# --------------------------------------------------------------------------- escalating


@dataclass(slots=True)
class Candidate:
    """One evaluated incident: its evidence, escalation assessment and evaluated priority."""

    evidence: PriorityEvidence
    assessment: dict[str, Any]
    item: dict[str, Any]
    incident_priority_id: uuid.UUID | None = None


def lock_incidents(session: Session, incident_ids: Iterable[uuid.UUID]) -> None:
    """Row locks, in id order (no deadlocks), so concurrent checks of the same incidents
    (a prioritisation and an automatic analysis, two administrators) run one after the other:
    the second sees what the first stored."""
    ids = sorted(set(incident_ids))
    if ids:
        session.execute(
            select(Incident.id).where(Incident.id.in_(ids)).order_by(Incident.id).with_for_update()
        )


def latest_escalations(
    session: Session, incident_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, EscalationEvent]:
    if not incident_ids:
        return {}
    rows = session.scalars(
        select(EscalationEvent)
        .where(EscalationEvent.incident_id.in_(incident_ids))
        .order_by(EscalationEvent.created_at, EscalationEvent.id)
    ).all()
    return {row.incident_id: row for row in rows}  # the last one per incident wins


def recipients(session: Session, department_id: uuid.UUID | None) -> list[uuid.UUID]:
    """Active central administrators and the department's active administrators."""
    return list(
        session.scalars(
            select(User.id)
            .join(Role, User.role_id == Role.id)
            .where(
                User.is_active.is_(True),
                or_(
                    Role.code == RoleCode.CENTRAL_ADMIN,
                    and_(
                        Role.code == RoleCode.DEPARTMENT_ADMIN,
                        User.department_id == department_id,
                    ),
                ),
            )
            .order_by(User.id)
        ).all()
    )


def _message(ev: PriorityEvidence, level: str, rules: list[dict[str, Any]]) -> tuple[str, str]:
    title = f"{level}: {ev.incident_number} {ev.title}"[:200]
    reasons = " ".join(f"{r['rule_id']}: {r['reason']}" for r in rules)
    message = (
        f"{ev.incident_number} ({ev.department}) needs immediate administrator "
        f"attention. {reasons} Review and acknowledge it; nothing has been done automatically."
    )
    return title, message


def record_escalations(
    session: Session,
    candidates: Sequence[Candidate],
    *,
    trigger: EscalationTrigger,
    visibility: str,
    now: datetime,
) -> list[EscalationEvent]:
    """Store the escalations the candidates call for, notify and audit them. The caller
    commits. Candidates whose findings were already escalated create nothing."""
    escalating = [c for c in candidates if c.assessment["escalate"]]
    if not escalating:
        return []
    lock_incidents(session, (c.evidence.incident_id for c in escalating))
    latest = latest_escalations(session, [c.evidence.incident_id for c in escalating])
    created: list[EscalationEvent] = []
    for candidate in escalating:
        ev, assessment, item = candidate.evidence, candidate.assessment, candidate.item
        previous = latest.get(ev.incident_id)
        if not escalation_rules.is_new(
            assessment,
            str(previous.level) if previous else None,
            previous.rules if previous else None,
        ):
            continue
        superseded_id = None
        if previous is not None and previous.status == EscalationStatus.OPEN:
            previous.status = EscalationStatus.SUPERSEDED
            superseded_id = previous.id
            session.flush()  # one OPEN escalation per incident (partial unique index)
        people = recipients(session, ev.department_id)
        row = EscalationEvent(
            id=uuid.uuid4(),
            incident_id=ev.incident_id,
            level=assessment["level"],
            status=EscalationStatus.OPEN,
            trigger=trigger,
            rules=assessment["rules"],
            priority_level=item["priority_level"],
            score=item["score"],
            incident_priority_id=candidate.incident_priority_id,
            visibility=visibility,
            detail={
                "human_safety_risk": assessment["human_safety_risk"],
                "caveats": assessment["caveats"],
                "data_issues": item.get("data_issues", []),
                "confidence_level": item["confidence"]["level"],
                "source_analysis_id": _str(item.get("source_analysis_id")),
                "source_decision_id": _str(item.get("source_decision_id")),
                "rules_version": assessment["version"],
                "notified": len(people),
            },
            previous_escalation_id=previous.id if previous else None,
            created_at=now,
        )
        session.add(row)
        title, message = _message(ev, str(assessment["level"]), assessment["rules"])
        for person in people:
            session.add(
                Notification(
                    recipient_id=person,
                    title=title,
                    message=message,
                    notification_type=NotificationType.EMERGENCY_ESCALATION,
                    related_entity_type=EntityType.INCIDENT,
                    related_entity_id=ev.incident_id,
                )
            )
        session.add(
            AuditLog(
                actor_id=None,  # the deterministic rules escalated it, not a person
                action=ESCALATED,
                entity_type=EntityType.INCIDENT,
                entity_id=ev.incident_id,
                new_values={
                    "escalation_id": str(row.id),
                    "level": str(assessment["level"]),
                    "rules": sorted(escalation_rules.rule_ids(assessment["rules"])),
                    "trigger": str(trigger),
                    "priority_level": str(item["priority_level"]),
                    "score": item["score"],
                    "visibility": visibility,
                    "superseded_escalation_id": _str(superseded_id),
                    "notified": len(people),
                    "executed": False,
                },
            )
        )
        created.append(row)
    return created


def _str(value: Any) -> str | None:
    return str(value) if value is not None else None


def acknowledge(
    session: Session,
    user: AuthenticatedUser,
    escalation_id: uuid.UUID,
    note: str | None,
    *,
    now: datetime | None = None,
) -> EscalationEvent:
    """An administrator confirms they have looked at the escalated incident."""
    ensure_permissions(user, Permission.SUBMISSION_REVIEW)
    now = now or datetime.now(UTC)
    row = session.get(EscalationEvent, escalation_id, with_for_update=True)
    if row is None:
        raise NotFoundError("Escalation not found.")
    incident = _incident_for_admin(session, user, row.incident_id)
    _not_own(user, incident, "acknowledge an escalation of")
    if row.status != EscalationStatus.OPEN:
        raise ConflictError(
            f"This escalation is {row.status}; only an OPEN escalation can be acknowledged.",
            code="escalation_not_open",
        )
    row.status = EscalationStatus.ACKNOWLEDGED
    row.acknowledged_by = user.user_id
    row.acknowledged_at = now
    row.acknowledgement_note = note
    session.add(
        AuditLog(
            actor_id=user.user_id,
            action=ACKNOWLEDGED,
            entity_type=EntityType.INCIDENT,
            entity_id=row.incident_id,
            old_values={"status": EscalationStatus.OPEN.value},
            new_values={
                "escalation_id": str(row.id),
                "status": EscalationStatus.ACKNOWLEDGED.value,
                "level": str(row.level),
                "note": note,
            },
        )
    )
    session.commit()
    return row


# ---------------------------------------------------------------------------- overrides


def active_overrides(
    session: Session, incident_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, PriorityOverride]:
    if not incident_ids:
        return {}
    rows = session.scalars(
        select(PriorityOverride).where(
            PriorityOverride.incident_id.in_(incident_ids), PriorityOverride.cleared_at.is_(None)
        )
    ).all()
    return {row.incident_id: row for row in rows}


def override_block(row: PriorityOverride) -> dict[str, Any]:
    """How an override appears in a prioritisation entry."""
    return {
        "override_id": row.id,
        "priority_level": row.priority_level,
        "reason": row.reason,
        "overridden_by": row.overridden_by,
        "overridden_by_role": row.overridden_by_role,
        "created_at": row.created_at,
    }


def latest_entry(
    session: Session, visibility: str, incident_id: uuid.UUID
) -> IncidentPriority | None:
    """The incident's entry in the newest run built within `visibility`."""
    return session.scalars(
        select(IncidentPriority)
        .join(PriorityRun, IncidentPriority.run_id == PriorityRun.id)
        .options(joinedload(IncidentPriority.run))
        .where(IncidentPriority.incident_id == incident_id, PriorityRun.visibility == visibility)
        .order_by(PriorityRun.created_at.desc(), PriorityRun.id)
        .limit(1)
    ).first()


def _incident_for_admin(
    session: Session, user: AuthenticatedUser, incident_id: uuid.UUID
) -> Incident:
    incident = incident_service.get_visible(session, user, incident_id)
    ensure_record_access(user, Permission.SUBMISSION_REVIEW, department_id=incident.department_id)
    return incident


def _not_own(user: AuthenticatedUser, incident: Incident, action: str) -> None:
    if incident.reported_by is not None and incident.reported_by == user.user_id:
        raise PermissionDeniedError(
            f"You cannot {action} your own submission.", code="own_submission"
        )


def _ensure_open(incident: Incident) -> None:
    if incident_service.lifecycle_of(incident.status) is IncidentLifecycle.CLOSED:
        raise ConflictError(
            f"The incident is {incident.status}; only an unresolved incident's priority can be "
            "overridden.",
            code="incident_closed",
        )


def _ensure_may_replace(user: AuthenticatedUser, active: PriorityOverride | None) -> None:
    if (
        active is not None
        and active.overridden_by_role == RoleCode.CENTRAL_ADMIN
        and user.role != RoleCode.CENTRAL_ADMIN
    ):
        raise PermissionDeniedError(
            "A central administrator set the current override; only a central administrator "
            "can replace or clear it.",
            code="central_override",
        )


def set_override(
    session: Session,
    user: AuthenticatedUser,
    incident_id: uuid.UUID,
    level: PriorityLevel,
    reason: str,
    *,
    now: datetime | None = None,
) -> PriorityOverride:
    """Override the incident's priority level with a mandatory reason. Replaces an active
    override. Refused below HIGH while an EMERGENCY escalation is unacknowledged."""
    now = now or datetime.now(UTC)
    incident = _incident_for_admin(session, user, incident_id)
    _not_own(user, incident, "override the priority of")
    _ensure_open(incident)
    lock_incidents(session, [incident.id])
    active = active_overrides(session, [incident.id]).get(incident.id)
    _ensure_may_replace(user, active)
    escalation = latest_escalations(session, [incident.id]).get(incident.id)
    lowering = priority_rules.LEVEL_RANK[level] > priority_rules.LEVEL_RANK[SAFE_FLOOR]
    if (
        lowering
        and escalation is not None
        and escalation.status == EscalationStatus.OPEN
        and escalation.level == EscalationLevel.EMERGENCY
    ):
        raise ConflictError(
            "The incident has an open EMERGENCY escalation (a risk to human safety). "
            "Acknowledge the escalation before lowering its priority below HIGH.",
            code="escalation_open",
        )
    entry = latest_entry(session, intelligence.visibility_of(user), incident.id)
    computed = entry.priority_level if entry is not None else None
    previous_level = active.priority_level if active is not None else computed
    if active is not None:
        active.cleared_at = now
        active.cleared_by = user.user_id
        active.clear_reason = REPLACED
        session.flush()  # one active override per incident (partial unique index)
    row = PriorityOverride(
        id=uuid.uuid4(),
        incident_id=incident.id,
        priority_level=level,
        reason=reason,
        overridden_by=user.user_id,
        overridden_by_role=user.role,
        computed_level=computed,
        incident_priority_id=entry.id if entry is not None else None,
        created_at=now,
    )
    session.add(row)
    session.add(
        PriorityChange(
            incident_id=incident.id,
            change_type=PriorityChangeType.OVERRIDE_SET,
            from_level=previous_level,
            to_level=level,
            score=entry.score if entry is not None else None,
            previous_score=None,
            incident_priority_id=entry.id if entry is not None else None,
            override_id=row.id,
            changed_by=user.user_id,
            reason=reason,
            detail={
                "computed_level": computed,
                "replaced_override_id": _str(active.id) if active is not None else None,
                "run_id": _str(entry.run_id) if entry is not None else None,
            },
            visibility=None,  # an override applies in every view
            created_at=now,
        )
    )
    session.add(
        AuditLog(
            actor_id=user.user_id,
            action=OVERRIDDEN,
            entity_type=EntityType.INCIDENT,
            entity_id=incident.id,
            old_values={
                "effective_level": previous_level,
                "override_id": _str(active.id) if active is not None else None,
            },
            new_values={
                "override_id": str(row.id),
                "priority_level": level.value,
                "computed_level": computed,
                "reason": reason,
            },
        )
    )
    session.commit()
    return row


def clear_override(
    session: Session,
    user: AuthenticatedUser,
    incident_id: uuid.UUID,
    reason: str,
    *,
    now: datetime | None = None,
) -> PriorityOverride:
    """Remove the active override (with a mandatory reason): the computed level applies
    again from the next prioritisation."""
    now = now or datetime.now(UTC)
    incident = _incident_for_admin(session, user, incident_id)
    _not_own(user, incident, "change the priority of")
    lock_incidents(session, [incident.id])
    active = active_overrides(session, [incident.id]).get(incident.id)
    if active is None:
        raise NotFoundError("The incident's priority is not overridden.", code="no_override")
    _ensure_may_replace(user, active)
    entry = latest_entry(session, intelligence.visibility_of(user), incident.id)
    computed = entry.priority_level if entry is not None else None
    active.cleared_at = now
    active.cleared_by = user.user_id
    active.clear_reason = reason
    session.add(
        PriorityChange(
            incident_id=incident.id,
            change_type=PriorityChangeType.OVERRIDE_CLEARED,
            from_level=active.priority_level,
            to_level=computed,
            score=entry.score if entry is not None else None,
            previous_score=None,
            incident_priority_id=entry.id if entry is not None else None,
            override_id=active.id,
            changed_by=user.user_id,
            reason=reason,
            detail={
                "computed_level": computed,
                "run_id": _str(entry.run_id) if entry is not None else None,
            },
            visibility=None,
            created_at=now,
        )
    )
    session.add(
        AuditLog(
            actor_id=user.user_id,
            action=OVERRIDE_CLEARED,
            entity_type=EntityType.INCIDENT,
            entity_id=incident.id,
            old_values={"override_id": str(active.id), "priority_level": active.priority_level},
            new_values={"effective_level": computed, "reason": reason},
        )
    )
    session.commit()
    return active


# ---------------------------------------------------------------------- computed changes


def previous_entries(
    session: Session, visibility: str, incident_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, IncidentPriority]:
    """Each incident's entry in the newest earlier run within `visibility`."""
    if not incident_ids:
        return {}
    newest = (
        select(
            IncidentPriority.id,
            func.row_number()
            .over(
                partition_by=IncidentPriority.incident_id,
                order_by=(PriorityRun.created_at.desc(), PriorityRun.id.desc()),
            )
            .label("n"),
        )
        .join(PriorityRun, IncidentPriority.run_id == PriorityRun.id)
        .where(PriorityRun.visibility == visibility, IncidentPriority.incident_id.in_(incident_ids))
        .subquery()
    )
    rows = session.scalars(
        select(IncidentPriority)
        .join(newest, newest.c.id == IncidentPriority.id)
        .where(newest.c.n == 1)
    ).all()
    return {row.incident_id: row for row in rows}


def change_detail(
    previous: dict[str, Any] | None, entry: dict[str, Any]
) -> tuple[str, dict[str, Any]]:
    """Why the computed level changed: the factors whose points moved and the safety rules
    that started or stopped applying (pure)."""
    level, score = entry["priority_level"], entry["score"]
    if previous is None:
        return (
            f"First prioritisation in this view: {level}, score {score:g}.",
            {"factor_changes": [], "rules_added": [], "rules_removed": []},
        )
    before = {f["factor"]: f for f in previous.get("factors", []) if isinstance(f, dict)}
    changes = []
    for factor in entry["factors"]:
        old = before.get(factor["factor"], {}).get("points", 0.0)
        delta = round(factor["points"] - (old or 0.0), 1)
        if abs(delta) >= 0.1:
            changes.append(
                {
                    "factor": factor["factor"],
                    "label": factor["label"],
                    "from_points": old,
                    "to_points": factor["points"],
                    "delta": delta,
                }
            )
    changes.sort(key=lambda c: -abs(c["delta"]))

    def raised(item: dict[str, Any]) -> set[str]:
        return {
            str(r.get("rule_id"))
            for r in item.get("rules_applied", [])
            if isinstance(r, dict) and r.get("effect") == "RAISED"
        }

    added = sorted(raised(entry) - raised(previous))
    removed = sorted(raised(previous) - raised(entry))
    parts = [
        f"{previous.get('priority_level')} to {level}: score {previous.get('score', 0):g} to "
        f"{score:g}."
    ]
    if changes:
        parts.append(
            "Factor changes: " + "; ".join(f"{c['label']} {c['delta']:+g}" for c in changes) + "."
        )
    if added:
        parts.append("Safety rules now raising it: " + ", ".join(added) + ".")
    if removed:
        parts.append("Safety rules no longer raising it: " + ", ".join(removed) + ".")
    return " ".join(parts), {
        "factor_changes": changes,
        "rules_added": added,
        "rules_removed": removed,
    }


def computed_changes(
    previous: dict[uuid.UUID, IncidentPriority],
    stored: Sequence[tuple[dict[str, Any], uuid.UUID]],
    *,
    run_id: uuid.UUID,
    visibility: str,
    now: datetime,
) -> list[PriorityChange]:
    """A change for every incident prioritised for the first time in this visibility, or
    whose computed level differs from its previous entry. `stored`: (entry, entry row id)."""
    changes = []
    for entry, entry_id in stored:
        incident_id = entry["incident"]["incident_id"]
        before = previous.get(incident_id)
        if before is not None and before.priority_level == entry["priority_level"]:
            continue
        reason, detail = change_detail(before.result if before is not None else None, entry)
        changes.append(
            PriorityChange(
                incident_id=incident_id,
                change_type=PriorityChangeType.COMPUTED,
                from_level=before.priority_level if before is not None else None,
                to_level=entry["priority_level"],
                previous_score=before.score if before is not None else None,
                score=entry["score"],
                incident_priority_id=entry_id,
                override_id=None,
                changed_by=None,
                reason=reason,
                detail={
                    **detail,
                    "run_id": str(run_id),
                    "previous_run_id": _str(before.run_id) if before is not None else None,
                },
                visibility=visibility,
                created_at=now,
            )
        )
    return changes


# ------------------------------------------------------------------------------ reading


def evidence_visible(user: AuthenticatedUser, visibility: str) -> bool:
    return user.scope is AccessScope.CITY or visibility == intelligence.visibility_of(user)


def escalation_out(row: EscalationEvent, user: AuthenticatedUser) -> dict[str, Any]:
    """An escalation as the caller may see it: evidence and caveats built from records
    outside their visibility are withheld (the rules met and their reasons are not)."""
    visible = evidence_visible(user, row.visibility)
    detail = row.detail or {}
    rules = [
        {**r, "evidence": r.get("evidence", []) if visible else []}
        for r in row.rules
        if isinstance(r, dict)
    ]
    return {
        "escalation_id": row.id,
        "incident_id": row.incident_id,
        "level": row.level,
        "status": row.status,
        "trigger": row.trigger,
        "rules": rules,
        "human_safety_risk": bool(detail.get("human_safety_risk")),
        "priority_level": row.priority_level,
        "score": row.score,
        "caveats": detail.get("caveats", []) if visible else [],
        "data_issues": detail.get("data_issues", []) if visible else [],
        "evidence_hidden": not visible,
        "evidence_note": None if visible else HIDDEN,
        "visibility": row.visibility,
        "incident_priority_id": row.incident_priority_id,
        "previous_escalation_id": row.previous_escalation_id,
        "notified": detail.get("notified", 0),
        "created_at": row.created_at,
        "acknowledged_by": row.acknowledged_by,
        "acknowledged_at": row.acknowledged_at,
        "acknowledgement_note": row.acknowledgement_note,
    }


def emergencies(
    session: Session,
    user: AuthenticatedUser,
    *,
    statuses: Sequence[EscalationStatus],
    levels: Sequence[EscalationLevel] | None,
    limit: int,
    offset: int,
) -> tuple[list[EscalationEvent], int, dict[str, int]]:
    """Escalations of incidents in the caller's scope: EMERGENCY first, then the longest
    waiting. Also the number of OPEN escalations per level."""
    ensure_permissions(user, Permission.SUBMISSION_REVIEW)
    scope = scope_filter(
        user, department_column=Incident.department_id, owner_columns=[Incident.reported_by]
    )
    filters = [scope, EscalationEvent.status.in_(list(statuses))]
    if levels:
        filters.append(EscalationEvent.level.in_(list(levels)))
    joined = select(EscalationEvent).join(Incident, EscalationEvent.incident_id == Incident.id)
    total = session.scalar(select(func.count()).select_from(joined.where(*filters).subquery()))
    rows = session.scalars(
        joined.options(contains_eager(EscalationEvent.incident).joinedload(Incident.department))
        .where(*filters)
        .order_by(
            case((EscalationEvent.level == EscalationLevel.EMERGENCY, 0), else_=1),
            EscalationEvent.created_at,
            EscalationEvent.id,
        )
        .limit(limit)
        .offset(offset)
    ).all()
    counts = {str(level): 0 for level in EscalationLevel}
    for level, count in session.execute(
        select(EscalationEvent.level, func.count())
        .join(Incident, EscalationEvent.incident_id == Incident.id)
        .where(scope, EscalationEvent.status == EscalationStatus.OPEN)
        .group_by(EscalationEvent.level)
    ).all():
        counts[str(level)] = count
    return list(rows), total or 0, counts


@dataclass(slots=True)
class History:
    incident: Incident
    changes: list[PriorityChange]
    total: int
    overrides: list[PriorityOverride]
    escalations: list[EscalationEvent]
    entry: IncidentPriority | None


def history(
    session: Session,
    user: AuthenticatedUser,
    incident_id: uuid.UUID,
    *,
    limit: int,
    offset: int,
) -> History:
    """The incident's priority changes (computed ones in the caller's visibility; overrides
    everywhere), every override and every escalation, newest first."""
    incident = _incident_for_admin(session, user, incident_id)
    filters: list[Any] = [PriorityChange.incident_id == incident.id]
    if user.scope is not AccessScope.CITY:
        filters.append(
            or_(
                PriorityChange.visibility == intelligence.visibility_of(user),
                PriorityChange.visibility.is_(None),
            )
        )
    total = session.scalar(select(func.count()).select_from(PriorityChange).where(*filters))
    changes = session.scalars(
        select(PriorityChange)
        .where(*filters)
        .order_by(PriorityChange.created_at.desc(), PriorityChange.id)
        .limit(limit)
        .offset(offset)
    ).all()
    overrides = session.scalars(
        select(PriorityOverride)
        .where(PriorityOverride.incident_id == incident.id)
        .order_by(PriorityOverride.created_at.desc(), PriorityOverride.id)
    ).all()
    escalations = session.scalars(
        select(EscalationEvent)
        .where(EscalationEvent.incident_id == incident.id)
        .order_by(EscalationEvent.created_at.desc(), EscalationEvent.id)
    ).all()
    return History(
        incident=incident,
        changes=list(changes),
        total=total or 0,
        overrides=list(overrides),
        escalations=list(escalations),
        entry=latest_entry(session, intelligence.visibility_of(user), incident.id),
    )
