"""Cross-department impact coordination: which departments an incident may concern, and on
what evidence (deterministic, no database, no AI).

Input: the incident's first-order search (PostGIS: assets near it or inside its drawn area,
important places nearby), the cascade result (declared dependency chains and cross-department
rules) and the dataset coverage per department. Output: findings, each in exactly one class:

    VERIFIED_DEPENDENCY  a declared dependency with an evidence reference between real assets
                         (`effective_basis` CONFIRMED). The only class that says two assets
                         are connected.
    SPATIAL_PROXIMITY    an asset or facility measured near the incident, or inside its drawn
                         area. Never a connection: two assets are not connected because they
                         are close, and nothing is assumed connected to the incident.
    POSSIBLE_IMPACT      a consequence for a department that the evidence makes possible:
                         a declared dependent of a nearby asset, or a cross-department rule
                         whose condition the report mentions. Never a statement that it
                         happened. `support_level` SUPPORTED needs real data (and a verified
                         dependency chain); otherwise UNVERIFIED.
    UNKNOWN              what could not be determined: no location, a rule condition the
                         report does not mention, a dependency declared without evidence or
                         between sample assets, relationships outside the caller's access, no
                         declared dependencies, no mapped data for a department.

Every finding names its data basis (REAL, SIMULATED, MIXED or NONE): SIMULATED sample data is
labelled and never makes a dependency verified or an impact SUPPORTED.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from app.gis import sources
from app.gis.dependencies import Dependency
from app.intelligence.cascade import RULES, WEAK_DATA
from app.intelligence.decision_rules import CRITICAL_PLACES, DEPARTMENT_NAMES, SENSITIVE_PLACES
from app.models.enums import (
    DepartmentCode,
    ImpactFindingClass,
    ImpactStatus,
    ImpactUnknownReason,
    RelationshipBasis,
    RelationshipType,
)

VERSION = "1.0"
F, U = ImpactFindingClass, ImpactUnknownReason
DEPARTMENTS = tuple(code.value for code in DepartmentCode)
# Strongest evidence first, for ordering departments and findings.
CLASS_ORDER = [F.VERIFIED_DEPENDENCY, F.POSSIBLE_IMPACT, F.SPATIAL_PROXIMITY, F.UNKNOWN]
RELEVANCE_ORDER = [
    "PRIMARY",
    "POTENTIALLY_AFFECTED",  # a possible impact on its assets
    "LINKED_BY_DEPENDENCY",  # its asset supplies a possibly affected one (verified dependency)
    "NEARBY_ONLY",  # only its assets near the incident: proximity, not evidence of impact
    "UNDETERMINED",
    "NOT_INDICATED",
]
MAX_LISTED = 10
_RULE_ACTIONS = {rule.rule_id: rule for rule in RULES}

NOTES = [
    "SPATIAL_PROXIMITY is location only. Assets near the incident or near each other are never "
    "treated as connected or as affected.",
    "VERIFIED_DEPENDENCY needs a declared dependency with an evidence reference between real "
    "assets. Dependencies declared without evidence, or between SIMULATED sample assets, are "
    "reported as UNKNOWN.",
    "POSSIBLE_IMPACT is a possibility to verify, not a statement that anything is affected.",
    "Information only: no operational action has been taken or requested automatically.",
]


@dataclass(slots=True)
class CoordinationInput:
    incident: dict[str, Any]  # shared-state record of the incident (with reliability)
    first_order: dict[str, Any]  # impact_service.potential_impacts
    cascade: dict[str, Any]  # cascade.analyse (with dependency_chains)
    dependencies: Sequence[Dependency]
    # Visible assets per department code and data source, city-wide.
    coverage: dict[str, dict[str, int]] = field(default_factory=dict)


# --------------------------------------------------------------------------------- helpers


def _department_of(record: dict[str, Any]) -> str | None:
    department = record.get("department")
    if isinstance(department, dict):
        return str(department["code"])
    return str(department) if department else None


def _reliability(record: dict[str, Any]) -> tuple[str, bool]:
    if "reliability" in record:
        rel = record["reliability"]
        return str(rel["status"]), bool(rel["simulated"])
    return str(record.get("reliability_status")), bool(record.get("simulated"))


def entity_ref(record: dict[str, Any], department: str | None = None) -> dict[str, Any]:
    """A short, serialisable description of an asset or place (full shared-state record or a
    cascade `entity`)."""
    status, simulated = _reliability(record)
    return {
        "entity_type": str(record["entity_type"]),
        "entity_id": record["entity_id"],
        "reference": record["reference"],
        "name": record["name"],
        "category": str(record["category"]),
        "department": department or _department_of(record),
        "data_source": record["data_source"],
        "reliability_status": status,
        "simulated": simulated,
        "verification_status": str(record.get("verification_status")),
    }


def data_basis(*entities: dict[str, Any] | None) -> str:
    flags = [e["simulated"] for e in entities if e is not None]
    if not flags:
        return "NONE"
    if all(flags):
        return "SIMULATED"
    return "MIXED" if any(flags) else "REAL"


def _weak(entity: dict[str, Any]) -> bool:
    return entity["simulated"] or entity["reliability_status"] in {str(s) for s in WEAK_DATA}


def _label(entity: dict[str, Any]) -> str:
    text = f"{entity['name']} ({entity['reference']})"
    return text + (" [SIMULATED sample]" if entity["simulated"] else "")


def _dept_name(code: str | None) -> str:
    if not code:
        return "no department"
    return DEPARTMENT_NAMES.get(DepartmentCode(code), code)


class _Findings:
    def __init__(self, primary: str) -> None:
        self.primary = primary
        self.items: list[dict[str, Any]] = []
        self.by_id: dict[str, dict[str, Any]] = {}

    def add(
        self,
        finding_class: ImpactFindingClass,
        *,
        statement: str,
        departments: Iterable[str | None] = (),
        subject: dict[str, Any] | None = None,
        related: dict[str, Any] | None = None,
        relationship: dict[str, Any] | None = None,
        evidence: list[dict[str, Any]],
        support_level: str | None = None,
        unknown_reason: ImpactUnknownReason | None = None,
        supporting: Iterable[str] = (),
        verification_action: str | None = None,
        critical_facility: bool = False,
        sensitive_facility: bool = False,
    ) -> str:
        codes = list(dict.fromkeys(d for d in departments if d))
        finding_id = f"F{len(self.items) + 1:03d}"
        self.by_id[finding_id] = item = {
            "finding_id": finding_id,
            "finding_class": finding_class,
            "department": codes[0] if codes else None,
            "departments": codes,
            "cross_department": any(code != self.primary for code in codes),
            "statement": statement,
            "subject": subject,
            "related": related,
            "relationship": relationship,
            "connection_established": finding_class is F.VERIFIED_DEPENDENCY,
            "support_level": support_level,
            "unknown_reason": unknown_reason,
            "data_basis": data_basis(subject, related),
            "critical_facility": critical_facility,
            "sensitive_facility": sensitive_facility,
            "evidence": evidence,
            "supporting_finding_ids": list(dict.fromkeys(supporting)),
            "verification_action": verification_action,
        }
        self.items.append(item)
        return finding_id


def _evidence(kind: str, detail: str, source: str | None = None) -> dict[str, Any]:
    return {"kind": kind, "detail": detail, "source": source}


# ----------------------------------------------------------------------------------- build


def build(data: CoordinationInput) -> dict[str, Any]:
    incident = data.incident
    primary = _department_of(incident)
    assert primary is not None  # noqa: S101 (an incident always has a department)
    findings = _Findings(primary)
    location = data.first_order.get("location_available", incident.get("location") is not None)
    impacts = data.cascade["impacts"]

    if not location:
        findings.add(
            F.UNKNOWN,
            unknown_reason=U.NO_LOCATION,
            statement="The incident has no GPS location, so nearby infrastructure, critical "
            "facilities and their dependencies could not be searched. Impacts on other "
            "departments are unknown.",
            evidence=[_evidence("INCIDENT_RECORD", "No location recorded on the incident.")],
            verification_action="Record the incident's location, then run the check again.",
        )

    spatial = _spatial(findings, impacts)
    chains = [*data.cascade.get("dependency_chains", []), *_links_between_nearby(data)]
    dependency_ids = _dependencies(findings, chains, spatial)
    _rules(findings, impacts, spatial)
    _unknowns(findings, data, spatial, dependency_ids)

    items = findings.items
    departments = [_department(code, primary, items, data.coverage) for code in DEPARTMENTS]
    relevant = sorted(
        (d for d in departments if not d["is_primary"] and d["potentially_relevant"]),
        key=lambda d: (RELEVANCE_ORDER.index(d["relevance"]), -d["supported_possible_impacts"]),
    )
    counts = {str(c): sum(1 for i in items if i["finding_class"] is c) for c in CLASS_ORDER}
    facilities = [
        {
            "finding_id": i["finding_id"],
            "name": i["subject"]["name"],
            "category": i["subject"]["category"],
            "distance_meters": i["relationship"]["distance_meters"],
            "critical": i["critical_facility"],
            "sensitive": i["sensitive_facility"],
            "data_source": i["subject"]["data_source"],
            "simulated": i["subject"]["simulated"],
        }
        for i in items
        if i["subject"] and i["subject"]["entity_type"] == "PLACE"
    ]
    entities = [e for i in items for e in (i["subject"], i["related"]) if e]
    simulated = sorted({e["reference"] for e in entities if e["simulated"]})
    notes = list(NOTES)
    if simulated:
        notes.append(
            f"{len(simulated)} record(s) are SIMULATED sample data and do not exist in reality: "
            + ", ".join(simulated[:MAX_LISTED])
            + ("..." if len(simulated) > MAX_LISTED else "")
        )
    uses_osm = any(e["data_source"] == sources.OPENSTREETMAP for e in entities)

    return {
        "version": VERSION,
        "incident": {
            "incident_id": incident["entity_id"],
            "reference": incident["reference"],
            "title": incident["name"],
            "category": str(incident["category"]),
            "department": primary,
            "reliability_status": _reliability(incident)[0],
            "location_available": bool(location),
        },
        "primary_department": primary,
        "relevant_departments": [
            {k: d[k] for k in ("department", "name", "relevance", "strongest_evidence", "reason")}
            for d in relevant
        ],
        "departments": departments,
        "findings": items,
        "critical_facilities": facilities,
        "counts": counts,
        "data_basis": {
            "real_records": len({e["reference"] for e in entities if not e["simulated"]}),
            "simulated_records": len(simulated),
            "by_data_source": _count(e["data_source"] for e in _unique(entities)),
        },
        "search": {
            "asset_radius_m": data.first_order.get("search", {}).get("asset_radius_m"),
            "place_radius_m": data.first_order.get("search", {}).get("place_radius_m"),
            "max_dependency_depth": data.cascade.get("max_depth"),
            "dependency_config_entries": len(data.dependencies),
            "rules_evaluated": list(data.cascade.get("rules_evaluated", [])),
        },
        "summary": _summary(incident["reference"], primary, relevant, counts, items),
        "attribution": sources.OSM_ATTRIBUTION if uses_osm else None,
        "notes": notes,
    }


# ------------------------------------------------------------------------- finding builders


def _spatial(findings: _Findings, impacts: list[dict[str, Any]]) -> dict[Any, str]:
    """One SPATIAL_PROXIMITY finding per nearby asset or place. Returns entity_id -> id."""
    ids: dict[Any, str] = {}
    for impact in impacts:
        if impact["source"] != "GIS":
            continue
        entity = entity_ref(impact["entity"], impact["department"])
        place = entity["entity_type"] == "PLACE"
        inside = impact["relationship"] == RelationshipType.WITHIN_AFFECTED_AREA
        distance = impact["distance_meters"]
        where = (
            "is inside the incident's drawn area"
            if inside
            else f"is about {distance:.0f} m from the incident"
        )
        kind = entity["category"].replace("_", " ").lower()
        if place:
            statement = (
                f"{_label(entity)}, a {kind}, {where}. Proximity only: access or services may "
                "need checking; nothing says it is affected."
            )
        else:
            statement = (
                f"{_label(entity)}, {kind} of {_dept_name(entity['department'])}, {where}. "
                "Proximity only: it is not known to be connected to the incident or to any "
                "other asset."
            )
        evidence = [_evidence("GIS_MEASUREMENT", text, entity["data_source"]) for text in
                    impact["evidence"]]  # fmt: skip
        if impact["status"] is ImpactStatus.CONFIRMED:
            evidence.append(
                _evidence(
                    "GIS_MEASUREMENT",
                    "The incident is verified and its drawn area covers this asset "
                    "(spatial overlap; condition of the asset not verified).",
                )
            )
        ids[entity["entity_id"]] = findings.add(
            F.SPATIAL_PROXIMITY,
            departments=[entity["department"]],
            subject=entity,
            relationship={
                "type": str(impact["relationship"]),
                "basis": RelationshipBasis.SPATIAL,
                "distance_meters": distance,
                "path": impact["path"],
            },
            statement=statement,
            evidence=evidence,
            verification_action=impact["verification_action"],
            critical_facility=place and entity["category"] in {str(c) for c in CRITICAL_PLACES},
            sensitive_facility=place and entity["category"] in {str(c) for c in SENSITIVE_PLACES},
        )
    return ids


def _dependencies(
    findings: _Findings, chains: list[dict[str, Any]], spatial: dict[Any, str]
) -> dict[tuple[str, str, str], str]:
    """Each declared dependency step once (VERIFIED_DEPENDENCY or UNKNOWN), then one
    POSSIBLE_IMPACT per chain end. Returns (dependent, supplier, type) -> finding id."""
    steps: dict[tuple[str, str, str], str] = {}
    for chain in chains:
        path_ids = []
        for step in chain["steps"]:
            dependent, supplier = entity_ref(step["dependent"]), entity_ref(step["depends_on"])
            key = (dependent["reference"], supplier["reference"], step["dependency_type"])
            if key not in steps:
                steps[key] = _dependency_finding(findings, step, dependent, supplier)
            path_ids.append(steps[key])

        first = entity_ref(chain["records"][0])
        target = entity_ref(chain["entity"])
        records = [entity_ref(r) for r in chain["records"]]
        verified = chain["basis"] is RelationshipBasis.CONFIRMED
        supported = verified and not any(_weak(r) for r in records)
        route = " -> ".join(r["reference"] for r in records)
        start = spatial.get(first["entity_id"])
        reasons = []
        if not verified:
            reasons.append(f"a dependency in the chain is {chain['basis']}, not verified")
        if any(r["simulated"] for r in records):
            reasons.append("it involves SIMULATED sample assets")
        elif any(_weak(r) for r in records):
            reasons.append("it rests on outdated or unknown-quality records")
        findings.add(
            F.POSSIBLE_IMPACT,
            departments=[target["department"]],
            subject=target,
            related=first,
            relationship={
                "type": RelationshipType.DEPENDS_ON_NEARBY_ASSET,
                "basis": chain["basis"],
                "distance_meters": None,
                "path": [r["reference"] for r in records],
                "depth": chain["depth"],
            },
            support_level="SUPPORTED" if supported else "UNVERIFIED",
            statement=f"If {_label(first)} is affected by the incident, {_label(target)} "
            f"({_dept_name(target['department'])}) may be affected: it depends on it through "
            f"{chain['depth']} declared step(s) ({route}, supplier first). {first['name']} is "
            "only near the incident; whether it is affected is not established."
            + (f" Not supported by verified data: {'; '.join(reasons)}." if reasons else ""),
            evidence=[_evidence("DEPENDENCY_CONFIG", text) for text in chain["evidence"]],
            supporting=[*([start] if start else []), *path_ids],
            verification_action=(
                f"Ask {_dept_name(target['department'])} whether {target['name']} is operating "
                "normally."
                if supported
                else f"Confirm with {_dept_name(target['department'])} whether {target['name']} "
                f"really depends on {first['name']} before acting on this."
            ),
        )
    return steps


def _links_between_nearby(data: CoordinationInput) -> list[dict[str, Any]]:
    """Declared dependencies between two assets that are both near the incident, as one-step
    chains. The cascade follows only dependents that are not already nearby; these links are
    exactly where a verified dependency must be told apart from mere proximity."""
    nearby = {i["entity_id"]: i for i in data.first_order.get("nearby_infrastructure", [])}
    declared = {(d.dependent, d.depends_on, d.dependency_type): d for d in data.dependencies}
    chains = []
    links = [
        *data.first_order.get("confirmed_dependencies", []),
        *data.first_order.get("unconfirmed_dependencies", []),
    ]
    for link in links:
        dependent = nearby.get(link["dependent_entity_id"])
        supplier = nearby.get(link["depends_on_entity_id"])
        if dependent is None or supplier is None:
            continue  # a dependent further away: the cascade's chains cover it
        key = (link["dependent_reference"], link["depends_on_reference"], link["dependency_type"])
        dependency = declared.get(key)
        basis = RelationshipBasis(link["basis"])
        evidence = link["evidence"] if basis is RelationshipBasis.CONFIRMED else None
        chains.append(
            {
                "entity": dependent,
                "records": [supplier, dependent],
                "basis": basis,
                "depth": 1,
                "evidence": [
                    f"{key[0]} {key[2]} depends on {key[1]} ({basis}"
                    + (f"; evidence: {evidence}" if evidence else "")
                    + "). Both are near the incident."
                ],
                "steps": [
                    {
                        "dependent": dependent,
                        "depends_on": supplier,
                        "dependency_type": key[2],
                        "declared_basis": dependency.basis if dependency else basis,
                        "basis": basis,
                        "evidence": evidence,
                        "note": dependency.note if dependency else None,
                    }
                ],
            }
        )
    return chains


def _dependency_finding(
    findings: _Findings,
    step: dict[str, Any],
    dependent: dict[str, Any],
    supplier: dict[str, Any],
) -> str:
    basis: RelationshipBasis = step["basis"]
    kind = step["dependency_type"]
    relationship = {
        "type": RelationshipType.DEPENDS_ON,
        "basis": basis,
        "declared_basis": step["declared_basis"],
        "dependency_type": kind,
        "distance_meters": None,
        "path": [supplier["reference"], dependent["reference"]],
    }
    detail = (
        f"Declared in the dependency configuration: {dependent['reference']} {kind} depends on "
        f"{supplier['reference']}; declared {step['declared_basis']}, used as {basis}"
        + (f"; evidence: {step['evidence']}" if step["evidence"] else "; no evidence reference")
        + (f". Note: {step['note']}" if step["note"] else "")
        + "."
    )
    evidence = [_evidence("DEPENDENCY_CONFIG", detail)]
    for entity in (dependent, supplier):
        if not entity["simulated"] and _weak(entity):
            evidence.append(
                _evidence(
                    "DATA_RELIABILITY",
                    f"{entity['reference']} reliability is {entity['reliability_status']}.",
                    entity["data_source"],
                )
            )
    departments = [dependent["department"], supplier["department"]]
    if basis is RelationshipBasis.CONFIRMED:
        return findings.add(
            F.VERIFIED_DEPENDENCY,
            departments=departments,
            subject=dependent,
            related=supplier,
            relationship=relationship,
            statement=f"{_label(dependent)} ({_dept_name(dependent['department'])}) has a "
            f"verified {kind} dependency on {_label(supplier)} "
            f"({_dept_name(supplier['department'])}), evidence: {step['evidence']}.",
            evidence=evidence,
        )
    simulated = basis is RelationshipBasis.SIMULATED
    return findings.add(
        F.UNKNOWN,
        unknown_reason=U.SIMULATED_DEPENDENCY if simulated else U.DEPENDENCY_NOT_VERIFIED,
        departments=departments,
        subject=dependent,
        related=supplier,
        relationship=relationship,
        statement=(
            f"The {kind} dependency of {_label(dependent)} on {_label(supplier)} is between "
            "SIMULATED sample assets: it is not a real relationship."
            if simulated
            else f"{_label(dependent)} is declared to depend on {_label(supplier)} ({kind}) "
            "without an evidence reference: whether they are connected is not verified."
        )
        + (" Declared CONFIRMED, downgraded." if step["declared_basis"] is not basis else ""),
        evidence=evidence,
        verification_action=None
        if simulated
        else f"Ask {_dept_name(dependent['department'])} for the record that confirms this "
        "dependency.",
    )


def _rules(findings: _Findings, impacts: list[dict[str, Any]], spatial: dict[Any, str]) -> None:
    """Cross-department rules: POSSIBLE_IMPACT when the report mentions the condition,
    UNKNOWN when it does not."""
    for impact in impacts:
        if impact["source"] != "RULE":
            continue
        near = spatial.get(impact["entity"]["entity_id"])
        # The trigger asset as described by its proximity finding (with its department).
        entity = findings.by_id[near]["subject"] if near else entity_ref(impact["entity"])
        target = impact["department"]
        rule = _RULE_ACTIONS.get(impact["rule_id"])
        relationship = {
            "type": "CROSS_DEPARTMENT_RULE",
            "basis": RelationshipBasis.SPATIAL,
            "rule_id": impact["rule_id"],
            "distance_meters": impact["distance_meters"],
            "path": impact["path"],
        }
        # Cascade rule evidence: the proximity of the trigger asset, then the report check.
        gis, *report = impact["evidence"]
        evidence = [
            _evidence("RULE", f"Rule {impact['rule_id']}."),
            _evidence("GIS_MEASUREMENT", gis, entity["data_source"]),
            *(_evidence("REPORT_TEXT", text) for text in report),
        ]
        supporting = [near] if near else []
        if impact["status"] is ImpactStatus.UNKNOWN:
            condition = ", ".join(rule.condition_keywords[:4]) if rule else "the condition"
            findings.add(
                F.UNKNOWN,
                unknown_reason=U.CONDITION_NOT_REPORTED,
                departments=[target],
                subject=entity,
                relationship=relationship,
                statement=f"{impact['explanation']} The report does not mention the condition "
                f"(e.g. {condition}), so whether {_dept_name(target)} is affected is unknown.",
                evidence=evidence,
                supporting=supporting,
                verification_action=impact["verification_action"],
            )
            continue
        supported = impact["status"] in (ImpactStatus.CONFIRMED, ImpactStatus.POTENTIAL)
        findings.add(
            F.POSSIBLE_IMPACT,
            departments=[target],
            subject=entity,
            relationship=relationship,
            support_level="SUPPORTED" if supported else "UNVERIFIED",
            statement=f"Possible impact on {_dept_name(target)}: {impact['explanation']} "
            "Based on proximity and the reported condition; no physical connection is assumed."
            + (
                ""
                if supported
                else " The asset record is SIMULATED, outdated or of unknown "
                "quality, so this is not supported by verified data."
            ),  # fmt: skip
            evidence=evidence,
            supporting=supporting,
            verification_action=impact["verification_action"],
        )


def _unknowns(
    findings: _Findings,
    data: CoordinationInput,
    spatial: dict[Any, str],
    dependency_ids: dict[tuple[str, str, str], str],
) -> None:
    omitted = data.cascade.get("omitted_relationships", 0)
    if omitted:
        findings.add(
            F.UNKNOWN,
            unknown_reason=U.RELATIONSHIP_NOT_VISIBLE,
            statement=f"{omitted} declared dependenc(ies) involve assets outside your access "
            "or not in the database. They are not shown and were not followed, so impacts "
            "through them are unknown.",
            evidence=[_evidence("ACCESS", f"{omitted} declared relationship(s) omitted.")],
            verification_action="A central administrator can run the check with city-wide access.",
        )

    declared = {d.dependent for d in data.dependencies} | {d.depends_on for d in data.dependencies}
    nearby = [
        i["subject"]
        for i in findings.items
        if i["finding_class"] is F.SPATIAL_PROXIMITY and i["subject"]["entity_type"] != "PLACE"
    ]
    undeclared = [a for a in nearby if a["reference"] not in declared]
    if undeclared:
        refs = [a["reference"] for a in undeclared]
        findings.add(
            F.UNKNOWN,
            unknown_reason=U.NO_DEPENDENCY_DATA,
            departments=sorted({a["department"] for a in undeclared if a["department"]}),
            statement=f"{len(undeclared)} of the {len(nearby)} nearby asset(s) have no declared "
            "dependencies. What they supply or depend on is unknown; they are not treated as "
            "connected to each other or to the incident because they are close.",
            evidence=[
                _evidence(
                    "DEPENDENCY_CONFIG",
                    "No dependency configured for: "
                    + ", ".join(refs[:MAX_LISTED])
                    + ("..." if len(refs) > MAX_LISTED else ""),
                )
            ],
            supporting=[spatial[a["entity_id"]] for a in undeclared if a["entity_id"] in spatial],
        )

    for code in DEPARTMENTS:
        if not sum(data.coverage.get(code, {}).values()):
            findings.add(
                F.UNKNOWN,
                unknown_reason=U.NO_MAPPED_DATA,
                departments=[code],
                statement=f"No {_dept_name(code)} infrastructure is mapped in the data you can "
                "access, so its assets near the incident, and their connections, are unknown. "
                "Absence of data is not absence of assets.",
                evidence=[_evidence("DATASET_COVERAGE", f"0 visible {code} assets city-wide.")],
                verification_action=f"Ask {_dept_name(code)} whether they have assets near the "
                "incident.",
            )


# -------------------------------------------------------------------------- departments


def _department(
    code: str, primary: str, items: list[dict[str, Any]], coverage: dict[str, dict[str, int]]
) -> dict[str, Any]:
    mine = [i for i in items if code in i["departments"]]
    counts = {str(c): sum(1 for i in mine if i["finding_class"] is c) for c in CLASS_ORDER}
    by_source = coverage.get(code, {})
    visible = sum(by_source.values())
    simulated_assets = by_source.get(sources.SIMULATED, 0)
    supported = sum(
        1
        for i in mine
        if i["finding_class"] is F.POSSIBLE_IMPACT and i["support_level"] == "SUPPORTED"
    )
    strongest = next((str(c) for c in CLASS_ORDER if counts[str(c)]), "NONE")
    reasons = _reasons(mine, counts, supported)
    if code == primary:
        relevance = "PRIMARY"
        reasons.insert(0, "The incident is reported to this department.")
    elif counts[str(F.POSSIBLE_IMPACT)]:
        relevance = "POTENTIALLY_AFFECTED"
    elif counts[str(F.VERIFIED_DEPENDENCY)]:
        relevance = "LINKED_BY_DEPENDENCY"
    elif counts[str(F.SPATIAL_PROXIMITY)]:
        relevance = "NEARBY_ONLY"
    elif counts[str(F.UNKNOWN)]:
        relevance = "UNDETERMINED"
    else:
        relevance = "NOT_INDICATED"
        reasons.append(
            "Nothing of this department was found near the incident or through declared "
            "dependencies. Mapped data may be incomplete."
        )
    return {
        "department": code,
        "name": _dept_name(code),
        "is_primary": code == primary,
        "relevance": relevance,
        "potentially_relevant": relevance != "NOT_INDICATED",
        "strongest_evidence": strongest,
        "reason": reasons[0],
        "reasons": reasons,
        "counts": counts,
        "supported_possible_impacts": supported,
        "finding_ids": [i["finding_id"] for i in mine],
        "data_coverage": {
            "visible_assets": visible,
            "real_assets": visible - simulated_assets,
            "simulated_assets": simulated_assets,
        },
    }


def _reasons(mine: list[dict[str, Any]], counts: dict[str, int], supported: int) -> list[str]:
    reasons = []
    if counts[str(F.POSSIBLE_IMPACT)]:
        reasons.append(
            f"{counts[str(F.POSSIBLE_IMPACT)]} possible impact(s), {supported} supported by "
            "real data."
        )
    if counts[str(F.VERIFIED_DEPENDENCY)]:
        reasons.append(
            f"{counts[str(F.VERIFIED_DEPENDENCY)]} verified dependenc(ies) involve its assets."
        )
    if counts[str(F.SPATIAL_PROXIMITY)]:
        reasons.append(
            f"{counts[str(F.SPATIAL_PROXIMITY)]} of its asset(s) near the incident (proximity "
            "only, not evidence of impact)."
        )
    unknown = [i for i in mine if i["finding_class"] is F.UNKNOWN]
    for reason in dict.fromkeys(str(i["unknown_reason"]) for i in unknown):
        n = sum(1 for i in unknown if str(i["unknown_reason"]) == reason)
        reasons.append(f"{n} unknown: {reason.replace('_', ' ').lower()}.")
    return reasons


def _summary(
    reference: str,
    primary: str,
    relevant: list[dict[str, Any]],
    counts: dict[str, int],
    items: list[dict[str, Any]],
) -> str:
    supported = sum(
        1
        for i in items
        if i["finding_class"] is F.POSSIBLE_IMPACT and i["support_level"] == "SUPPORTED"
    )
    others = ", ".join(f"{d['name']} ({d['relevance']})" for d in relevant) if relevant else "none"
    return (
        f"Cross-department check for {reference} (primary: {_dept_name(primary)}). "
        f"Other departments potentially relevant: {others}. "
        f"{counts[str(F.VERIFIED_DEPENDENCY)]} verified dependenc(ies), "
        f"{counts[str(F.SPATIAL_PROXIMITY)]} nearby asset(s) or facilit(ies) (proximity only), "
        f"{counts[str(F.POSSIBLE_IMPACT)]} possible impact(s) ({supported} supported by real "
        f"data), {counts[str(F.UNKNOWN)]} unknown(s)."
    )


def _unique(entities: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return list({e["reference"]: e for e in entities}.values())


def _count(values: Iterable[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items()))
