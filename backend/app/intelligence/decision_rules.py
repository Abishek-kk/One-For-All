"""Deterministic decision engine of the central agent (UrbanATCDecisionAgent).

Pure functions, no database and no AI: they turn data gathered by the agent (an incident
analysis, nearby infrastructure, overlapping activities, dataset coverage) into a structured,
explainable recommendation. The same engine covers all four departments; their operational
knowledge lives in the tables below, not in separate agents.

    DEPARTMENT_PLAYBOOKS   per incident category: what the owning department should do
    CROSS_DEPARTMENT       per cascade rule: what another department is asked to do
    PRIORITY_RULES         the order used to resolve conflicts (life safety first)
    conflict rules         `_incident_conflicts` / `_work_conflicts`: when two departments'
                           needs clash, the options and which one the priority order prefers

Department involvement is graded by the evidence, never by proximity alone:

    PRIMARY       owns the incident or the planned work
    COORDINATING  a CONFIRMED or POTENTIAL impact backed by real data: a reported condition
                  (rule), a declared dependency, a stated coordination requirement, an
                  overlapping activity, or a verified drawn area
    VERIFY_ONLY   only simulated, assumed, outdated or unknown-quality data suggests an impact:
                  the department is asked to confirm the data, not to act
    (not listed)  assets merely nearby, or a rule whose condition the report does not mention

Conflict resolution compares options by what each one compromises, most important criterion
first (lexicographic). It is a transparent preference under stated rules, NOT an optimisation,
and every conflict that touches life safety or a critical facility needs human review.
"""

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.models.enums import (
    AssetCategory,
    ConfidenceLevel,
    CoordinationRequirement,
    DepartmentCode,
    ImpactStatus,
    IncidentCategory,
    PlaceCategory,
    ReliabilityStatus,
    RiskLevel,
    Severity,
)
from app.schemas.decision_agent import CENTRAL

A, C, D = AssetCategory, IncidentCategory, DepartmentCode
WEAK_DATA = {ReliabilityStatus.SIMULATED, ReliabilityStatus.OUTDATED, ReliabilityStatus.UNKNOWN}
DEPARTMENT_NAMES = {
    D.WATER: "Water Management",
    D.ROADS_TRAFFIC: "Roads & Traffic",
    D.ELECTRICITY: "Electricity",
    D.WASTE_MANAGEMENT: "Waste Management",
}

# ---------------------------------------------------------------------------- priority rules

PRIORITY_RULES: tuple[tuple[str, str], ...] = (
    ("LIFE_SAFETY", "Protect people from injury: electrical exposure, collapse, emergencies."),
    ("CRITICAL_FACILITIES", "Keep hospitals, schools and public facilities reachable and served."),
    ("CRITICAL_INFRASTRUCTURE", "Protect utility networks and assets other assets depend on."),
    ("INCIDENT_CONTAINMENT", "Stop the incident from spreading or getting worse."),
    ("PUBLIC_SERVICE_CONTINUITY", "Limit disruption to traffic, supply and collection services."),
    ("SCHEDULE_CONVENIENCE", "Keep planned work and department schedules as submitted."),
)
RANK = {criterion: rank for rank, (criterion, _) in enumerate(PRIORITY_RULES, start=1)}
REVIEW_CRITERIA = {"LIFE_SAFETY", "CRITICAL_FACILITIES"}
RESOLUTION_NOTE = (
    "Rule-based preference under the stated priority order, not an optimisation. "
    "An administrator decides."
)


def priority_rules() -> list[dict[str, Any]]:
    return [{"rank": RANK[c], "criterion": c, "description": text} for c, text in PRIORITY_RULES]


def choose_option(options: list[dict[str, Any]]) -> tuple[dict[str, Any], str]:
    """The option whose most important compromise is the least important (then: fewer
    compromises; then: listed first), and why."""

    def key(option: dict[str, Any]) -> tuple[int, ...]:
        return (*sorted(RANK[c] for c in option["compromises"]), 99)

    best = max(options, key=key)  # max() keeps the first of equal keys
    parts = []
    for option in options:
        worst = min(option["compromises"], key=RANK.__getitem__, default=None)
        parts.append(
            f"{option['option_id']} compromises "
            + (f"{worst} (rank {RANK[worst]})" if worst else "nothing on the priority list")
        )
    explanation = f"{best['option_id']} preferred: " + "; ".join(parts) + f". {RESOLUTION_NOTE}"
    return best, explanation


# -------------------------------------------------------------------- department playbooks


@dataclass(frozen=True, slots=True)
class Play:
    kind: str
    action: str
    reason: str
    criterion: str
    priority: str
    verification: str | None
    # Operational needs used by the conflict rules.
    needs: frozenset[str] = frozenset()


def _play(
    kind: str,
    action: str,
    reason: str,
    criterion: str,
    priority: str,
    verification: str | None = "Only after the incident is verified on site.",
    needs: Iterable[str] = (),
) -> Play:
    return Play(kind, action, reason, criterion, priority, verification, frozenset(needs))


DEPARTMENT_PLAYBOOKS: dict[IncidentCategory, tuple[Play, ...]] = {
    # WATER MANAGEMENT
    C.PIPELINE_LEAKAGE: (
        _play(
            "CONTAIN",
            "Identify the isolation points for the leaking section from Water network records "
            "and plan isolation and repair.",
            "A leaking main wastes water and can undermine the road surface.",
            "INCIDENT_CONTAINMENT",
            "HIGH",
            needs=["EXCAVATION", "ROAD_OCCUPANCY"],
        ),
        _play(
            "INFORM",
            "Prepare a supply-interruption notice for the area served by the section, if "
            "isolation is needed.",
            "Isolating a main interrupts supply to its customers.",
            "PUBLIC_SERVICE_CONTINUITY",
            "MEDIUM",
            needs=["WATER_INTERRUPTION"],
        ),
    ),
    C.WATER_SUPPLY_DISRUPTION: (
        _play(
            "VERIFY",
            "Determine the extent of the supply loss and the supply zone from Water records.",
            "The cause and the affected zone are needed before any restoration plan.",
            "PUBLIC_SERVICE_CONTINUITY",
            "HIGH",
            verification="Confirm with consumers or pressure readings in the area.",
        ),
        _play(
            "CONTAIN",
            "Arrange alternative supply (for example tankers) for priority consumers if the "
            "outage is confirmed to last.",
            "Long outages affect households and facilities.",
            "CRITICAL_FACILITIES",
            "MEDIUM",
        ),
    ),
    C.DRAINAGE_BLOCKAGE: (
        _play(
            "CONTAIN",
            "Inspect and clear the blocked drain or manhole.",
            "Blocked drainage causes waterlogging and road damage.",
            "INCIDENT_CONTAINMENT",
            "HIGH",
            needs=["ROAD_OCCUPANCY"],
        ),
    ),
    C.WATER_QUALITY_ISSUE: (
        _play(
            "VERIFY",
            "Collect water samples for testing and trace the possible contamination source.",
            "Contaminated supply is a public health risk.",
            "LIFE_SAFETY",
            "HIGH",
            verification="Laboratory test results.",
        ),
        _play(
            "INFORM",
            "Prepare a precautionary advisory for the affected supply zone if tests confirm "
            "contamination.",
            "Consumers need to know whether the water is safe.",
            "LIFE_SAFETY",
            "MEDIUM",
            verification="Only after test results confirm contamination.",
        ),
    ),
    # ROADS AND TRAFFIC
    C.ROAD_DAMAGE: (
        _play(
            "CONTAIN",
            "Barricade and mark the damaged section, then schedule the repair.",
            "Damaged roads are a hazard to vehicles and pedestrians.",
            "LIFE_SAFETY",
            "HIGH",
            needs=["ROAD_CLOSURE", "EXCAVATION"],
        ),
    ),
    C.ROAD_EXCAVATION: (
        _play(
            "VERIFY",
            "Check whether the excavation is authorised planned work and who is responsible "
            "for it.",
            "Unrecorded excavations can damage buried utilities.",
            "CRITICAL_INFRASTRUCTURE",
            "HIGH",
            verification="Match it against the planned-work register on site.",
        ),
        _play(
            "CONTAIN",
            "Make the excavation site safe (barricades, lighting, signage).",
            "Open trenches are a hazard to road users.",
            "LIFE_SAFETY",
            "HIGH",
            needs=["ROAD_OCCUPANCY"],
        ),
    ),
    C.TRAFFIC_DISRUPTION: (
        _play(
            "CONTAIN",
            "Assess the disruption and deploy traffic management or a diversion if needed.",
            "Disrupted traffic delays emergency and public services.",
            "PUBLIC_SERVICE_CONTINUITY",
            "HIGH",
            needs=["TRAFFIC_DIVERSION"],
        ),
    ),
    C.TRAFFIC_SIGNAL_FAULT: (
        _play(
            "CONTAIN",
            "Inspect the signal and arrange manual traffic control until it is repaired.",
            "An unsignalled junction is a collision risk.",
            "LIFE_SAFETY",
            "HIGH",
        ),
    ),
    # ELECTRICITY
    C.POWER_DISRUPTION: (
        _play(
            "VERIFY",
            "Determine the outage extent and the affected feeder from Electricity records.",
            "Restoration planning needs the cause and the affected area.",
            "PUBLIC_SERVICE_CONTINUITY",
            "HIGH",
            verification="Confirm with network monitoring or on site.",
        ),
        _play(
            "CONTAIN",
            "Plan restoration, giving precedence to supplies that critical facilities or "
            "dependent assets rely on, where Electricity records show them.",
            "Some consumers cannot do without power for long.",
            "CRITICAL_FACILITIES",
            "HIGH",
            needs=["POWER_WORK"],
        ),
    ),
    C.ELECTRICAL_INFRASTRUCTURE_DAMAGE: (
        _play(
            "CONTAIN",
            "Cordon off the damaged equipment and isolate it if exposed conductors are confirmed.",
            "Damaged electrical equipment can electrocute people nearby.",
            "LIFE_SAFETY",
            "IMMEDIATE",
            verification="Isolation is decided by an authorised Electricity engineer on site.",
            needs=["POWER_SHUTDOWN", "ROAD_OCCUPANCY"],
        ),
    ),
    C.ELECTRICAL_MAINTENANCE: (
        _play(
            "VERIFY",
            "Confirm that the maintenance and any shutdown were scheduled and notified.",
            "Unannounced shutdowns affect consumers and dependent assets.",
            "PUBLIC_SERVICE_CONTINUITY",
            "MEDIUM",
            verification="Check the maintenance schedule.",
            needs=["POWER_SHUTDOWN"],
        ),
    ),
    C.STREETLIGHT_FAULT: (
        _play(
            "CONTAIN",
            "Schedule the streetlight repair.",
            "Unlit streets increase accident and safety risks at night.",
            "PUBLIC_SERVICE_CONTINUITY",
            "MEDIUM",
        ),
    ),
    # WASTE MANAGEMENT
    C.WASTE_OVERFLOW: (
        _play(
            "CONTAIN",
            "Schedule clearance of the overflowing waste and check the bin capacity.",
            "Overflowing waste is a health hazard and can block drains.",
            "INCIDENT_CONTAINMENT",
            "HIGH",
            needs=["ROAD_OCCUPANCY"],
        ),
    ),
    C.COLLECTION_DISRUPTION: (
        _play(
            "CONTAIN",
            "Reschedule the missed collection or assign an alternative route.",
            "Missed collections lead to overflow.",
            "PUBLIC_SERVICE_CONTINUITY",
            "MEDIUM",
            needs=["ROAD_OCCUPANCY"],
        ),
    ),
    C.WASTE_FACILITY_ISSUE: (
        _play(
            "VERIFY",
            "Inspect the facility and decide whether incoming waste must be diverted.",
            "A facility problem affects collection across its catchment.",
            "PUBLIC_SERVICE_CONTINUITY",
            "HIGH",
            verification="Facility inspection.",
        ),
    ),
}

# What another department is asked to do when a cascade rule (app.intelligence.cascade.RULES)
# points to it: (kind, action, criterion, priority when supported by real data).
CROSS_DEPARTMENT: dict[str, tuple[str, str, str, str]] = {
    "WATER_TO_ROAD_SURFACE": (
        "COORDINATE",
        "Assess possible road disruption on {assets} and prepare traffic management if "
        "flooding or excavation is confirmed.",
        "PUBLIC_SERVICE_CONTINUITY",
        "HIGH",
    ),
    "WATER_TO_ELECTRICAL_EXPOSURE": (
        "PROTECT",
        "Inspect {assets} for water exposure and make the area electrically safe before "
        "anyone works nearby.",
        "LIFE_SAFETY",
        "IMMEDIATE",
    ),
    "OBSTRUCTION_TO_TRAFFIC": (
        "COORDINATE",
        "Confirm whether {assets} is obstructed and decide on any closure or diversion.",
        "PUBLIC_SERVICE_CONTINUITY",
        "MEDIUM",
    ),
    "ROADWORK_TO_WATER_NETWORK": (
        "PROTECT",
        "Locate and mark {assets} before excavation continues.",
        "CRITICAL_INFRASTRUCTURE",
        "HIGH",
    ),
    "ROADWORK_TO_POWER_CABLES": (
        "PROTECT",
        "Locate and mark {assets} before digging continues.",
        "LIFE_SAFETY",
        "HIGH",
    ),
    "POWER_TO_WATER_EQUIPMENT": (
        "COORDINATE",
        "Check whether {assets} has power or backup supply, and report the supply impact.",
        "CRITICAL_INFRASTRUCTURE",
        "HIGH",
    ),
    "POWER_TO_TRAFFIC_SIGNALS": (
        "COORDINATE",
        "Check the traffic signals on {assets} and arrange manual control if they are dark.",
        "LIFE_SAFETY",
        "HIGH",
    ),
    "WASTE_TO_DRAINAGE": (
        "COORDINATE",
        "Check {assets} for blockage once the waste is cleared.",
        "CRITICAL_INFRASTRUCTURE",
        "MEDIUM",
    ),
}

# A department a planned-work coordination requirement involves.
REQUIREMENT_DEPARTMENT: dict[str, DepartmentCode] = {
    CoordinationRequirement.ROAD_CLOSURE: D.ROADS_TRAFFIC,
    CoordinationRequirement.TRAFFIC_DIVERSION: D.ROADS_TRAFFIC,
    CoordinationRequirement.HEAVY_MACHINERY: D.ROADS_TRAFFIC,
    CoordinationRequirement.POWER_SHUTDOWN: D.ELECTRICITY,
    CoordinationRequirement.WATER_INTERRUPTION: D.WATER,
    CoordinationRequirement.WASTE_COLLECTION_CHANGE: D.WASTE_MANAGEMENT,
}
REQUIREMENT_ACTION: dict[str, tuple[str, str, str]] = {
    CoordinationRequirement.ROAD_CLOSURE: (
        "Prepare a closure and traffic management plan for {roads} during {window}.",
        "PUBLIC_SERVICE_CONTINUITY",
        "MEDIUM",
    ),
    CoordinationRequirement.TRAFFIC_DIVERSION: (
        "Prepare the traffic diversion for {roads} during {window}.",
        "PUBLIC_SERVICE_CONTINUITY",
        "MEDIUM",
    ),
    CoordinationRequirement.HEAVY_MACHINERY: (
        "Confirm the access route and any load restrictions for heavy machinery on {roads}.",
        "PUBLIC_SERVICE_CONTINUITY",
        "LOW",
    ),
    CoordinationRequirement.POWER_SHUTDOWN: (
        "Confirm the shutdown window ({window}) and identify affected consumers from "
        "Electricity records.",
        "CRITICAL_INFRASTRUCTURE",
        "MEDIUM",
    ),
    CoordinationRequirement.WATER_INTERRUPTION: (
        "Identify the affected supply zone and issue advance notice of the interruption "
        "({window}).",
        "PUBLIC_SERVICE_CONTINUITY",
        "MEDIUM",
    ),
    CoordinationRequirement.WASTE_COLLECTION_CHANGE: (
        "Reroute or reschedule collection around the work site during {window}.",
        "PUBLIC_SERVICE_CONTINUITY",
        "LOW",
    ),
}
DISRUPTIVE_REQUIREMENTS = {
    CoordinationRequirement.ROAD_CLOSURE,
    CoordinationRequirement.TRAFFIC_DIVERSION,
    CoordinationRequirement.POWER_SHUTDOWN,
    CoordinationRequirement.WATER_INTERRUPTION,
}
BURIED = {A.WATER_PIPELINE, A.DRAINAGE, A.ELECTRICITY_LINE}
EXCAVATION_WORDS = ("excavat", "trench", "dig", "pipe", "cable", "laying", "road cutting", "boring")
SURFACE_WORDS = ("resurfac", "paving", "asphalt", "relay", "carpet", "tarring", "milling")
CRITICAL_PLACES = {PlaceCategory.HOSPITAL}
SENSITIVE_PLACES = {PlaceCategory.SCHOOL, PlaceCategory.COLLEGE, PlaceCategory.PUBLIC_FACILITY}
PRIORITY_ORDER = ["IMMEDIATE", "HIGH", "MEDIUM", "LOW"]


def mentions(text: str, words: Iterable[str]) -> list[str]:
    return [w for w in words if re.search(rf"\b{re.escape(w)}", text, re.IGNORECASE)]


def department_name(code: str) -> str:
    return DEPARTMENT_NAMES.get(code, code) if code != CENTRAL else "Central coordination"


def _join(names: list[str], limit: int = 3) -> str:
    unique = list(dict.fromkeys(names))
    shown = ", ".join(unique[:limit])
    return shown + (f" and {len(unique) - limit} more" if len(unique) > limit else "")


def _weak(status: str | None) -> bool:
    return status is None or status in WEAK_DATA


# ------------------------------------------------------------------------------ the builder


@dataclass(slots=True)
class Builder:
    """Accumulates one decision's impacts, evidence, actions and conflicts."""

    impacts: list[dict[str, Any]] = field(default_factory=list)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    actions: list[dict[str, Any]] = field(default_factory=list)
    conflicts: list[dict[str, Any]] = field(default_factory=list)
    missing: list[dict[str, Any]] = field(default_factory=list)

    def impact(self, **item: Any) -> dict[str, Any]:
        item.setdefault("impact_id", f"I{len(self.impacts) + 1:03d}")
        for key in (
            "entity_reference",
            "entity_name",
            "entity_category",
            "data_source",
            "reliability_status",
            "distance_meters",
            "department",
        ):
            item.setdefault(key, None)
        item.setdefault("simulated", False)
        self.impacts.append(item)
        return item

    def add_evidence(
        self,
        type_: str,
        detail: str,
        *,
        source: str | None = None,
        reliability: str | None = None,
        simulated: bool = False,
    ) -> str:
        evidence_id = f"E{len(self.evidence) + 1:02d}"
        self.evidence.append(
            {
                "evidence_id": evidence_id,
                "type": type_,
                "source": source,
                "detail": detail,
                "reliability_status": reliability,
                "simulated": simulated,
            }
        )
        return evidence_id

    def action(
        self,
        department: str,
        kind: str,
        action: str,
        reason: str,
        *,
        criterion: str,
        priority: str,
        evidence: list[str],
        refs: list[str],
        verification: str | None,
        needs: Iterable[str] = (),
    ) -> dict[str, Any]:
        item = {
            "action_id": f"A{len(self.actions) + 1:02d}",
            "department": department,
            "kind": kind,
            "action": action,
            "reason": reason,
            "priority": priority,
            "priority_rule": criterion,
            "supporting_evidence": evidence,
            "evidence_refs": refs,
            "verification_required": verification is not None,
            "verification_requirement": verification,
            "depends_on": [],
            "needs": set(needs),
        }
        self.actions.append(item)
        return item

    def missing_item(self, item: str, kind: str, source: str = "RULE") -> None:
        if all(m["item"] != item for m in self.missing):
            self.missing.append({"item": item, "kind": kind, "source": source})

    def conflict(
        self,
        rule_id: str,
        *,
        departments: list[str],
        actions: list[dict[str, Any]],
        refs: list[str],
        description: str,
        reason: str,
        options: list[dict[str, Any]],
        emergency: bool = False,
    ) -> dict[str, Any]:
        best, explanation = choose_option(options)
        touches_review = any(set(option["compromises"]) & REVIEW_CRITERIA for option in options)
        item = {
            "conflict_id": f"C{len(self.conflicts) + 1:02d}",
            "rule_id": rule_id,
            "departments": list(dict.fromkeys(departments)),
            "action_ids": [a["action_id"] for a in actions],
            "related_refs": refs,
            "description": description,
            "reason": reason,
            "options": options,
            "recommended_option_id": best["option_id"],
            "resolution_explanation": explanation,
            "requires_human_review": touches_review or emergency,
        }
        self.conflicts.append(item)
        return best


def _option(option_id: str, description: str, protects: list[str], compromises: list[str]) -> dict:
    return {
        "option_id": option_id,
        "description": description,
        "protects": protects,
        "compromises": compromises,
    }


# ---------------------------------------------------------------- shared output assembly


def involvement(
    primary: str, impacts: list[dict[str, Any]], *, primary_reason: str
) -> list[dict[str, Any]]:
    """PRIMARY first, then COORDINATING, then VERIFY_ONLY departments (see module docs)."""
    result: dict[str, dict[str, Any]] = {
        primary: {
            "department": primary,
            "role": "PRIMARY",
            "strongest_impact": None,
            "reason": primary_reason,
            "impact_ids": [],
        }
    }
    order = [ImpactStatus.CONFIRMED, ImpactStatus.POTENTIAL, ImpactStatus.UNVERIFIED]
    for impact in impacts:
        code, status = impact["department"], impact["status"]
        if code is None or status == ImpactStatus.UNKNOWN:
            continue
        # Proximity alone never involves another department.
        if impact["source"] == "GIS" and status != ImpactStatus.CONFIRMED and code != primary:
            continue
        entry = result.setdefault(
            code,
            {
                "department": code,
                "role": "VERIFY_ONLY",
                "strongest_impact": status,
                "reason": "",
                "impact_ids": [],
            },
        )
        entry["impact_ids"].append(impact["impact_id"])
        if entry["role"] == "PRIMARY":
            continue
        if order.index(status) < order.index(entry["strongest_impact"]):
            entry["strongest_impact"] = status
    for code, entry in result.items():
        if code == primary:
            continue
        strongest = entry["strongest_impact"]
        if strongest in (ImpactStatus.CONFIRMED, ImpactStatus.POTENTIAL):
            entry["role"] = "COORDINATING"
            entry["reason"] = (
                f"{strongest} impact backed by real data ({len(entry['impact_ids'])} item(s))."
            )
        else:
            entry["reason"] = (
                "Only simulated, assumed, outdated or unknown-quality data suggests an impact: "
                "asked to confirm the data, not to act."
            )
    rank = {"PRIMARY": 0, "COORDINATING": 1, "VERIFY_ONLY": 2}
    return sorted(result.values(), key=lambda e: (rank[e["role"]], e["department"]))


def data_reliability(
    subject_reliability: str | None,
    records: list[tuple[str, str | None, bool]],
    *,
    location_available: bool,
) -> dict[str, Any]:
    """`records`: (reference, reliability status, simulated) of every record used."""
    by_status = Counter(status or "UNKNOWN" for _, status, _ in records)
    simulated = sorted({ref for ref, _, sim in records if sim})
    verified = by_status.get(ReliabilityStatus.VERIFIED, 0)
    notes = [
        "Reliability is a category with stated reasons, not a measured accuracy.",
        "Nearby means within the search radius; it is not evidence of a connection.",
    ]
    if simulated:
        notes.append(
            f"{len(simulated)} record(s) are SIMULATED sample data: not real infrastructure, "
            "never treated as verified."
        )
    if not location_available or not records:
        overall = "INSUFFICIENT_DATA"
        explanation = (
            "No GPS location: nothing could be measured nearby."
            if not location_available
            else "No infrastructure records were found nearby to assess."
        )
    elif len(simulated) == len(records):
        overall = "SIMULATED_DATA"
        explanation = "Every infrastructure record used is SIMULATED sample data."
    elif simulated:
        overall = "MIXED"
        explanation = "Real and SIMULATED records are mixed; simulated ones count for nothing."
    elif verified == len(records) and subject_reliability == ReliabilityStatus.VERIFIED:
        overall = "VERIFIED_DATA"
        explanation = "The subject and every record used are verified."
    else:
        overall = "UNVERIFIED_DATA"
        explanation = "Real records, but not all verified on site."
    return {
        "overall": overall,
        "subject_reliability": subject_reliability,
        "records_by_reliability": dict(sorted(by_status.items())),
        "simulated_records": simulated,
        "verified_records": verified,
        "explanation": explanation,
        "notes": notes,
    }


def dataset_gaps(builder: Builder, coverage: dict[str, dict[str, int]]) -> None:
    """Departments with no real (non-simulated) infrastructure records visible at all."""
    for code in D:
        sources = coverage.get(code.value, {})
        real = sum(n for source, n in sources.items() if source != "SIMULATED")
        if real:
            continue
        what = "only SIMULATED sample records" if sources else "no records"
        builder.missing_item(
            f"{DEPARTMENT_NAMES[code]} infrastructure dataset: {what} are loaded, so its "
            "assets cannot be checked against real data.",
            "DATASET",
        )


def _finish_actions(builder: Builder) -> list[dict[str, Any]]:
    """Stable order: priority, then creation order; drop internal fields."""
    ordered = sorted(
        builder.actions,
        key=lambda a: (PRIORITY_ORDER.index(a["priority"]), int(a["action_id"][1:])),
    )
    return [{k: v for k, v in a.items() if k != "needs"} for a in ordered]


def _summary(
    *,
    subject: str,
    primary: str,
    involved: list[dict[str, Any]],
    actions: list[dict[str, Any]],
    conflicts: list[dict[str, Any]],
    risk: str,
    confidence: str,
    preflight: bool,
) -> str:
    coordinating = [
        department_name(d["department"]) for d in involved if d["role"] == "COORDINATING"
    ]
    verify = [department_name(d["department"]) for d in involved if d["role"] == "VERIFY_ONLY"]
    immediate = sum(a["priority"] == "IMMEDIATE" for a in actions)
    parts = [f"{department_name(primary)} leads {subject}."]
    parts.append(
        f"Coordinate with {', '.join(coordinating)}."
        if coordinating
        else "No other department is supported by the evidence as affected."
    )
    if verify:
        parts.append(f"Ask {', '.join(verify)} to confirm unverified or simulated data.")
    parts.append(
        f"{len(actions)} recommended action(s), {immediate} immediate; "
        f"{len(conflicts)} conflict(s) resolved by the priority rules."
    )
    parts.append(f"Risk {risk}, confidence {confidence}.")
    parts.append(
        "Preflight only: the work is neither approved nor rejected."
        if preflight
        else "Recommendations only: nothing has been executed."
    )
    return " ".join(parts)


def _review_reasons(
    *,
    immediate: bool,
    conflicts: list[dict[str, Any]],
    reliability: dict[str, Any],
    confidence: str,
    risk_reasons: list[str],
) -> list[str]:
    reasons = ["Every agent decision is a recommendation: an administrator must review it."]
    reasons += risk_reasons
    if immediate:
        reasons.append("Emergency indicators or critical risk: review immediately.")
    flagged = [c["conflict_id"] for c in conflicts if c["requires_human_review"]]
    if flagged:
        reasons.append(
            f"Conflicts {', '.join(flagged)} involve life safety or critical facilities."
        )
    if reliability["simulated_records"]:
        reasons.append("Part of the evidence is SIMULATED sample data.")
    if confidence in (ConfidenceLevel.LOW, ConfidenceLevel.INSUFFICIENT_DATA):
        reasons.append(f"Confidence is {confidence}: verify before acting.")
    return reasons


def _status_lists(impacts: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    return {
        "identified_impacts": impacts,
        "confirmed_impacts": [i for i in impacts if i["status"] == ImpactStatus.CONFIRMED],
        "potential_impacts": [i for i in impacts if i["status"] == ImpactStatus.POTENTIAL],
        "unverified_impacts": [i for i in impacts if i["status"] == ImpactStatus.UNVERIFIED],
        "unknown_impacts": [i for i in impacts if i["status"] == ImpactStatus.UNKNOWN],
    }


# ======================================================================= INCIDENT RESPONSE


@dataclass(slots=True)
class IncidentContext:
    analysis: dict[str, Any]  # stored AnalysisResult (JSON) from the incident intelligence
    activities: list[dict[str, Any]]  # overlapping planned works / other active incidents
    coverage: dict[str, dict[str, int]]  # visible assets: department -> data source -> count
    access_limited: bool  # the caller does not see the whole city


def _analysis_impacts(builder: Builder, analysis: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Carry the analysis's impacts over (same IDs), with their entity data flattened."""
    by_id: dict[str, dict[str, Any]] = {}
    for key in ("confirmed_impacts", "potential_impacts", "unverified_impacts", "unknown_impacts"):
        for raw in analysis[key]:
            entity = raw.get("entity") or {}
            by_id[raw["impact_id"]] = {**raw, "_entity": entity}
    for impact_id in sorted(by_id):
        raw = by_id[impact_id]
        entity = raw["_entity"]
        builder.impact(
            impact_id=impact_id,
            status=raw["status"],
            source=raw["source"],
            department=raw["department"],
            description=raw["explanation"],
            entity_reference=entity.get("reference"),
            entity_name=entity.get("name"),
            entity_category=entity.get("category"),
            data_source=entity.get("data_source"),
            reliability_status=entity.get("reliability_status"),
            simulated=bool(entity.get("simulated")),
            distance_meters=raw.get("distance_meters"),
            evidence=list(raw["evidence"]),
            rule_id=raw.get("rule_id"),
        )
    return by_id


def build_incident_decision(ctx: IncidentContext) -> dict[str, Any]:
    analysis = ctx.analysis
    report = analysis["sources_used"]["report"]
    reliability = analysis["sources_used"]["incident_reliability"]
    primary = analysis["primary_department"]
    category = analysis["detected_category"]
    risk = analysis["risk"]
    emergency = bool(risk["emergency_indicators"]) or report["severity"] == Severity.CRITICAL
    b = Builder()

    raw = _analysis_impacts(b, analysis)
    impacts = b.impacts
    places = [i for i in impacts if i["source"] == "GIS" and i["entity_category"] in PlaceCategory]
    report_evidence = b.add_evidence(
        "INCIDENT_REPORT",
        f"{report['incident_number']}: {report['title']}. Severity {report['severity']}"
        + (f", situation {report['situation']}" if report["situation"] else "")
        + f". Reliability {reliability['status']} ({'; '.join(reliability['reasons'])}).",
        source="FIELD_REPORT",
        reliability=reliability["status"],
    )
    for item in analysis["evidence"]:
        if item["type"] in ("INCIDENT_REPORT",):
            continue
        b.add_evidence(item["type"], item["detail"], source=item["source"])

    # 1. Escalation.
    if analysis["requires_immediate_human_review"]:
        b.action(
            CENTRAL,
            "ESCALATE",
            "Escalate to the duty officer for immediate human review.",
            risk["explanation"],
            criterion="LIFE_SAFETY",
            priority="IMMEDIATE",
            evidence=[p["detail"] for p in risk["breakdown"]] + risk["floors_applied"],
            refs=[report_evidence],
            verification=None,
        )

    # 2. Field verification by the primary department.
    unknown_checks = [i["description"] for i in impacts if i["status"] == ImpactStatus.UNKNOWN]
    verify = None
    if reliability["status"] != ReliabilityStatus.VERIFIED:
        checks = "; ".join(
            dict.fromkeys(
                raw[i["impact_id"]]["verification_action"] or i["description"]
                for i in impacts
                if i["status"] == ImpactStatus.UNKNOWN
            )
        )
        verify = b.action(
            primary,
            "VERIFY",
            f"Send a {department_name(primary)} field team to verify the incident on site "
            "(location, extent, cause, photos).",
            f"The report is {reliability['status']}: every other step depends on it.",
            criterion="LIFE_SAFETY" if emergency else "INCIDENT_CONTAINMENT",
            priority="IMMEDIATE"
            if risk["level"] in (RiskLevel.HIGH, RiskLevel.CRITICAL)
            else "HIGH",
            evidence=list(reliability["reasons"]),
            refs=[report_evidence],
            verification="On-site confirmation by the department."
            + (f" While there, also check: {checks}" if unknown_checks else ""),
        )

    # 3. The primary department's own playbook.
    playbook: tuple[Play, ...] = ()
    if category in IncidentCategory.__members__:
        playbook = DEPARTMENT_PLAYBOOKS.get(IncidentCategory(category), ())
    own_actions = []
    for play in playbook:
        own_actions.append(
            b.action(
                primary,
                play.kind,
                play.action,
                play.reason,
                criterion=play.criterion,
                priority=play.priority,
                evidence=[f"Category {category} ({analysis['category_source']})."],
                refs=[report_evidence],
                verification=play.verification,
                needs=play.needs,
            )
        )
    if verify is not None:
        for item in own_actions:
            item["depends_on"].append(verify["action_id"])
    if category == "UNKNOWN":
        b.action(
            CENTRAL,
            "VERIFY",
            "Classify the incident: neither its type nor its text matches a known category.",
            "Without a category no department playbook applies.",
            criterion="INCIDENT_CONTAINMENT",
            priority="HIGH",
            evidence=[analysis["classification"]["explanation"]],
            refs=[report_evidence],
            verification=None,
        )

    # 4. Other departments, from the cascade rules and declared dependencies.
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for impact in impacts:
        if impact["department"] in (None, primary) or impact["status"] == ImpactStatus.UNKNOWN:
            continue
        if impact["source"] == "RULE":
            groups.setdefault((impact["department"], impact["rule_id"]), []).append(impact)
        elif impact["source"] == "DEPENDENCY_CONFIG":
            groups.setdefault((impact["department"], "DEPENDENCY"), []).append(impact)
    cross: dict[str, dict[str, Any]] = {}
    for (department, rule_id), items in sorted(groups.items()):
        real = [i for i in items if i["status"] in (ImpactStatus.CONFIRMED, ImpactStatus.POTENTIAL)]
        weak = [i for i in items if i not in real]
        names = [i["entity_name"] or i["entity_reference"] or "the asset" for i in items]
        refs = [i["impact_id"] for i in items]
        evidence = [e for i in items for e in i["evidence"]]
        if rule_id == "DEPENDENCY":
            template = (
                "COORDINATE",
                "Check whether {assets} is still operating normally (it depends on "
                "infrastructure near the incident).",
                "CRITICAL_INFRASTRUCTURE",
                "HIGH",
            )
        else:
            template = CROSS_DEPARTMENT.get(
                rule_id,
                (
                    "COORDINATE",
                    "Assess the possible impact on {assets}.",
                    "INCIDENT_CONTAINMENT",
                    "MEDIUM",
                ),
            )
        kind, text, criterion, priority = template
        if real:
            action = b.action(
                department,
                kind,
                text.format(assets=_join(names)),
                "; ".join(dict.fromkeys(i["description"] for i in real)),
                criterion=criterion,
                priority=priority,
                evidence=evidence,
                refs=refs,
                verification="Assessment by the department; the impact is possible, not "
                "established."
                if all(i["status"] != ImpactStatus.CONFIRMED for i in real)
                else None,
            )
        else:
            action = b.action(
                department,
                "VERIFY",
                f"Confirm whether {_join(names)} exists as recorded and whether it is "
                "affected (the data behind this is not reliable).",
                "Only simulated, assumed or outdated data links it to the incident: "
                + "; ".join(dict.fromkeys(i["description"] for i in weak)),
                criterion="CRITICAL_INFRASTRUCTURE"
                if criterion != "LIFE_SAFETY"
                else "LIFE_SAFETY",
                priority="MEDIUM" if criterion == "LIFE_SAFETY" else "LOW",
                evidence=evidence,
                refs=refs,
                verification="Check against official department records or on site.",
            )
        cross[f"{department}:{rule_id}"] = action

    # 5. Important public places near the incident.
    if places:
        hospitals = [p for p in places if p["entity_category"] in CRITICAL_PLACES]
        b.action(
            CENTRAL,
            "PROTECT",
            f"Review access to and services of nearby public facilities: "
            f"{_join([p['entity_name'] for p in places], 4)}.",
            "Facilities near the incident may lose access or services (proximity only).",
            criterion="CRITICAL_FACILITIES",
            priority="HIGH" if hospitals else "MEDIUM",
            evidence=[e for p in places for e in p["evidence"]],
            refs=[p["impact_id"] for p in places],
            verification="Confirm on site whether access is actually affected.",
        )

    # 6. Overlapping activities (planned works nearby, other active incidents).
    for activity in ctx.activities:
        impact = b.impact(
            status=ImpactStatus.UNVERIFIED
            if _weak(activity["reliability_status"])
            else ImpactStatus.POTENTIAL,
            source="SCHEDULE",
            department=activity["department"],
            description=f"{activity['entity_type'].replace('_', ' ').title()} "
            f"{activity['reference']} ({activity['title']}) is {activity['distance_meters']:.0f} m "
            f"away and active ({activity['status']}).",
            entity_reference=activity["reference"],
            entity_name=activity["title"],
            data_source="DEPARTMENT_SUBMISSION"
            if activity["entity_type"] == "PLANNED_WORK"
            else "FIELD_REPORT",
            reliability_status=activity["reliability_status"],
            distance_meters=activity["distance_meters"],
            evidence=[
                f"Within {activity['distance_meters']:.0f} m"
                + (
                    f", scheduled {activity['planned_start']:%Y-%m-%d} to "
                    f"{activity['planned_end']:%Y-%m-%d}."
                    if activity["planned_start"]
                    else "."
                )
            ],
        )
        if activity["entity_type"] != "PLANNED_WORK":
            b.action(
                CENTRAL,
                "COORDINATE",
                f"Check whether incident {activity['reference']} ({activity['title']}) is "
                "related; handle them together if so.",
                "Two active incidents close together may share a cause.",
                criterion="INCIDENT_CONTAINMENT",
                priority="MEDIUM",
                evidence=impact["evidence"],
                refs=[impact["impact_id"]],
                verification="Compare both reports on site.",
            )
            continue
        hold = b.action(
            activity["department"],
            "SCHEDULE",
            f"Review planned work {activity['reference']} ({activity['title']}) against this "
            "incident: hold or re-sequence it until the incident is assessed.",
            "Planned work in the same place could worsen the incident or be undone by the repair.",
            criterion="INCIDENT_CONTAINMENT",
            priority="HIGH" if emergency else "MEDIUM",
            evidence=impact["evidence"],
            refs=[impact["impact_id"]],
            verification="Confirm the work's actual schedule and site with the department.",
        )
        best = b.conflict(
            "PLANNED_WORK_OVERLAPS_INCIDENT",
            departments=[primary, activity["department"]],
            actions=[a for a in [verify, *own_actions, hold] if a],
            refs=[impact["impact_id"]],
            description=f"Planned work {activity['reference']} overlaps the incident site "
            "in space and time.",
            reason="The incident response and the planned work would occupy the same area; "
            "doing both unchanged risks rework and extra disruption.",
            options=[
                _option(
                    "O1",
                    "Hold or re-sequence the planned work until the incident is handled.",
                    ["INCIDENT_CONTAINMENT", "LIFE_SAFETY"],
                    ["SCHEDULE_CONVENIENCE"],
                ),
                _option(
                    "O2",
                    "Continue the planned work as scheduled alongside the response.",
                    ["SCHEDULE_CONVENIENCE"],
                    ["INCIDENT_CONTAINMENT", *(["LIFE_SAFETY"] if emergency else [])],
                ),
            ],
            emergency=emergency,
        )
        if best["option_id"] == "O1" and verify:
            hold["depends_on"].append(verify["action_id"])

    # 7. Conflicts between this incident's own departmental needs.
    _incident_conflicts(b, primary, own_actions, cross, places, impacts, emergency, verify)

    # 8. Missing information.
    for item in analysis["missing_information"]:
        text = item["item"]
        kind = (
            "DATASET"
            if "Official records" in text or "Mapped infrastructure" in text
            else "ACCESS"
            if "outside your access" in text
            else "VERIFICATION"
            if "verification" in text.lower()
            else "REPORT"
        )
        b.missing_item(text, kind, item["source"])
    dataset_gaps(b, ctx.coverage)
    if ctx.access_limited:
        b.missing_item(
            "Other departments' restricted records and planned works are outside your access; "
            "a central administrator's decision covers the whole city.",
            "ACCESS",
        )

    actions = _finish_actions(b)
    involved = involvement(
        primary,
        b.impacts,
        primary_reason=f"Owns category {category}"
        if category != "UNKNOWN"
        else "The incident was reported to this department (category unknown).",
    )
    records = [
        (i["entity_reference"] or i["impact_id"], i["reliability_status"], i["simulated"])
        for i in b.impacts
        if i["entity_reference"] and i["source"] in ("GIS", "DEPENDENCY_CONFIG", "SCHEDULE")
    ]
    reliability_out = data_reliability(
        reliability["status"], records, location_available=report["gps_available"]
    )
    immediate = bool(analysis["requires_immediate_human_review"])
    subject = f"the response to {category.replace('_', ' ').lower()} {report['incident_number']}"
    confidence = analysis["confidence_level"]
    return {
        "primary_department": primary,
        "involved_departments": involved,
        "incident_understanding": {
            "subject_type": "INCIDENT",
            "reference": report["incident_number"],
            "title": report["title"],
            "category": category,
            "category_source": analysis["category_source"],
            "reported_department": report["department"],
            "severity": report["severity"],
            "situation": report["situation"],
            "location_available": report["gps_available"],
            "location_description": report["location_description"],
            "problem_statement": f"{report['title']} reported to "
            f"{department_name(report['department'])}, classified {category} "
            f"({analysis['category_source'].lower().replace('_', ' ')}), severity "
            f"{report['severity']}.",
        },
        **_status_lists(b.impacts),
        "recommended_actions": actions,
        "action_reasons": [{"action_id": a["action_id"], "reason": a["reason"]} for a in actions],
        "supporting_evidence": b.evidence,
        "data_reliability": reliability_out,
        "conflicts": b.conflicts,
        "priority_rules": priority_rules(),
        "risk_level": analysis["risk_level"],
        "risk_explanation": risk["explanation"],
        "confidence_level": confidence,
        "confidence_explanation": f"Confidence {confidence} (heuristic score "
        f"{analysis['heuristic_confidence_score']}, not a probability). "
        + " ".join(analysis["confidence"]["reasons"]),
        "missing_information": b.missing,
        "immediate_review_required": immediate,
        "human_review_reasons": _review_reasons(
            immediate=immediate,
            conflicts=b.conflicts,
            reliability=reliability_out,
            confidence=confidence,
            risk_reasons=[],
        ),
        "summary": _summary(
            subject=subject,
            primary=primary,
            involved=involved,
            actions=actions,
            conflicts=b.conflicts,
            risk=analysis["risk_level"],
            confidence=confidence,
            preflight=False,
        ),
        "overlapping_activities": ctx.activities,
    }


def _incident_conflicts(
    b: Builder,
    primary: str,
    own: list[dict[str, Any]],
    cross: dict[str, dict[str, Any]],
    places: list[dict[str, Any]],
    impacts: list[dict[str, Any]],
    emergency: bool,
    verify: dict[str, Any] | None,
) -> None:
    needs = set().union(*(a["needs"] for a in own)) if own else set()
    work = [a for a in own if a["kind"] == "CONTAIN"]

    # Repair work vs electrical safety.
    electrical = next(
        (a for key, a in cross.items() if key.endswith("WATER_TO_ELECTRICAL_EXPOSURE")), None
    )
    if electrical is not None and work:
        best = b.conflict(
            "REPAIR_VS_ELECTRICAL_SAFETY",
            departments=[primary, electrical["department"]],
            actions=[*work, electrical],
            refs=electrical["evidence_refs"],
            description=f"{department_name(primary)} wants to start repairs; electrical "
            "equipment near the site may be exposed to water.",
            reason="Crews working in water next to live equipment risk electrocution, while "
            "waiting lets the leak continue.",
            options=[
                _option(
                    "O1",
                    "Electricity inspects and makes the area safe first; the repair starts "
                    "after clearance.",
                    ["LIFE_SAFETY"],
                    ["INCIDENT_CONTAINMENT"],
                ),
                _option(
                    "O2",
                    "Start the repair immediately while Electricity inspects in parallel.",
                    ["INCIDENT_CONTAINMENT"],
                    ["LIFE_SAFETY"],
                ),
            ],
            emergency=emergency,
        )
        if best["option_id"] == "O1":
            for item in work:
                item["depends_on"].append(electrical["action_id"])
            if verify is not None and electrical["priority"] != "IMMEDIATE":
                electrical["priority"] = "HIGH"

    # Occupying or closing a road vs traffic and facility access.
    roads = [
        i
        for i in impacts
        if i["entity_category"] == A.ROAD
        and i["source"] in ("GIS", "RULE")
        and i["status"] != ImpactStatus.UNKNOWN
    ]
    road_needs = needs & {"ROAD_CLOSURE", "ROAD_OCCUPANCY", "EXCAVATION"}
    if road_needs and roads:
        hospitals = [p for p in places if p["entity_category"] in CRITICAL_PLACES]
        road_names = _join([r["entity_name"] or r["entity_reference"] for r in roads])
        roads_action = next(
            (
                a
                for a in b.actions
                if a["department"] == D.ROADS_TRAFFIC and a["kind"] != "SCHEDULE"
            ),
            None,
        )
        if roads_action is None:
            roads_action = b.action(
                D.ROADS_TRAFFIC,
                "COORDINATE",
                f"Plan traffic management on {road_names} for the "
                f"{department_name(primary)} works.",
                f"The response needs road space ({', '.join(sorted(road_needs)).lower()}).",
                criterion="PUBLIC_SERVICE_CONTINUITY",
                priority="MEDIUM",
                evidence=[e for r in roads for e in r["evidence"]][:6],
                refs=[r["impact_id"] for r in roads],
                verification="Confirm the work zone on site.",
            )
        full_closure_compromises = ["PUBLIC_SERVICE_CONTINUITY"]
        if hospitals:
            full_closure_compromises.insert(0, "CRITICAL_FACILITIES")
        partial_compromises = ["SCHEDULE_CONVENIENCE"]
        if emergency:
            partial_compromises.insert(0, "LIFE_SAFETY")
        b.conflict(
            "WORK_ZONE_VS_TRAFFIC",
            departments=[primary, D.ROADS_TRAFFIC],
            actions=[*work, roads_action],
            refs=[r["impact_id"] for r in roads] + [p["impact_id"] for p in hospitals],
            description=f"The {department_name(primary)} response needs road space on "
            f"{road_names}; Roads & Traffic needs to keep traffic"
            + (" and hospital access" if hospitals else "")
            + " moving.",
            reason="A full closure speeds the work but blocks traffic"
            + (f" near {_join([h['entity_name'] for h in hospitals])}" if hospitals else "")
            + "; a partial closure keeps a lane open but slows the work.",
            options=[
                _option(
                    "O1",
                    "Partial (lane) closure with traffic management and emergency access kept "
                    "open.",
                    ["PUBLIC_SERVICE_CONTINUITY", "CRITICAL_FACILITIES"],
                    partial_compromises,
                ),
                _option(
                    "O2",
                    "Full closure of the affected section with a signed diversion.",
                    ["INCIDENT_CONTAINMENT", *(["LIFE_SAFETY"] if emergency else [])],
                    full_closure_compromises,
                ),
            ],
            emergency=emergency,
        )

    # Power restoration order vs dependent assets.
    dependent = [a for key, a in cross.items() if key.endswith("POWER_TO_WATER_EQUIPMENT")]
    dependent += [a for key, a in cross.items() if key.endswith(":DEPENDENCY")]
    if primary == D.ELECTRICITY and dependent and work:
        b.conflict(
            "RESTORATION_ORDER_VS_DEPENDENTS",
            departments=[primary, *(a["department"] for a in dependent)],
            actions=[*work, *dependent],
            refs=[r for a in dependent for r in a["evidence_refs"]],
            description="Power restoration order affects assets of other departments that "
            "rely on the supply.",
            reason="Restoring in the standard order may leave dependent assets without power "
            "longer; prioritising them delays other consumers.",
            options=[
                _option(
                    "O1",
                    "Confirm backup power at the dependent assets first, and prioritise "
                    "restoring their supply if they have none.",
                    ["CRITICAL_INFRASTRUCTURE"],
                    ["PUBLIC_SERVICE_CONTINUITY"],
                ),
                _option(
                    "O2",
                    "Restore in the standard network order.",
                    ["PUBLIC_SERVICE_CONTINUITY"],
                    ["CRITICAL_INFRASTRUCTURE"],
                ),
            ],
            emergency=emergency,
        )


# ================================================================== PLANNED-WORK PREFLIGHT


@dataclass(slots=True)
class WorkContext:
    work: dict[str, Any]  # shared-state record + description, requirements, location text
    nearby_assets: list[dict[str, Any]]  # shared-state asset records + distance_meters
    dependents: list[dict[str, Any]]  # {"entity": record, "via": record, "basis", "explanation"}
    places: list[dict[str, Any]]  # place records + distance_meters
    activities: list[dict[str, Any]]  # overlapping planned works and active incidents
    coverage: dict[str, dict[str, int]]
    access_limited: bool
    radius_m: float
    now: datetime


def _window(work: dict[str, Any]) -> str:
    return f"{work['planned_start']:%Y-%m-%d %H:%M} to {work['planned_end']:%Y-%m-%d %H:%M} UTC"


def _risk_points(points: list[dict[str, Any]]) -> tuple[str, int]:
    total = sum(p["points"] for p in points)
    level = (
        RiskLevel.CRITICAL
        if total >= 8
        else RiskLevel.HIGH
        if total >= 5
        else RiskLevel.MEDIUM
        if total >= 3
        else RiskLevel.LOW
    )
    return level, total


def build_planned_work_decision(ctx: WorkContext) -> dict[str, Any]:
    work = ctx.work
    primary = work["department"]["code"]
    requirements = [str(r) for r in work["coordination_requirements"]]
    text = " ".join(filter(None, [work["name"], work["description"], str(work["category"])]))
    excavation = mentions(text.replace("_", " "), EXCAVATION_WORDS)
    surface = mentions(text.replace("_", " "), SURFACE_WORDS)
    location = work["location"] is not None
    window = _window(work)
    b = Builder()

    work_evidence = b.add_evidence(
        "PLANNED_WORK",
        f"{work['reference']}: {work['name']} ({work['category']}), {window}, status "
        f"{work['status']}. Requirements: {', '.join(requirements) or 'none stated'}.",
        source="DEPARTMENT_SUBMISSION",
        reliability=work["reliability"]["status"],
    )

    # Impacts: nearby infrastructure (proximity only), dependents, places, requirements.
    roads: list[dict[str, Any]] = []
    buried_other: list[dict[str, Any]] = []
    for asset in ctx.nearby_assets:
        status = asset["reliability"]["status"]
        impact = b.impact(
            status=ImpactStatus.UNVERIFIED if _weak(status) else ImpactStatus.POTENTIAL,
            source="GIS",
            department=asset["department"]["code"],
            description=f"{asset['name']} ({asset['category']}) is about "
            f"{asset['distance_meters']:.0f} m from the work (proximity only).",
            entity_reference=asset["reference"],
            entity_name=asset["name"],
            entity_category=asset["category"],
            data_source=asset["data_source"],
            reliability_status=status,
            simulated=asset["reliability"]["simulated"],
            distance_meters=asset["distance_meters"],
            evidence=[
                f"Measured by PostGIS: {asset['distance_meters']:.0f} m (search radius "
                f"{ctx.radius_m:g} m). Proximity is not a connection."
            ]
            + (
                ["SIMULATED sample asset: not real infrastructure."]
                if asset["reliability"]["simulated"]
                else []
            ),
        )
        if asset["category"] == A.ROAD:
            roads.append(impact)
        if asset["category"] in BURIED and asset["department"]["code"] != primary:
            buried_other.append(impact)
    for chain in ctx.dependents:
        target, via = chain["entity"], chain["via"]
        weak = chain["basis"] != "CONFIRMED" or _weak(target["reliability"]["status"])
        b.impact(
            status=ImpactStatus.UNVERIFIED if weak else ImpactStatus.POTENTIAL,
            source="DEPENDENCY_CONFIG",
            department=target["department"]["code"],
            description=f"{target['name']} depends on {via['name']}, which is near the work "
            f"(basis {chain['basis']}).",
            entity_reference=target["reference"],
            entity_name=target["name"],
            entity_category=target["category"],
            data_source=target["data_source"],
            reliability_status=target["reliability"]["status"],
            simulated=target["reliability"]["simulated"],
            evidence=[chain["explanation"]],
        )
    place_impacts = []
    for place in ctx.places:
        place_impacts.append(
            b.impact(
                status=ImpactStatus.POTENTIAL,
                source="GIS",
                department=None,
                description=f"{place['name']} ({place['category']}) is about "
                f"{place['distance_meters']:.0f} m from the work.",
                entity_reference=place["reference"],
                entity_name=place["name"],
                entity_category=place["category"],
                data_source=place["data_source"],
                reliability_status=place["reliability"]["status"],
                distance_meters=place["distance_meters"],
                evidence=[f"Measured by PostGIS: {place['distance_meters']:.0f} m."],
            )
        )
    requirement_impacts: dict[str, dict[str, Any]] = {}
    for requirement in requirements:
        department = REQUIREMENT_DEPARTMENT.get(requirement)
        if department is None:
            continue
        requirement_impacts[requirement] = b.impact(
            status=ImpactStatus.POTENTIAL,
            source="REQUIREMENT",
            department=department,
            description=f"The submission states it needs {requirement.replace('_', ' ').lower()}.",
            evidence=[f"Coordination requirement {requirement} in {work['reference']}."],
        )

    # Requirement-driven coordination actions.
    road_names = _join([r["entity_name"] for r in roads]) if roads else "the roads at the site"
    for requirement, impact in requirement_impacts.items():
        template, criterion, priority = REQUIREMENT_ACTION[requirement]
        evidence = list(impact["evidence"])
        if (
            requirement
            in (
                CoordinationRequirement.ROAD_CLOSURE,
                CoordinationRequirement.TRAFFIC_DIVERSION,
            )
            and not roads
        ):
            evidence.append(f"No road is mapped within {ctx.radius_m:g} m of the work location.")
        b.action(
            impact["department"],
            "COORDINATE",
            template.format(roads=road_names, window=window),
            f"{work['reference']} requests {requirement.replace('_', ' ').lower()}.",
            criterion=criterion,
            priority=priority,
            evidence=evidence,
            refs=[impact["impact_id"], work_evidence],
            verification=None,
        )

    # Requirement the submission does not state but the data suggests.
    if (
        excavation
        and roads
        and not (
            {CoordinationRequirement.ROAD_CLOSURE, CoordinationRequirement.TRAFFIC_DIVERSION}
            & set(requirements)
        )
        and primary != D.ROADS_TRAFFIC
    ):
        closest = min(roads, key=lambda r: r["distance_meters"] or 0)
        b.action(
            D.ROADS_TRAFFIC,
            "COORDINATE",
            f"Confirm with {department_name(primary)} whether the work needs a closure or "
            f"diversion on {closest['entity_name']} (not requested).",
            f"The work mentions {', '.join(excavation)} and a road is about "
            f"{closest['distance_meters']:.0f} m away.",
            criterion="PUBLIC_SERVICE_CONTINUITY",
            priority="MEDIUM",
            evidence=closest["evidence"],
            refs=[closest["impact_id"], work_evidence],
            verification="Confirm the exact work zone.",
        )

    # Locate and mark other departments' buried assets before digging.
    if excavation and buried_other:
        by_department: dict[str, list[dict[str, Any]]] = {}
        for impact in buried_other:
            by_department.setdefault(impact["department"], []).append(impact)
        for department, items in sorted(by_department.items()):
            electric = department == D.ELECTRICITY
            simulated = all(i["simulated"] for i in items)
            marking = b.action(
                department,
                "PROTECT",
                f"Locate and mark {_join([i['entity_name'] for i in items])} before "
                "excavation starts.",
                f"The work mentions {', '.join(excavation)} within "
                f"{min(i['distance_meters'] or 0 for i in items):.0f} m of "
                f"{department_name(department)} assets.",
                criterion="LIFE_SAFETY" if electric else "CRITICAL_INFRASTRUCTURE",
                priority="HIGH",
                evidence=[e for i in items for e in i["evidence"]][:6],
                refs=[i["impact_id"] for i in items],
                verification="Check official records or on site; "
                + (
                    "the mapped assets are SIMULATED sample data."
                    if simulated
                    else "positions are mapped, not surveyed."
                ),
            )
            if electric:
                b.conflict(
                    "EXCAVATION_VS_BURIED_CABLES",
                    departments=[primary, department],
                    actions=[marking],
                    refs=[i["impact_id"] for i in items],
                    description=f"{work['reference']} digs near electricity lines.",
                    reason="Excavating near live cables risks electrocution; waiting for cable "
                    "location delays the work.",
                    options=[
                        _option(
                            "O1",
                            "Electricity locates and marks the cables first; excavation starts "
                            "after.",
                            ["LIFE_SAFETY"],
                            ["SCHEDULE_CONVENIENCE"],
                        ),
                        _option(
                            "O2",
                            "Start as scheduled with standard precautions.",
                            ["SCHEDULE_CONVENIENCE"],
                            ["LIFE_SAFETY"],
                        ),
                    ],
                )

    # Critical facilities vs disruptive requirements.
    hospitals = [p for p in place_impacts if p["entity_category"] in CRITICAL_PLACES]
    sensitive = [p for p in place_impacts if p["entity_category"] in SENSITIVE_PLACES]
    disruptive = [r for r in requirements if r in DISRUPTIVE_REQUIREMENTS]
    if (hospitals or sensitive) and disruptive:
        names = _join([p["entity_name"] for p in hospitals + sensitive])
        facility = b.action(
            CENTRAL,
            "PROTECT",
            f"Ensure access and continuity of service for {names} during {window}.",
            f"The work needs {', '.join(r.replace('_', ' ').lower() for r in disruptive)} near "
            "public facilities.",
            criterion="CRITICAL_FACILITIES",
            priority="HIGH" if hospitals else "MEDIUM",
            evidence=[e for p in hospitals + sensitive for e in p["evidence"]],
            refs=[p["impact_id"] for p in hospitals + sensitive],
            verification="Confirm with the facilities.",
        )
        b.conflict(
            "DISRUPTION_VS_CRITICAL_FACILITY",
            departments=[primary, *(REQUIREMENT_DEPARTMENT[r] for r in disruptive), CENTRAL],
            actions=[facility],
            refs=facility["evidence_refs"],
            description=f"The work's {', '.join(disruptive).lower().replace('_', ' ')} would "
            f"affect {names}.",
            reason="Facilities nearby need access and supply; the work needs them interrupted.",
            options=[
                _option(
                    "O1",
                    "Move the disruptive part to off-peak hours, keep emergency access open and "
                    "confirm backup supply with the facilities first.",
                    ["CRITICAL_FACILITIES"],
                    ["SCHEDULE_CONVENIENCE"],
                ),
                _option(
                    "O2",
                    "Proceed as submitted.",
                    ["SCHEDULE_CONVENIENCE"],
                    ["CRITICAL_FACILITIES" if hospitals else "PUBLIC_SERVICE_CONTINUITY"],
                ),
            ],
        )

    # Shutdown vs assets that depend on the supply.
    if CoordinationRequirement.POWER_SHUTDOWN in requirements and ctx.dependents:
        shutdown = requirement_impacts[CoordinationRequirement.POWER_SHUTDOWN]
        dep_names = _join([c["entity"]["name"] for c in ctx.dependents])
        b.conflict(
            "SHUTDOWN_VS_DEPENDENT_ASSETS",
            departments=[
                D.ELECTRICITY,
                *(c["entity"]["department"]["code"] for c in ctx.dependents),
            ],
            actions=[a for a in b.actions if a["evidence_refs"][:1] == [shutdown["impact_id"]]],
            refs=[shutdown["impact_id"]],
            description=f"A power shutdown near assets that declared a dependency: {dep_names}.",
            reason="The shutdown may stop dependent equipment (see the dependency basis).",
            options=[
                _option(
                    "O1",
                    "Confirm backup supply for the dependent assets with their departments, "
                    "then schedule the shutdown.",
                    ["CRITICAL_INFRASTRUCTURE"],
                    ["SCHEDULE_CONVENIENCE"],
                ),
                _option(
                    "O2",
                    "Shut down as scheduled.",
                    ["SCHEDULE_CONVENIENCE"],
                    ["CRITICAL_INFRASTRUCTURE"],
                ),
            ],
        )

    # Overlapping activities.
    for activity in ctx.activities:
        weak = _weak(activity["reliability_status"])
        impact = b.impact(
            status=ImpactStatus.UNVERIFIED if weak else ImpactStatus.POTENTIAL,
            source="SCHEDULE",
            department=activity["department"],
            description=f"{activity['entity_type'].replace('_', ' ').title()} "
            f"{activity['reference']} ({activity['title']}) is "
            f"{activity['distance_meters']:.0f} m away"
            + (" during the same period." if activity["planned_start"] else " and still active."),
            entity_reference=activity["reference"],
            entity_name=activity["title"],
            data_source="DEPARTMENT_SUBMISSION"
            if activity["entity_type"] == "PLANNED_WORK"
            else "FIELD_REPORT",
            reliability_status=activity["reliability_status"],
            distance_meters=activity["distance_meters"],
            evidence=[
                f"Within {activity['distance_meters']:.0f} m"
                + (
                    f"; scheduled {activity['planned_start']:%Y-%m-%d} to "
                    f"{activity['planned_end']:%Y-%m-%d}."
                    if activity["planned_start"]
                    else f"; status {activity['status']}."
                )
            ],
        )
        if activity["entity_type"] == "INCIDENT":
            hold = b.action(
                primary,
                "SCHEDULE",
                f"Check whether active incident {activity['reference']} ({activity['title']}) "
                "affects the work site before starting.",
                "An unresolved incident at the site may make the work unsafe or need to be "
                "handled first.",
                criterion="INCIDENT_CONTAINMENT",
                priority="HIGH",
                evidence=impact["evidence"],
                refs=[impact["impact_id"]],
                verification="Confirm the incident's status with its department.",
            )
            b.conflict(
                "WORK_VS_ACTIVE_INCIDENT",
                departments=[primary, activity["department"]],
                actions=[hold],
                refs=[impact["impact_id"]],
                description=f"Active incident {activity['reference']} is near the planned work.",
                reason="Starting work beside an unresolved incident may worsen it or put the "
                "crew at risk.",
                options=[
                    _option(
                        "O1",
                        "Hold the start until the incident is assessed, then re-confirm the "
                        "schedule.",
                        ["INCIDENT_CONTAINMENT"],
                        ["SCHEDULE_CONVENIENCE"],
                    ),
                    _option(
                        "O2",
                        "Start as scheduled.",
                        ["SCHEDULE_CONVENIENCE"],
                        ["INCIDENT_CONTAINMENT"],
                    ),
                ],
            )
            continue
        other_text = f"{activity['title']} {activity.get('category') or ''}".replace("_", " ")
        other_surface = mentions(other_text, SURFACE_WORDS)
        other_digs = mentions(other_text, EXCAVATION_WORDS)
        coordinate = b.action(
            CENTRAL if activity["department"] != primary else primary,
            "SCHEDULE",
            f"Coordinate the schedules of {work['reference']} and {activity['reference']} "
            f"({department_name(activity['department'])}).",
            "Two works in the same place at the same time double the disruption and may undo "
            "each other.",
            criterion="PUBLIC_SERVICE_CONTINUITY",
            priority="HIGH" if activity["department"] != primary else "MEDIUM",
            evidence=impact["evidence"],
            refs=[impact["impact_id"], work_evidence],
            verification="Confirm both schedules with the departments.",
        )
        options = []
        if (excavation and other_surface) or (surface and other_digs):
            first = work["reference"] if excavation else activity["reference"]
            options.append(
                _option(
                    "O1",
                    f"Sequence: finish the buried-utility work ({first}) before the road "
                    "surface work, so the new surface is not dug up again.",
                    ["CRITICAL_INFRASTRUCTURE", "PUBLIC_SERVICE_CONTINUITY"],
                    ["SCHEDULE_CONVENIENCE"],
                )
            )
        options.append(
            _option(
                f"O{len(options) + 1}",
                "Combine both into one coordinated work window (one closure, shared "
                "excavation where possible).",
                ["PUBLIC_SERVICE_CONTINUITY"],
                ["SCHEDULE_CONVENIENCE"],
            )
        )
        options.append(
            _option(
                f"O{len(options) + 1}",
                "Keep both schedules unchanged.",
                ["SCHEDULE_CONVENIENCE"],
                ["PUBLIC_SERVICE_CONTINUITY"],
            )
        )
        b.conflict(
            "OVERLAPPING_PLANNED_WORKS",
            departments=[primary, activity["department"]],
            actions=[coordinate],
            refs=[impact["impact_id"]],
            description=f"{work['reference']} and {activity['reference']} overlap in space and "
            "time.",
            reason="Uncoordinated works at the same site cause repeated closures and rework.",
            options=options,
        )

    # Missing information and data checks.
    if not location:
        b.action(
            primary,
            "VERIFY",
            "Add a GPS location or drawn work zone to the submission.",
            "Without a location no nearby infrastructure, facility or overlap can be checked.",
            criterion="INCIDENT_CONTAINMENT",
            priority="HIGH",
            evidence=["The planned work has no GPS location."],
            refs=[work_evidence],
            verification=None,
        )
        b.missing_item("GPS location or work zone of the planned work", "REPORT")
    if location and not ctx.nearby_assets:
        b.missing_item(
            f"Mapped infrastructure within {ctx.radius_m:g} m of the work (none found).",
            "DATASET",
        )
    if any(i["simulated"] for i in b.impacts):
        b.missing_item("Official records for assets shown only as SIMULATED data", "DATASET")
    if any(c["basis"] != "CONFIRMED" for c in ctx.dependents):
        b.missing_item("Evidence for dependencies declared as ASSUMED or SIMULATED", "VERIFICATION")
    if excavation and not buried_other and location:
        b.missing_item(
            "Utility records of other departments at the excavation site (no buried assets "
            "mapped nearby; absence on the map is not absence in the ground).",
            "DATASET",
        )
    dataset_gaps(b, ctx.coverage)
    if ctx.access_limited:
        b.missing_item(
            "Planned works and restricted assets of other departments are outside your access; "
            "overlaps with them cannot be checked. A central administrator's preflight covers "
            "the whole city.",
            "ACCESS",
        )

    # Risk (deterministic points) and confidence.
    points: list[dict[str, Any]] = []

    def add(rule: str, value: int, detail: str) -> None:
        if value:
            points.append({"rule": rule, "points": value, "detail": detail})

    add(
        "disruptive_requirements",
        min(len(disruptive), 3),
        f"Disruptive requirements: {', '.join(disruptive)}.",
    )
    add(
        "critical_facilities",
        min((2 if hospitals else 0) + (1 if sensitive else 0), 2),
        f"Facilities nearby: {_join([p['entity_name'] for p in hospitals + sensitive])}.",
    )
    planned = [a for a in ctx.activities if a["entity_type"] == "PLANNED_WORK"]
    incidents = [a for a in ctx.activities if a["entity_type"] == "INCIDENT"]
    add("overlapping_works", min(len(planned), 2), f"{len(planned)} overlapping planned work(s).")
    severe = any(a.get("severity") in (Severity.HIGH, Severity.CRITICAL) for a in incidents)
    add(
        "active_incidents",
        (2 if severe else 1) if incidents else 0,
        f"{len(incidents)} active incident(s) nearby.",
    )
    electric_lines = [i for i in buried_other if i["department"] == D.ELECTRICITY]
    add(
        "excavation_near_utilities",
        (2 if electric_lines else 1) if excavation and buried_other else 0,
        "Excavation near other departments' buried assets.",
    )
    days = (work["planned_end"] - work["planned_start"]).total_seconds() / 86400
    add("long_duration", 1 if days > 7 else 0, f"Planned duration {days:.0f} days.")
    level, total = _risk_points(points)
    risk_explanation = f"{level} preflight risk from {total} rule point(s)" + (
        ": " + "; ".join(p["detail"].rstrip(".") for p in points) + "." if points else "."
    )

    real_assets = [a for a in ctx.nearby_assets if not a["reliability"]["simulated"]]
    reasons = []
    if not location:
        confidence = ConfidenceLevel.INSUFFICIENT_DATA
        reasons.append("No GPS location.")
    elif not ctx.nearby_assets:
        confidence = ConfidenceLevel.LOW
        reasons.append("No mapped infrastructure nearby to check against.")
    elif not real_assets:
        confidence = ConfidenceLevel.LOW
        reasons.append("All nearby infrastructure is SIMULATED sample data.")
    else:
        confidence = ConfidenceLevel.MEDIUM
        reasons.append("Real map data nearby, but the work and the assets are not all verified.")
        verified = [
            a for a in real_assets if a["reliability"]["status"] == ReliabilityStatus.VERIFIED
        ]
        if (
            len(verified) == len(ctx.nearby_assets)
            and work["reliability"]["status"] == ReliabilityStatus.VERIFIED
        ):
            confidence = ConfidenceLevel.HIGH
            reasons = ["The work and all nearby assets are verified."]
    if ctx.access_limited:
        reasons.append("Other departments' works are outside your access.")

    actions = _finish_actions(b)
    involved = involvement(
        primary,
        b.impacts,
        primary_reason=f"Submitted {work['reference']} and carries out the work.",
    )
    records = [
        (i["entity_reference"], i["reliability_status"], i["simulated"])
        for i in b.impacts
        if i["entity_reference"] and i["source"] in ("GIS", "DEPENDENCY_CONFIG", "SCHEDULE")
    ]
    reliability_out = data_reliability(
        work["reliability"]["status"], records, location_available=location
    )
    immediate = level == RiskLevel.CRITICAL
    return {
        "primary_department": primary,
        "involved_departments": involved,
        "incident_understanding": {
            "subject_type": "PLANNED_WORK",
            "reference": work["reference"],
            "title": work["name"],
            "category": str(work["category"]),
            "category_source": "WORK_TYPE",
            "reported_department": primary,
            "severity": None,
            "situation": None,
            "location_available": location,
            "location_description": work["location_description"],
            "planned_start": work["planned_start"],
            "planned_end": work["planned_end"],
            "coordination_requirements": requirements,
            "problem_statement": f"{department_name(primary)} plans {work['name']} "
            f"({work['category']}) from {window}"
            + (f"; it mentions {', '.join(excavation)}" if excavation else "")
            + ".",
        },
        **_status_lists(b.impacts),
        "recommended_actions": actions,
        "action_reasons": [{"action_id": a["action_id"], "reason": a["reason"]} for a in actions],
        "supporting_evidence": b.evidence,
        "data_reliability": reliability_out,
        "conflicts": b.conflicts,
        "priority_rules": priority_rules(),
        "risk_level": level,
        "risk_explanation": risk_explanation
        + " Advisory: the work is neither approved nor rejected by this analysis.",
        "confidence_level": confidence,
        "confidence_explanation": f"Confidence {confidence}. " + " ".join(reasons),
        "missing_information": b.missing,
        "immediate_review_required": immediate,
        "human_review_reasons": _review_reasons(
            immediate=immediate,
            conflicts=b.conflicts,
            reliability=reliability_out,
            confidence=confidence,
            risk_reasons=[
                "Planned work is approved or rejected only by an administrator; this preflight "
                "recommends coordination and scheduling changes."
            ],
        ),
        "summary": _summary(
            subject=f"planned work {work['reference']} ({work['name']})",
            primary=primary,
            involved=involved,
            actions=actions,
            conflicts=b.conflicts,
            risk=level,
            confidence=confidence,
            preflight=True,
        ),
        "overlapping_activities": ctx.activities,
    }
