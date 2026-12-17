"""Rule-based incident classification (deterministic, no AI).

1. The reported incident type, when it maps to a category (the mobile app's category IDs,
   e.g. WATER_PIPELINE_LEAKAGE, or a category code itself).
2. Otherwise keywords in the title and description: the category with the most matches wins;
   ties go to the reported department's category; no match -> UNKNOWN.

The keyword scan always runs, so a report whose text points elsewhere than its type is noted.
"""

import re
from dataclasses import dataclass, field

from app.models.enums import DepartmentCode, IncidentCategory

C, D = IncidentCategory, DepartmentCode
UNKNOWN = "UNKNOWN"

CATEGORY_DEPARTMENT: dict[IncidentCategory, DepartmentCode] = {
    C.PIPELINE_LEAKAGE: D.WATER,
    C.WATER_SUPPLY_DISRUPTION: D.WATER,
    C.DRAINAGE_BLOCKAGE: D.WATER,
    C.WATER_QUALITY_ISSUE: D.WATER,
    C.ROAD_DAMAGE: D.ROADS_TRAFFIC,
    C.ROAD_EXCAVATION: D.ROADS_TRAFFIC,
    C.TRAFFIC_DISRUPTION: D.ROADS_TRAFFIC,
    C.TRAFFIC_SIGNAL_FAULT: D.ROADS_TRAFFIC,
    C.POWER_DISRUPTION: D.ELECTRICITY,
    C.ELECTRICAL_INFRASTRUCTURE_DAMAGE: D.ELECTRICITY,
    C.ELECTRICAL_MAINTENANCE: D.ELECTRICITY,
    C.STREETLIGHT_FAULT: D.ELECTRICITY,
    C.WASTE_OVERFLOW: D.WASTE_MANAGEMENT,
    C.COLLECTION_DISRUPTION: D.WASTE_MANAGEMENT,
    C.WASTE_FACILITY_ISSUE: D.WASTE_MANAGEMENT,
}

# Incident types sent by the mobile app (constants/categories.ts), upper-cased by the API.
INCIDENT_TYPE_CATEGORY: dict[str, IncidentCategory] = {
    "WATER_PIPELINE_LEAKAGE": C.PIPELINE_LEAKAGE,
    "WATER_SUPPLY_DISRUPTION": C.WATER_SUPPLY_DISRUPTION,
    "WATER_DRAINAGE_ISSUE": C.DRAINAGE_BLOCKAGE,
    "WATER_CONTAMINATION": C.WATER_QUALITY_ISSUE,
    "ROADS_DAMAGE": C.ROAD_DAMAGE,
    "ROADS_BLOCKAGE": C.TRAFFIC_DISRUPTION,
    "ROADS_TRAFFIC_DISRUPTION": C.TRAFFIC_DISRUPTION,
    "ROADS_SIGNAL_FAULT": C.TRAFFIC_SIGNAL_FAULT,
    "ROADS_EXCAVATION": C.ROAD_EXCAVATION,
    "POWER_OUTAGE": C.POWER_DISRUPTION,
    "POWER_CABLE_ISSUE": C.ELECTRICAL_INFRASTRUCTURE_DAMAGE,
    "POWER_TRANSFORMER_ISSUE": C.ELECTRICAL_INFRASTRUCTURE_DAMAGE,
    "POWER_STREETLIGHT_FAULT": C.STREETLIGHT_FAULT,
    "POWER_MAINTENANCE": C.ELECTRICAL_MAINTENANCE,
    "WASTE_GARBAGE_OVERFLOW": C.WASTE_OVERFLOW,
    "WASTE_ACCUMULATION": C.WASTE_OVERFLOW,
    "WASTE_COLLECTION_DELAY": C.COLLECTION_DISRUPTION,
    "WASTE_ROUTE_BLOCKAGE": C.COLLECTION_DISRUPTION,
    **{category.value: category for category in IncidentCategory},
}

# Word-start patterns (a stem like "excavat" also matches "excavation").
KEYWORDS: dict[IncidentCategory, tuple[str, ...]] = {
    C.PIPELINE_LEAKAGE: ("leak", "burst", "pipe", "water main", "gushing", "seepage"),
    C.WATER_SUPPLY_DISRUPTION: (
        "no water",
        "water supply",
        "low pressure",
        "no supply",
        "dry tap",
    ),
    C.DRAINAGE_BLOCKAGE: ("drain", "clogged", "sewer", "manhole", "waterlog", "stagnant"),
    C.WATER_QUALITY_ISSUE: ("contaminat", "dirty water", "muddy water", "discolo", "foul smell"),
    C.ROAD_DAMAGE: ("pothole", "crack", "cave-in", "sinkhole", "road damage", "damaged road"),
    C.ROAD_EXCAVATION: ("excavat", "digging", "dug up", "trench", "road cutting"),
    C.TRAFFIC_DISRUPTION: ("traffic", "congestion", "jam", "obstruct", "diversion", "blocked"),
    C.TRAFFIC_SIGNAL_FAULT: ("signal", "traffic light"),
    C.POWER_DISRUPTION: (
        "power cut",
        "outage",
        "no power",
        "blackout",
        "power failure",
        "tripped",
        "no electricity",
    ),
    C.ELECTRICAL_INFRASTRUCTURE_DAMAGE: (
        "transformer",
        "cable",
        "live wire",
        "wire",
        "electric pole",
        "spark",
        "short circuit",
        "electrocut",
    ),
    C.ELECTRICAL_MAINTENANCE: ("maintenance", "scheduled shutdown", "planned shutdown"),
    C.STREETLIGHT_FAULT: ("streetlight", "street light", "lamp post"),
    C.WASTE_OVERFLOW: ("garbage", "overflow", "bins?\\b", "dumping", "litter", "trash", "rubbish"),
    C.COLLECTION_DISRUPTION: ("not collected", "collection", "missed pickup", "garbage truck"),
    C.WASTE_FACILITY_ISSUE: ("transfer station", "landfill", "compost", "dump yard"),
}
_PATTERNS = {
    category: [(kw, re.compile(rf"\b{kw}", re.IGNORECASE)) for kw in words]
    for category, words in KEYWORDS.items()
}


@dataclass(frozen=True, slots=True)
class Classification:
    category: IncidentCategory | None  # None means UNKNOWN
    department: DepartmentCode | None
    source: str  # INCIDENT_TYPE, KEYWORDS or NONE
    matched_keywords: list[str] = field(default_factory=list)
    explanation: str = ""
    notes: list[str] = field(default_factory=list)

    @property
    def label(self) -> str:
        return self.category.value if self.category else UNKNOWN


def keyword_scores(text: str) -> dict[IncidentCategory, list[str]]:
    scores: dict[IncidentCategory, list[str]] = {}
    for category, patterns in _PATTERNS.items():
        hits = [kw.replace("s?\\b", "") for kw, pattern in patterns if pattern.search(text)]
        if hits:
            scores[category] = hits
    return scores


def classify(
    *,
    incident_type: str | None,
    title: str,
    description: str,
    reported_department: DepartmentCode | str | None,
) -> Classification:
    text = f"{title}\n{description}"
    scores = keyword_scores(text)
    notes: list[str] = []
    by_type = INCIDENT_TYPE_CATEGORY.get((incident_type or "").strip().upper())

    if by_type is not None:
        category, source = by_type, "INCIDENT_TYPE"
        matched = scores.get(category, [])
        explanation = f"Reported incident type {incident_type} maps to {category.value}."
        if matched:
            explanation += f" The text agrees (keywords: {', '.join(matched)})."
        strongest = max(scores.items(), key=lambda item: len(item[1]), default=None)
        if strongest and strongest[0] != category and len(strongest[1]) > len(matched):
            notes.append(
                f"The text points more to {strongest[0].value} "
                f"(keywords: {', '.join(strongest[1])}); review the classification."
            )
    elif scores:
        best = max(len(hits) for hits in scores.values())
        tied = [c for c, hits in scores.items() if len(hits) == best]
        own = [c for c in tied if CATEGORY_DEPARTMENT[c] == reported_department]
        category = (own or tied)[0]
        source, matched = "KEYWORDS", scores[category]
        explanation = (
            f"Incident type {incident_type or 'not given'} is not a known category; keywords "
            f"in the report ({', '.join(matched)}) point to {category.value}."
        )
        if len(tied) > 1:
            notes.append(
                "Keywords also match "
                + ", ".join(c.value for c in tied if c != category)
                + "; review the classification."
            )
    else:
        return Classification(
            category=None,
            department=None,
            source="NONE",
            explanation="Neither the incident type nor the report text matches a known category.",
            notes=["Category UNKNOWN: an administrator should classify this incident."],
        )

    department = CATEGORY_DEPARTMENT[category]
    if reported_department and department != reported_department:
        notes.append(
            f"The category belongs to {department.value}, but the incident was reported to "
            f"{reported_department}."
        )
    return Classification(category, department, source, matched, explanation, notes)
