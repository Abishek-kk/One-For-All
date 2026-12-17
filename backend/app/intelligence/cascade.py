"""Cascading impact analysis (deterministic: GIS, dependency configuration and rules).

Three sources of impacts, each labelled with where it comes from:

* GIS                assets near the incident or inside its drawn area (first order), and
                     important places nearby. From the Phase 08 potential-impact search.
* DEPENDENCY_CONFIG  assets that depend, directly or through a chain of at most `max_depth`
                     declared dependencies, on a first-order asset. Never inferred.
* RULE               cross-department consequences from `RULES`: a rule fires when the
                     incident's department or category matches and a trigger asset of the
                     right kind is nearby. Whether the rule's condition (flooding, exposure,
                     obstruction...) is actually REPORTED decides the status.

Status of each impact (`ImpactStatus`), never a claim that it happened unless CONFIRMED:

  CONFIRMED   verified incident whose drawn area covers a real asset
  POTENTIAL   real data supports it (measured proximity of a real asset, a reported condition,
              a CONFIRMED dependency chain)
  UNVERIFIED  rests on simulated, outdated or unknown-quality data or an ASSUMED dependency
  UNKNOWN     the rule's condition is not mentioned in the report: it needs checking
"""

import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from app.gis.dependencies import Dependency, effective_basis
from app.intelligence.classification import Classification
from app.models.enums import (
    AssetCategory,
    ConfidenceLevel,
    DepartmentCode,
    ImpactStatus,
    IncidentCategory,
    RelationshipBasis,
    RelationshipType,
    ReliabilityStatus,
)

A, C, D = AssetCategory, IncidentCategory, DepartmentCode
DEFAULT_MAX_DEPTH = 2
MAX_DEPTH = 4
WEAK_DATA = {ReliabilityStatus.SIMULATED, ReliabilityStatus.OUTDATED, ReliabilityStatus.UNKNOWN}
STATUS_CONFIDENCE = {
    ImpactStatus.CONFIRMED: ConfidenceLevel.HIGH,
    ImpactStatus.POTENTIAL: ConfidenceLevel.MEDIUM,
    ImpactStatus.UNVERIFIED: ConfidenceLevel.LOW,
    ImpactStatus.UNKNOWN: ConfidenceLevel.INSUFFICIENT_DATA,
}
_STRENGTH = [ImpactStatus.CONFIRMED, ImpactStatus.POTENTIAL, ImpactStatus.UNVERIFIED]


@dataclass(frozen=True, slots=True)
class CascadeRule:
    rule_id: str
    source_departments: frozenset[DepartmentCode]
    # Empty: any category of the source departments.
    source_categories: frozenset[IncidentCategory]
    trigger_assets: frozenset[AssetCategory]
    target_department: DepartmentCode
    # The rule's condition counts as reported when the report text contains one of these.
    condition_keywords: tuple[str, ...]
    consequence: str  # {asset} is replaced by the trigger asset's name
    verification_action: str


def _rule(
    rule_id: str,
    sources: Iterable[DepartmentCode],
    categories: Iterable[IncidentCategory],
    triggers: Iterable[AssetCategory],
    target: DepartmentCode,
    keywords: tuple[str, ...],
    consequence: str,
    action: str,
) -> CascadeRule:
    return CascadeRule(
        rule_id,
        frozenset(sources),
        frozenset(categories),
        frozenset(triggers),
        target,
        keywords,
        consequence,
        action,
    )


RULES: tuple[CascadeRule, ...] = (
    _rule(
        "WATER_TO_ROAD_SURFACE",
        [D.WATER],
        [C.PIPELINE_LEAKAGE, C.DRAINAGE_BLOCKAGE, C.WATER_SUPPLY_DISRUPTION],
        [A.ROAD],
        D.ROADS_TRAFFIC,
        (
            "flood",
            "waterlog",
            "inundat",
            "excavat",
            "dig",
            "cave",
            "sinkhole",
            "on the road",
            "carriageway",
            "road surface",
        ),  # fmt: skip
        "Road operations on {asset} may be affected if flooding or excavation is confirmed.",
        "Confirm on site whether water or excavation affects the carriageway of {asset}.",
    ),
    _rule(
        "WATER_TO_ELECTRICAL_EXPOSURE",
        [D.WATER],
        [C.PIPELINE_LEAKAGE, C.DRAINAGE_BLOCKAGE],
        [A.ELECTRICITY_ASSET, A.ELECTRICITY_LINE],
        D.ELECTRICITY,
        (
            "transformer",
            "cable",
            "electric",
            "pole",
            "spark",
            "substation",
            "wire",
            "shock",
            "meter box",
        ),  # fmt: skip
        "{asset} may be exposed to water; electrical risk if water reaches the equipment.",
        "Ask Electricity to inspect {asset} for water exposure before anyone works nearby.",
    ),
    _rule(
        "OBSTRUCTION_TO_TRAFFIC",
        [D.WATER, D.ELECTRICITY, D.WASTE_MANAGEMENT],
        [],
        [A.ROAD],
        D.ROADS_TRAFFIC,
        ("road closed", "closure", "block", "obstruct", "traffic", "diversion", "jam", "lane"),
        "Traffic movement on {asset} may be disrupted if the road is obstructed or closed.",
        "Confirm whether {asset} is obstructed; any closure is a Roads & Traffic decision.",
    ),
    _rule(
        "ROADWORK_TO_WATER_NETWORK",
        [D.ROADS_TRAFFIC],
        [C.ROAD_DAMAGE, C.ROAD_EXCAVATION],
        [A.WATER_PIPELINE, A.DRAINAGE, A.WATER_ASSET],
        D.WATER,
        ("excavat", "dig", "trench", "cave", "sinkhole", "pipe", "water"),
        "Buried water or drainage infrastructure ({asset}) may be at risk from the road damage "
        "or excavation.",
        "Ask Water to locate and mark {asset} before excavation continues.",
    ),
    _rule(
        "ROADWORK_TO_POWER_CABLES",
        [D.ROADS_TRAFFIC],
        [C.ROAD_DAMAGE, C.ROAD_EXCAVATION],
        [A.ELECTRICITY_LINE],
        D.ELECTRICITY,
        ("excavat", "dig", "trench", "cable", "wire"),
        "Underground cables ({asset}) may be at risk from the excavation.",
        "Ask Electricity to locate and mark {asset} before digging continues.",
    ),
    _rule(
        "POWER_TO_WATER_EQUIPMENT",
        [D.ELECTRICITY],
        [C.POWER_DISRUPTION, C.ELECTRICAL_INFRASTRUCTURE_DAMAGE, C.ELECTRICAL_MAINTENANCE],
        [A.WATER_ASSET],
        D.WATER,
        ("outage", "power cut", "no power", "blackout", "tripped", "no electricity", "shutdown"),
        "Pumps or equipment at {asset} may lose power, which could affect water supply.",
        "Ask Water whether {asset} has power and backup supply.",
    ),
    _rule(
        "POWER_TO_TRAFFIC_SIGNALS",
        [D.ELECTRICITY],
        [C.POWER_DISRUPTION],
        [A.ROAD],
        D.ROADS_TRAFFIC,
        ("signal", "traffic light"),
        "Traffic signals on {asset} may be without power.",
        "Ask Roads & Traffic to check the signals on {asset}.",
    ),
    _rule(
        "WASTE_TO_DRAINAGE",
        [D.WASTE_MANAGEMENT],
        [C.WASTE_OVERFLOW],
        [A.DRAINAGE],
        D.WATER,
        ("drain", "sewer", "clog", "block", "rain"),
        "Waste may block drainage at {asset}.",
        "Ask Water to check {asset} for blockage after clearance.",
    ),
)


def reported(text: str, keywords: Iterable[str]) -> list[str]:
    return [kw for kw in keywords if re.search(rf"\b{re.escape(kw)}", text, re.IGNORECASE)]


def _entity(item: dict[str, Any]) -> dict[str, Any]:
    reliability = item["reliability"]
    return {
        "entity_id": item["entity_id"],
        "entity_type": item["entity_type"],
        "reference": item["reference"],
        "name": item["name"],
        "category": item["category"],
        "data_source": item["data_source"],
        "verification_status": item["verification_status"],
        "reliability_status": reliability["status"],
        "simulated": reliability["simulated"],
    }


def _data_status(item: dict[str, Any]) -> ImpactStatus:
    if item["reliability"]["status"] in WEAK_DATA:
        return ImpactStatus.UNVERIFIED
    return ImpactStatus.POTENTIAL


def _department(item: dict[str, Any]) -> str | None:
    return str(item["department"]["code"]) if item.get("department") else None


@dataclass(slots=True)
class CascadeInput:
    incident: dict[str, Any]  # shared-state record (with reliability)
    classification: Classification
    report_text: str
    first_order: dict[str, Any]  # result of impact_service.potential_impacts
    dependencies: Sequence[Dependency]
    # Visible shared-state asset records for the given asset codes.
    lookup_assets: Callable[[list[str]], list[dict[str, Any]]]
    max_depth: int = DEFAULT_MAX_DEPTH


def analyse(data: CascadeInput) -> dict[str, Any]:
    incident_verified = data.incident["reliability"]["status"] == ReliabilityStatus.VERIFIED
    primary = data.incident["department"]["code"]
    impacts: list[dict[str, Any]] = []

    def add(**item: Any) -> None:
        item["confidence_level"] = STATUS_CONFIDENCE[item["status"]]
        impacts.append(item)

    # --- 1. First order: GIS (one item per asset; "inside the area" beats "nearby").
    nearby: dict[Any, dict[str, Any]] = {}
    for item in data.first_order["nearby_infrastructure"]:
        current = nearby.get(item["entity_id"])
        inside = item["relationship_type"] == RelationshipType.WITHIN_AFFECTED_AREA
        if current is None or inside:
            nearby[item["entity_id"]] = {**item, "inside_area": inside}
    for item in nearby.values():
        status = _data_status(item)
        evidence = [item["explanation"]]
        if item["inside_area"] and incident_verified and status is ImpactStatus.POTENTIAL:
            status = ImpactStatus.CONFIRMED
            evidence.append("The incident is verified and its drawn area covers this asset.")
        if item["reliability"]["simulated"]:
            evidence.append("SIMULATED sample asset: not real infrastructure.")
        add(
            order=1,
            status=status,
            source="GIS",
            department=_department(item),
            entity=_entity(item),
            relationship=item["relationship_type"],
            basis=RelationshipBasis.SPATIAL,
            distance_meters=item["distance_meters"],
            path=[data.incident["reference"], item["reference"]],
            evidence=evidence,
            explanation=(
                "Inside the incident's drawn area."
                if item["inside_area"]
                else f"Within {item['distance_meters']:.0f} m of the incident (proximity only)."
            ),
            verification_action=None
            if status is ImpactStatus.CONFIRMED
            else f"Check {item['name']} on site; proximity does not mean it is affected.",
        )
    for place in data.first_order["nearby_important_places"]:
        add(
            order=1,
            status=ImpactStatus.POTENTIAL,
            source="GIS",
            department=None,
            entity=_entity(place),
            relationship=RelationshipType.NEAR_IMPORTANT_PLACE,
            basis=RelationshipBasis.SPATIAL,
            distance_meters=place["distance_meters"],
            path=[data.incident["reference"], place["reference"]],
            evidence=[place["explanation"]],
            explanation=f"{place['name']} is near the incident; access or services may be "
            "affected.",
            verification_action=f"Check whether access to {place['name']} is affected.",
        )

    # --- 2. Declared dependency chains (dependents of first-order assets), depth-limited.
    chains, omitted = _dependency_chains(
        list(nearby.values()), data.dependencies, data.lookup_assets, data.max_depth
    )
    for chain in chains:
        target = chain["entity"]
        weakest = chain["basis"]
        weak_data = any(r["reliability"]["status"] in WEAK_DATA for r in chain["records"])
        status = (
            ImpactStatus.POTENTIAL
            if weakest is RelationshipBasis.CONFIRMED and not weak_data
            else ImpactStatus.UNVERIFIED
        )
        refs = [r["reference"] for r in chain["records"]]
        add(
            order=chain["depth"] + 1,
            status=status,
            source="DEPENDENCY_CONFIG",
            department=_department(target),
            entity=_entity(target),
            relationship=RelationshipType.DEPENDS_ON_NEARBY_ASSET,
            basis=weakest,
            distance_meters=None,
            path=[data.incident["reference"], *refs],
            evidence=chain["evidence"],
            explanation=f"{target['name']} depends on "
            + " -> ".join(reversed(refs[:-1]))
            + f" ({chain['depth']} declared dependency step(s)); weakest basis {weakest}.",
            verification_action=f"Check whether {target['name']} is still operating normally."
            if status is ImpactStatus.POTENTIAL
            else f"Confirm the dependency of {target['name']} with the owning department "
            "(it is assumed or involves sample data).",
        )

    # --- 3. Cross-department rules.
    category = data.classification.category
    for rule in RULES:
        if primary not in rule.source_departments:
            continue
        if rule.source_categories and category not in rule.source_categories:
            continue
        triggers = [i for i in nearby.values() if i["category"] in rule.trigger_assets]
        if not triggers:
            continue
        mentioned = reported(data.report_text, rule.condition_keywords)
        for trigger in triggers:
            if not mentioned:
                status = ImpactStatus.UNKNOWN
            elif _data_status(trigger) is ImpactStatus.UNVERIFIED:
                status = ImpactStatus.UNVERIFIED
            elif trigger["inside_area"] and incident_verified:
                status = ImpactStatus.CONFIRMED
            else:
                status = ImpactStatus.POTENTIAL
            evidence = [trigger["explanation"]]
            evidence.append(
                f"The report mentions: {', '.join(mentioned)}."
                if mentioned
                else "The report does not mention the condition this depends on."
            )
            add(
                order=2,
                status=status,
                source="RULE",
                rule_id=rule.rule_id,
                department=rule.target_department.value,
                entity=_entity(trigger),
                relationship=None,
                basis=RelationshipBasis.SPATIAL,
                distance_meters=trigger["distance_meters"],
                path=[data.incident["reference"], trigger["reference"]],
                evidence=evidence,
                explanation=rule.consequence.format(asset=trigger["name"]),
                verification_action=rule.verification_action.format(asset=trigger["name"]),
            )

    for index, item in enumerate(impacts, start=1):
        item["impact_id"] = f"I{index:03d}"
        item.setdefault("rule_id", None)

    return {
        "primary_department": primary,
        "impacts": impacts,
        "affected_departments": _departments(impacts, primary),
        "omitted_relationships": omitted + data.first_order.get("omitted_relationships", 0),
        # Declared dependents of first-order assets, step by step (cross-department
        # coordination reads them; the analysis stores the impacts above).
        "dependency_chains": chains,
        "max_depth": data.max_depth,
        "rules_evaluated": [rule.rule_id for rule in RULES if primary in rule.source_departments],
    }


def _dependency_chains(
    first_order: list[dict[str, Any]],
    dependencies: Sequence[Dependency],
    lookup: Callable[[list[str]], list[dict[str, Any]]],
    max_depth: int,
) -> tuple[list[dict[str, Any]], int]:
    """Breadth-first walk from first-order assets to their dependents. Stops at assets the
    caller cannot see (they are counted, never shown or walked through)."""
    by_supplier: dict[str, list[Dependency]] = {}
    for dependency in dependencies:
        by_supplier.setdefault(dependency.depends_on, []).append(dependency)
    known = {item["reference"]: item for item in first_order}
    frontier = [(item, [item], RelationshipBasis.CONFIRMED, [], []) for item in first_order]
    seen = set(known)
    chains, omitted = [], 0
    for depth in range(1, max_depth + 1):
        wanted = sorted(
            {d.dependent for item, *_ in frontier for d in by_supplier.get(item["reference"], [])}
            - seen
        )
        if wanted:
            known.update({r["reference"]: r for r in lookup(wanted)})
        next_frontier, queued = [], set()
        for supplier, records, basis, evidence, steps in frontier:
            for dependency in by_supplier.get(supplier["reference"], []):
                if dependency.dependent in seen and dependency.dependent not in wanted:
                    continue
                dependent = known.get(dependency.dependent)
                if dependent is None:
                    omitted += 1
                    continue
                step = effective_basis(
                    dependency, dependent["data_source"], supplier["data_source"]
                )
                path_basis = _weakest(basis, step)
                path_evidence = [
                    *evidence,
                    f"{dependent['reference']} {dependency.dependency_type} depends on "
                    f"{supplier['reference']} ({step}"
                    + (f"; evidence: {dependency.evidence}" if dependency.evidence else "")
                    + ").",
                ]
                chain = [*records, dependent]
                path_steps = [
                    *steps,
                    {
                        "dependent": dependent,
                        "depends_on": supplier,
                        "dependency_type": dependency.dependency_type,
                        "declared_basis": dependency.basis,
                        "basis": step,
                        "evidence": dependency.evidence
                        if step is RelationshipBasis.CONFIRMED
                        else None,
                        "note": dependency.note,
                    },
                ]
                chains.append(
                    {
                        "entity": dependent,
                        "records": chain,
                        "basis": path_basis,
                        "depth": depth,
                        "evidence": path_evidence,
                        "steps": path_steps,
                    }
                )
                if dependent["reference"] not in queued:
                    queued.add(dependent["reference"])
                    next_frontier.append((dependent, chain, path_basis, path_evidence, path_steps))
        seen.update(wanted)
        frontier = next_frontier
        if not frontier:
            break
    return chains, omitted


def _weakest(a: RelationshipBasis, b: RelationshipBasis) -> RelationshipBasis:
    order = [RelationshipBasis.CONFIRMED, RelationshipBasis.ASSUMED, RelationshipBasis.SIMULATED]
    return max(a, b, key=order.index)


def _departments(impacts: list[dict[str, Any]], primary: str) -> list[dict[str, Any]]:
    """Departments other than the primary one with at least one impact, strongest first."""
    result: dict[str, dict[str, Any]] = {}
    for impact in impacts:
        code = impact["department"]
        if code is None or code == primary:
            continue
        entry = result.setdefault(
            code, {"department": code, "status": impact["status"], "impact_ids": [], "sources": []}
        )
        entry["impact_ids"].append(impact["impact_id"])
        if impact["source"] not in entry["sources"]:
            entry["sources"].append(impact["source"])
        entry["status"] = _stronger(entry["status"], impact["status"])
    order = [*_STRENGTH, ImpactStatus.UNKNOWN]
    return sorted(result.values(), key=lambda e: (order.index(e["status"]), e["department"]))


def _stronger(a: ImpactStatus, b: ImpactStatus) -> ImpactStatus:
    order = [*_STRENGTH, ImpactStatus.UNKNOWN]
    return min(a, b, key=order.index)
