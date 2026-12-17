"""Coordinated action-plan rules: decision -> ordered, scheduled, validated plan.

Pure functions, no database and no AI. The central agent (UrbanATCDecisionAgent) supplies the
decision; this module turns it into a plan:

    build_plan   decision + subject + priority -> plan document, then `finalise`
    finalise     execution order (dependency stages), schedules, participating departments,
                 validation. Also run on every administrator modification (approval phase), so
                 an edited plan is checked exactly like a generated one.
    validate     errors (the plan cannot be stored) and warnings (shown to the approver)

Scheduling never invents crew or equipment availability. An incident plan gets a response
target from a published policy table (RESPONSE_TARGET_HOURS, by recommended priority), timed
from plan generation; planned-work plans use the work's own recorded window. Every schedule
says which of the two it rests on.
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from app.models.enums import (
    PlanPrioritySource,
    PriorityLevel,
    RiskLevel,
    ScheduleTiming,
)
from app.schemas.action_plan import PlanDocument
from app.schemas.decision_agent import CENTRAL

RULES_VERSION = "1.0"

# Policy response targets by recommended priority: hours from plan generation by which the
# first response should be under way. A prototype policy, not a service-level agreement.
RESPONSE_TARGET_HOURS: dict[PriorityLevel, int] = {
    PriorityLevel.CRITICAL: 1,
    PriorityLevel.HIGH: 4,
    PriorityLevel.MEDIUM: 24,
    PriorityLevel.LOW: 72,
}
RISK_TO_LEVEL: dict[RiskLevel, PriorityLevel] = {
    RiskLevel.CRITICAL: PriorityLevel.CRITICAL,
    RiskLevel.HIGH: PriorityLevel.HIGH,
    RiskLevel.MEDIUM: PriorityLevel.MEDIUM,
    RiskLevel.LOW: PriorityLevel.LOW,
}
# Tie-breaks for actions that are ready at the same time: most urgent first, then by kind
# (raise the alarm, protect people, contain, verify, then coordinate and inform).
PRIORITY_ORDER = ("IMMEDIATE", "HIGH", "MEDIUM", "LOW")
KIND_ORDER = ("ESCALATE", "PROTECT", "CONTAIN", "VERIFY", "COORDINATE", "SCHEDULE", "INFORM")
# Planned work: what must happen before the work starts, and what happens while it runs.
BEFORE_WORK_KINDS = frozenset({"ESCALATE", "VERIFY", "COORDINATE", "SCHEDULE", "INFORM"})

NO_RESOURCES = (
    "Crew, vehicle and equipment availability is not recorded in Urban ATC, so this plan does "
    "not assume any. Departments confirm resources when tasks are assigned."
)
TARGET_NOTE = (
    "Times are Urban ATC policy response targets for the recommended priority, measured from "
    "plan generation. They are not confirmed crew bookings."
)
WINDOW_NOTE = "Times come from the planned work's recorded schedule."


class PlanInvalidError(ValueError):
    """The plan has validation errors and must not be stored."""

    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors


@dataclass(frozen=True)
class PriorityInput:
    level: PriorityLevel
    source: PlanPrioritySource
    reasons: list[str]
    rank: int | None = None
    score: float | None = None
    run_id: uuid.UUID | None = None
    override_reason: str | None = None
    escalation_level: str | None = None


@dataclass(frozen=True)
class SubjectInput:
    type: str  # INCIDENT or PLANNED_WORK
    id: uuid.UUID
    reference: str
    title: str
    department: str
    planned_start: datetime | None = None
    planned_end: datetime | None = None


@dataclass
class Validation:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def priority_from_decision(decision: dict[str, Any]) -> PriorityInput:
    """Fallback when the incident has not been prioritised (and for planned work, which is
    never ranked): the decision's risk level, clearly labelled as such."""
    risk = RiskLevel(decision["risk_level"])
    return PriorityInput(
        level=RISK_TO_LEVEL[risk],
        source=PlanPrioritySource.DECISION_RISK,
        reasons=[
            f"Mapped from the central agent's risk level {risk}: "
            f"{decision.get('risk_explanation') or 'no explanation recorded'}"
        ],
    )


# ------------------------------------------------------------------------------- order


def order_actions(actions: list[dict[str, Any]]) -> tuple[list[str], dict[str, int]]:
    """Execution order and dependency stage of each action.

    Kahn's algorithm over `depends_on`: an action comes after everything it depends on;
    among actions that are ready together, the more urgent (then by kind, then by id) first.
    Stage 1 has no dependencies; stage n depends on something in stage n-1. Raises
    PlanInvalidError for unknown or self dependencies and for cycles."""
    by_id = {a["action_id"]: a for a in actions}
    errors = []
    for action in actions:
        for dep in action.get("depends_on", []):
            if dep == action["action_id"]:
                errors.append(f"Action {dep} depends on itself.")
            elif dep not in by_id:
                errors.append(f"Action {action['action_id']} depends on unknown action {dep}.")
    if errors:
        raise PlanInvalidError(errors)

    def key(action_id: str) -> tuple[int, int, str]:
        a = by_id[action_id]
        kind = KIND_ORDER.index(a["kind"]) if a["kind"] in KIND_ORDER else len(KIND_ORDER)
        return (PRIORITY_ORDER.index(a["priority"]), kind, action_id)

    waiting = {i: set(by_id[i].get("depends_on", [])) for i in by_id}
    dependents: dict[str, list[str]] = defaultdict(list)
    for action_id, deps in waiting.items():
        for dep in deps:
            dependents[dep].append(action_id)
    stage = {i: 1 for i in by_id}
    ready = sorted((i for i, deps in waiting.items() if not deps), key=key)
    order: list[str] = []
    while ready:
        current = ready.pop(0)
        order.append(current)
        for nxt in dependents[current]:
            waiting[nxt].discard(current)
            stage[nxt] = max(stage[nxt], stage[current] + 1)
            if not waiting[nxt]:
                ready.append(nxt)
        ready.sort(key=key)
    if len(order) != len(by_id):
        stuck = sorted(set(by_id) - set(order))
        raise PlanInvalidError([f"Actions {', '.join(stuck)} depend on each other in a cycle."])
    return order, stage


# ---------------------------------------------------------------------------- schedule


def response_target(level: PriorityLevel) -> int:
    return RESPONSE_TARGET_HOURS[level]


def proposed_schedule(
    subject: dict[str, Any], level: PriorityLevel, generated_at: datetime
) -> dict[str, Any]:
    if subject["type"] == "PLANNED_WORK":
        notes = [WINDOW_NOTE]
        return {
            "basis": "PLANNED_WORK_WINDOW",
            "work_start": subject.get("planned_start"),
            "work_end": subject.get("planned_end"),
            "notes": notes,
        }
    hours = response_target(level)
    return {
        "basis": "POLICY_RESPONSE_TARGET",
        "response_target_hours": hours,
        "starts_at": generated_at,
        "respond_by": generated_at + timedelta(hours=hours),
        "notes": [TARGET_NOTE, f"Response target for {level} priority: {hours} hour(s)."],
    }


def schedule_action(action: dict[str, Any], schedule: dict[str, Any]) -> dict[str, Any]:
    after = list(action.get("depends_on", []))
    if schedule["basis"] == "PLANNED_WORK_WINDOW":
        start, end = schedule.get("work_start"), schedule.get("work_end")
        if action["kind"] in BEFORE_WORK_KINDS:
            return {
                "timing": ScheduleTiming.BEFORE_WORK_START,
                "target_by": start,
                "after_actions": after,
                "basis": "Before the planned work starts (recorded schedule).",
            }
        return {
            "timing": ScheduleTiming.DURING_WORK_WINDOW,
            "not_before": start,
            "target_by": end,
            "after_actions": after,
            "basis": "During the planned work's recorded window.",
        }
    respond_by = schedule.get("respond_by")
    if action["priority"] == "IMMEDIATE":
        return {
            "timing": ScheduleTiming.IMMEDIATE,
            "not_before": schedule.get("starts_at"),
            "target_by": respond_by,
            "after_actions": after,
            "basis": "Immediate action; policy response target applies.",
        }
    if action["priority"] in ("HIGH", "MEDIUM") and action["kind"] not in ("INFORM", "SCHEDULE"):
        return {
            "timing": ScheduleTiming.WITHIN_RESPONSE_TARGET,
            "not_before": schedule.get("starts_at"),
            "target_by": respond_by,
            "after_actions": after,
            "basis": "Within the policy response target for the plan's priority.",
        }
    return {
        "timing": ScheduleTiming.TO_BE_SCHEDULED,
        "after_actions": after,
        "basis": "No time can be proposed from the available data; the department schedules it.",
    }


# ---------------------------------------------------------------------------- validate


def validate(doc: dict[str, Any], now: datetime) -> Validation:
    """Checks a (finalised) plan document. Errors block storing it; warnings are shown."""
    result = Validation()
    actions = doc.get("actions", [])
    if not actions:
        result.errors.append("The plan has no actions.")
    ids = [a["action_id"] for a in actions]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        result.errors.append(f"Duplicate action IDs: {', '.join(duplicates)}.")
    for action in actions:
        if not str(action.get("description", "")).strip():
            result.errors.append(f"Action {action['action_id']} has no description.")
        sched = action.get("schedule") or {}
        start, end = sched.get("not_before"), sched.get("target_by")
        if start is not None and end is not None and end < start:
            result.errors.append(f"Action {action['action_id']} must finish after it starts.")

    departments = [d["department"] for d in doc.get("participating_departments", [])]
    if len(departments) != len(set(departments)):
        result.errors.append("A department is listed twice among participating departments.")
    for action in actions:
        if action["department"] != CENTRAL and action["department"] not in departments:
            result.errors.append(
                f"Action {action['action_id']} is assigned to {action['department']}, which is "
                "not a participating department."
            )

    subject = doc["subject"]
    if subject["type"] == "PLANNED_WORK":
        start, end = subject.get("planned_start"), subject.get("planned_end")
        if start is not None and end is not None and end <= start:
            result.errors.append("The planned work's recorded end is not after its start.")
        if start is not None and start < now:
            result.warnings.append(
                "The planned work's start time has already passed; confirm the schedule with "
                "the department before approving."
            )

    priority = doc["recommended_priority"]
    if priority["source"] == PlanPrioritySource.DECISION_RISK and subject["type"] == "INCIDENT":
        result.warnings.append(
            "The incident has not been ranked against other open incidents; its priority comes "
            "from the agent's risk level. Run prioritisation for a comparative priority."
        )
    if priority["emergency"] and not any(a["priority"] == "IMMEDIATE" for a in actions):
        result.warnings.append("Emergency plan without an IMMEDIATE action.")
    if not any(a["executable"] for a in actions):
        result.warnings.append(
            "No action is addressed to a department, so no field task can be created from it."
        )
    overall = doc["data_reliability"]["overall"]
    if overall in ("SIMULATED_DATA", "INSUFFICIENT_DATA", "UNVERIFIED_DATA"):
        result.warnings.append(
            f"Data reliability is {overall}: verify the facts the actions rest on before acting."
        )
    needs_check = [a["action_id"] for a in actions if a.get("verification_required")]
    if needs_check:
        result.warnings.append(f"Actions needing on-site verification: {', '.join(needs_check)}.")
    return result


# ---------------------------------------------------------------------------- finalise


def finalise(doc: dict[str, Any], now: datetime) -> dict[str, Any]:
    """Order, stage and schedule the actions, refresh the participating departments, validate.

    Returns the validated document (JSON-ready). Raises PlanInvalidError on errors."""
    actions = doc["actions"]
    order, stage = order_actions(actions)
    schedule = doc["proposed_schedule"]
    position = {action_id: n for n, action_id in enumerate(order, start=1)}
    for action in actions:
        action["sequence"] = position[action["action_id"]]
        action["stage"] = stage[action["action_id"]]
        action["executable"] = action["department"] != CENTRAL
        action["schedule"] = schedule_action(action, schedule)
    actions.sort(key=lambda a: a["sequence"])
    doc["execution_order"] = order

    # Departments with actions take part; involved departments without actions stay listed
    # (e.g. VERIFY_ONLY). A department named only by an administrator's change is added.
    listed = {d["department"]: d for d in doc["participating_departments"]}
    owners: dict[str, list[str]] = defaultdict(list)
    for action in actions:
        if action["department"] != CENTRAL:
            owners[action["department"]].append(action["action_id"])
    for code in owners:
        if code not in listed:
            listed[code] = {
                "department": code,
                "role": "COORDINATING",
                "reason": "Responsible for actions in this plan.",
                "action_ids": [],
            }
    rank = {"PRIMARY": 0, "COORDINATING": 1, "VERIFY_ONLY": 2}
    doc["participating_departments"] = sorted(
        ({**entry, "action_ids": owners.get(code, [])} for code, entry in listed.items()),
        key=lambda d: (rank[d["role"]], d["department"]),
    )

    doc["validation"] = {"valid": True, "errors": [], "warnings": [], "validated_at": now}
    checked = validate(PlanDocument.model_validate(doc).model_dump(mode="python"), now)
    if checked.errors:
        raise PlanInvalidError(checked.errors)
    doc["validation"]["warnings"] = checked.warnings
    return PlanDocument.model_validate(doc).model_dump(mode="json")


# ------------------------------------------------------------------------------- build


def _risks(decision: dict[str, Any]) -> list[dict[str, Any]]:
    risks: list[dict[str, Any]] = []

    def add(description: str, precaution: str | None = None, source: str = "RULE") -> None:
        risks.append(
            {
                "risk_id": f"R{len(risks) + 1:02d}",
                "description": description,
                "precaution": precaution,
                "source": source,
            }
        )

    add(f"Risk level {decision['risk_level']}: {decision['risk_explanation']}")
    for conflict in decision.get("conflicts", []):
        add(conflict["description"], conflict.get("resolution_explanation"))
    for action in decision.get("recommended_actions", []):
        if action.get("verification_required") and action.get("verification_requirement"):
            add(
                f"Action {action['action_id']} rests on information that is not verified.",
                action["verification_requirement"],
            )
    for reason in decision.get("human_review_reasons", []):
        add(reason)
    ai = decision.get("ai_explanation") or {}
    if ai.get("status") == "SUCCEEDED":
        for caution in ai.get("cautions", []):
            add(caution, source="AI")
    return risks


def _alternatives(decision: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for conflict in decision.get("conflicts", []):
        for option in conflict.get("options", []):
            out.append(
                {
                    "alternative_id": f"{conflict['conflict_id']}-{option['option_id']}",
                    "conflict_id": conflict["conflict_id"],
                    "description": option["description"],
                    "protects": list(option.get("protects", [])),
                    "compromises": list(option.get("compromises", [])),
                    "recommended": option["option_id"] == conflict["recommended_option_id"],
                }
            )
    return out


def build_plan(
    decision: dict[str, Any],
    subject: SubjectInput,
    priority: PriorityInput,
    *,
    now: datetime,
) -> dict[str, Any]:
    """A validated plan document from a stored central-agent decision. Raises
    PlanInvalidError if the result does not validate."""
    emergency = bool(decision.get("immediate_review_required")) or (
        priority.escalation_level is not None
    )
    subject_block = {
        "type": subject.type,
        "id": subject.id,
        "reference": subject.reference,
        "title": subject.title,
        "department": subject.department,
        "planned_start": subject.planned_start,
        "planned_end": subject.planned_end,
    }
    actions = [
        {
            "action_id": a["action_id"],
            "sequence": 1,
            "stage": 1,
            "department": a["department"],
            "kind": a["kind"],
            "description": a["action"],
            "reason": a["reason"],
            "priority": a["priority"],
            "depends_on": list(a.get("depends_on", [])),
            "verification_required": a["verification_required"],
            "verification_requirement": a.get("verification_requirement"),
            "supporting_evidence": list(a.get("supporting_evidence", [])),
            "evidence_refs": list(a.get("evidence_refs", [])),
            "schedule": {"timing": ScheduleTiming.TO_BE_SCHEDULED, "basis": ""},
            "executable": a["department"] != CENTRAL,
            "source": "AGENT",
        }
        for a in decision["recommended_actions"]
    ]
    reasons = list(priority.reasons)
    if priority.override_reason:
        reasons.insert(0, f"Administrator override: {priority.override_reason}")
    if emergency:
        reasons.insert(0, "Emergency: flagged for immediate administrator attention.")
    priority_block = {
        "level": priority.level,
        "source": priority.source,
        "rank": priority.rank,
        "score": priority.score,
        "prioritisation_run_id": priority.run_id,
        "override_reason": priority.override_reason,
        "emergency": emergency,
        "escalation_level": priority.escalation_level,
        "reasons": reasons,
    }
    source_text = {
        PlanPrioritySource.OVERRIDE: "set by an administrator's override",
        PlanPrioritySource.PRIORITISATION: "from the multi-incident prioritisation",
        PlanPrioritySource.DECISION_RISK: "mapped from the central agent's risk level",
    }[priority.source]
    missing = list(decision.get("missing_information", []))
    missing.append({"item": NO_RESOURCES, "kind": "DATASET", "source": "RULE"})
    ai = decision.get("ai_explanation") or {}
    understanding = decision["incident_understanding"]
    doc: dict[str, Any] = {
        "subject": subject_block,
        "title": f"Coordinated plan: {subject.reference} {subject.title}"[:200],
        "incident_summary": decision["summary"],
        "problem_statement": understanding["problem_statement"],
        "recommended_priority": priority_block,
        "priority_explanation": f"{priority.level} priority, {source_text}. "
        + " ".join(reasons[:3]),
        "risk_level": decision["risk_level"],
        "confidence_level": decision["confidence_level"],
        "participating_departments": [
            {
                "department": d["department"],
                "role": d["role"],
                "reason": d["reason"],
                "action_ids": [],
            }
            for d in decision["involved_departments"]
        ],
        "actions": actions,
        "execution_order": [],
        "proposed_schedule": proposed_schedule(subject_block, priority.level, now),
        "alternatives": _alternatives(decision),
        "risks_and_precautions": _risks(decision),
        "supporting_evidence": decision["supporting_evidence"],
        "missing_information": missing,
        "data_reliability": decision["data_reliability"],
        "resources": {"status": "UNKNOWN", "note": NO_RESOURCES},
        "administrator_instructions": [],
        "generation": {
            "agent": decision["agent"],
            "decision_id": decision["decision_id"],
            "decision_generated_at": decision["generated_at"],
            "ai_status": ai.get("status", "NOT_CONFIGURED"),
            "ai_summary": ai.get("summary") if ai.get("status") == "SUCCEEDED" else None,
            "generated_at": now,
        },
    }
    return finalise(doc, now)
