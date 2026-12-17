"""Emergency escalation: deterministic rules for incidents that need immediate administrator
attention (pure, no I/O, no AI).

Evaluated on the same evidence and the same evaluated priority as the prioritisation
(priority_rules), every time incidents are prioritised and right after an incident is
analysed automatically (or submitted, when automatic analysis is off). Gemini plays no part:
it can explain an escalation afterwards, never cause, prevent or change one.

Human safety comes first: the two EMERGENCY rules are about risk to people, and are checked
before everything else.

  rule                        level      when
  LIFE_THREAT_REPORTED        EMERGENCY  the report contains emergency indicators (fire, smoke,
                                         explosion, electrocution, live wire, injury, trapped,
                                         drowning, gas leak, collapse...), by the same
                                         deterministic word check the incident analysis uses
  LIFE_SAFETY_HAZARD          EMERGENCY  a life-safety cross-department rule backed by real data
                                         (water near electrical equipment, digging near power
                                         cables, dark traffic signals), or a life-safety conflict
                                         in the central agent's current decision
  CRITICAL_PRIORITY           URGENT     the computed priority is CRITICAL
  CRITICAL_SEVERITY_REPORTED  URGENT     the reported severity is CRITICAL
  IMMEDIATE_REVIEW_REQUIRED   URGENT     the incident analysis requires immediate human review
  CRITICAL_FACILITY_AT_RISK   URGENT     a hospital within 200 m (real data) and a computed
                                         priority of HIGH or CRITICAL
  SAFETY_UNASSESSED           URGENT     severity HIGH or CRITICAL while the human-safety risk
                                         cannot be assessed (no usable analysis, and none in
                                         progress)

The escalation level is the highest level among the rules met.

Uncertain data never suppresses an escalation. The rules that need no analysis (the report's
words, the reported severity) apply to every incident, analysed or not, verified or not; a
missing, failed or rejected analysis is itself a reason to escalate a serious report
(SAFETY_UNASSESSED). Unverified or simulated data is never treated as verified: a life-safety
rule that fired only on such data does not escalate, and is reported as a caveat to check.

An administrator's priority override does not change these rules (they use the computed
level) and never closes an escalation.
"""

from typing import Any

from app.core.logging import get_logger
from app.intelligence import priority_rules
from app.intelligence.priority_rules import PriorityEvidence
from app.models.enums import EscalationLevel, PriorityLevel, Severity

logger = get_logger(__name__)

VERSION = "1.0"
NOTE = (
    "Deterministic escalation rules: no AI decided this. An escalation asks an administrator "
    "to look at the incident now; nothing is executed automatically."
)

E = EscalationLevel
LEVEL_RANK = {E.EMERGENCY: 0, E.URGENT: 1}

# rule_id: (level, reason). In evaluation order: human safety first.
RULES: dict[str, tuple[EscalationLevel, str]] = {
    "LIFE_THREAT_REPORTED": (
        E.EMERGENCY,
        "The report contains emergency indicators: a possible risk to human life or safety.",
    ),
    "LIFE_SAFETY_HAZARD": (
        E.EMERGENCY,
        "Recorded data shows a life-safety hazard (a life-safety rule backed by real data, or "
        "a life-safety conflict in the central agent's decision).",
    ),
    "CRITICAL_PRIORITY": (E.URGENT, "The computed priority is CRITICAL."),
    "CRITICAL_SEVERITY_REPORTED": (E.URGENT, "The reported severity is CRITICAL."),
    "IMMEDIATE_REVIEW_REQUIRED": (
        E.URGENT,
        "The incident analysis requires immediate human review.",
    ),
    "CRITICAL_FACILITY_AT_RISK": (
        E.URGENT,
        "A hospital is within 200 m and the computed priority is HIGH or CRITICAL.",
    ),
    "SAFETY_UNASSESSED": (
        E.URGENT,
        "A HIGH or CRITICAL severity report whose human-safety risk cannot be assessed: no "
        "usable analysis.",
    ),
}
# What each rule rests on.
BASIS = {
    "LIFE_THREAT_REPORTED": "REPORT",
    "LIFE_SAFETY_HAZARD": "RECORDED_DATA",
    "CRITICAL_PRIORITY": "COMPUTED_PRIORITY",
    "CRITICAL_SEVERITY_REPORTED": "REPORT",
    "IMMEDIATE_REVIEW_REQUIRED": "RECORDED_DATA",
    "CRITICAL_FACILITY_AT_RISK": "RECORDED_DATA",
    "SAFETY_UNASSESSED": "MISSING_DATA",
}
SERIOUS = {Severity.HIGH.value, Severity.CRITICAL.value}
ANALYSIS_IN_PROGRESS = "PENDING"


def _factor(item: dict[str, Any], name: str) -> dict[str, Any]:
    return next(f for f in item["factors"] if f["factor"] == name)


def _rule(rule_id: str, evidence: list[str]) -> dict[str, Any]:
    level, reason = RULES[rule_id]
    return {
        "rule_id": rule_id,
        "level": level,
        "reason": reason,
        "basis": BASIS[rule_id],
        "evidence": evidence,
    }


def _check(name: str, check: Any, *args: Any) -> Any:
    """A rule whose recorded input cannot be read is skipped and logged, never an error."""
    try:
        return check(*args)
    except (KeyError, TypeError, ValueError, AttributeError, IndexError, StopIteration) as exc:
        logger.warning(
            "Escalation rule could not be evaluated", extra={"rule": name, "error": str(exc)}
        )
        return None


def _rules(ev: PriorityEvidence, item: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    met: list[dict[str, Any]] = []
    caveats: list[str] = []
    computed = PriorityLevel(item["priority_level"])

    words = _check("LIFE_THREAT_REPORTED", priority_rules.emergency_indicators, ev) or []
    if words:
        met.append(_rule("LIFE_THREAT_REPORTED", [f"The report mentions: {', '.join(words)}."]))

    impacts = _check("LIFE_SAFETY_HAZARD", priority_rules.life_safety_impacts, ev) or ([], [])
    conflicts = _check("LIFE_SAFETY_HAZARD", priority_rules.life_safety_conflicts, ev) or []
    supported, unverified = impacts
    if supported or conflicts:
        met.append(_rule("LIFE_SAFETY_HAZARD", [*supported, *conflicts]))
    if unverified:
        caveats.append(
            "A life-safety rule fired on unverified or simulated data only, so it does not "
            "escalate: " + "; ".join(unverified) + " Verify that data."
        )

    if computed is PriorityLevel.CRITICAL:
        met.append(
            _rule("CRITICAL_PRIORITY", [f"Computed priority CRITICAL, score {item['score']:g}."])
        )
    if ev.severity == Severity.CRITICAL:
        met.append(_rule("CRITICAL_SEVERITY_REPORTED", ["severity=CRITICAL"]))

    analysis = ev.analysis or {}
    if analysis.get("requires_immediate_human_review") is True:
        met.append(
            _rule(
                "IMMEDIATE_REVIEW_REQUIRED",
                ["The analysis sets requires_immediate_human_review."],
            )
        )

    facilities = _check("CRITICAL_FACILITY_AT_RISK", _factor, item, "critical_facilities")
    if (
        facilities is not None
        and facilities["status"] != "UNKNOWN"
        and (facilities["value"] or 0) >= 1.0
        and computed in (PriorityLevel.CRITICAL, PriorityLevel.HIGH)
    ):
        met.append(_rule("CRITICAL_FACILITY_AT_RISK", list(facilities["evidence"])))

    safety = _check("SAFETY_UNASSESSED", _factor, item, "human_safety")
    if (
        safety is not None
        and safety["status"] == "UNKNOWN"
        and ev.severity in SERIOUS
        and ev.analysis_state != ANALYSIS_IN_PROGRESS
    ):
        met.append(
            _rule(
                "SAFETY_UNASSESSED",
                [f"severity={ev.severity}", safety["unknown_reason"] or "Human safety unknown."],
            )
        )
    return met, caveats


def assess(ev: PriorityEvidence, item: dict[str, Any]) -> dict[str, Any]:
    """Whether the incident is escalated, at which level and by which rules. `item` is its
    evaluated priority (priority_rules.evaluate)."""
    met, caveats = _rules(ev, item)
    level = min((r["level"] for r in met), key=LEVEL_RANK.__getitem__) if met else None
    if met:
        verified = ev.status in priority_rules.VERIFIED_STATUSES
        if not verified and any(r["basis"] == "REPORT" for r in met):
            caveats.append(
                "Based on the report as submitted; an administrator has not verified it yet. "
                "Escalated anyway: an unverified report of a risk to people is not ignored."
            )
        if ev.analysis is None and ev.analysis_state == ANALYSIS_IN_PROGRESS:
            caveats.append("The incident's analysis is still in progress.")
        if ev.analysis is not None and ev.analysis_stale:
            caveats.append("The incident changed after its latest analysis.")
    return {
        "escalate": bool(met),
        "level": level,
        "rules": met,
        "human_safety_risk": any(r["level"] is E.EMERGENCY for r in met),
        "caveats": caveats,
        "version": VERSION,
        "note": NOTE,
    }


def rule_ids(rules: list[dict[str, Any]]) -> set[str]:
    return {str(r.get("rule_id")) for r in rules if isinstance(r, dict)}


def is_new(
    assessment: dict[str, Any],
    previous_level: str | None,
    previous_rules: list[dict[str, Any]] | None,
) -> bool:
    """Whether an assessment needs a new escalation, given the incident's latest one (any
    status): yes when there is none, when the level is higher, or when a rule was not already
    escalated. The same findings again never re-escalate (an acknowledged escalation stays
    acknowledged)."""
    if not assessment["escalate"]:
        return False
    if previous_level is None:
        return True
    if LEVEL_RANK[assessment["level"]] < LEVEL_RANK[EscalationLevel(previous_level)]:
        return True
    return not rule_ids(assessment["rules"]) <= rule_ids(previous_rules or [])
