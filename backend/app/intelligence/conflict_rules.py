"""Planned-work conflict rules: deterministic, no database, no AI.

Two scheduled or ongoing works conflict when they clash in time AND share something:

    time        SCHEDULE_OVERLAP   both under way at the same time
                SCHEDULE_SEQUENCE  surface work first, excavation later at the same place
    place       LOCATION_OVERLAP   work zones / GPS points overlap or are very close
                SAME_ROAD          on the same mapped road
                SERVICE_AREA       the same declared service interruption nearby
    assets      SHARED_INFRASTRUCTURE     the same asset
                DEPENDENT_INFRASTRUCTURE  assets linked by a declared dependency

Every ground is CONFIRMED (rests on recorded data) or POTENTIAL. The conflict is CONFIRMED only
when the recorded schedules overlap and another ground is confirmed. What can confirm:

* drawn work zones that intersect, or a recorded GPS point inside the other work's zone;
* an asset code named in BOTH works' records (the works say they involve that asset);
* a CONFIRMED dependency (evidence reference, real assets) between assets the works name,
  where the work on the supplier declares the interruption of that supply.

Proximity never confirms an infrastructure ground: an asset near a work, or even inside its
drawn zone, is only spatially associated with it (a zone over a buried pipe does not mean the
work touches the pipe), and two nearby assets are never treated as connected. Simulated data and
ASSUMED dependencies never confirm anything. Service areas are POTENTIAL only: no supply-zone
boundaries are held.
"""

import hashlib
import json
import re
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from app.gis import sources
from app.intelligence.decision_rules import (
    DISRUPTIVE_REQUIREMENTS,
    EXCAVATION_WORDS,
    SURFACE_WORDS,
    department_name,
    mentions,
)
from app.models.enums import (
    AssetCategory,
    ConflictCertainty,
    ConflictType,
    CoordinationRequirement,
    PlannedWorkStatus,
    RelationshipBasis,
    Severity,
)

VERSION = "1.0"
CONFIRMED, POTENTIAL = ConflictCertainty.CONFIRMED, ConflictCertainty.POTENTIAL
T = ConflictType
R = CoordinationRequirement
TIME_TYPES = {T.SCHEDULE_OVERLAP, T.SCHEDULE_SEQUENCE}

# How a work is associated with an asset.
DECLARED = "DECLARED"  # the work's record names the asset code
INSIDE_ZONE = "INSIDE_ZONE"  # the asset intersects the work's drawn zone
NEAR = "NEAR"  # within the search radius of the work's zone or GPS point
ESTABLISHED = {DECLARED}

ROAD_REQUIREMENTS = {R.ROAD_CLOSURE, R.TRAFFIC_DIVERSION}
SERVICE_REQUIREMENTS = {R.WATER_INTERRUPTION, R.POWER_SHUTDOWN, R.WASTE_COLLECTION_CHANGE}
# The interruption that cuts a declared dependency's supply.
SUPPLY_INTERRUPTION: dict[str, set[str]] = {
    "POWER_SUPPLY": {R.POWER_SHUTDOWN},
    "WATER_SUPPLY": {R.WATER_INTERRUPTION},
    "ACCESS": {R.ROAD_CLOSURE, R.TRAFFIC_DIVERSION},
}
COMMITTED = {PlannedWorkStatus.APPROVED, PlannedWorkStatus.IN_PROGRESS}
_CODE = re.compile(r"\b[A-Z0-9]+(?:-[A-Z0-9]+)+\b")
_UNNAMED = re.compile(r"^(unnamed|unknown|road|street|lane)\b", re.IGNORECASE)

PROXIMITY_NOTE = (
    "Distance alone is never treated as proof of an infrastructure conflict: assets near a "
    "work, or inside its drawn zone, are only spatially associated with it, and nearby assets "
    "are never assumed to be connected."
)
ALTERNATIVE_CAVEATS = [
    "A recommendation only: no planned work is changed. Its department must agree and update "
    "the schedule.",
    "Checked only against planned works recorded in Urban ATC that share a location, road, "
    "service area or infrastructure with the work. Crews, permits, weather and events are not "
    "checked.",
]


@dataclass(frozen=True, slots=True)
class ConflictSettings:
    candidate_radius_m: float = 1000.0  # pairs compared at all
    location_radius_m: float = 50.0  # GPS points this close may be the same site
    road_match_m: float = 25.0  # a work this close to a road is on it
    asset_radius_m: float = 50.0  # assets associated with a work by proximity
    service_radius_m: float = 500.0  # same declared interruption this close
    imminent: timedelta = timedelta(days=7)
    buffer: timedelta = timedelta(days=1)  # between rescheduled works
    min_lead: timedelta = timedelta(hours=24)  # no alternative starts sooner than this
    horizon: timedelta = timedelta(days=180)  # how far ahead slots are searched


DEFAULT_SETTINGS = ConflictSettings()


@dataclass(frozen=True, slots=True)
class WorkFacts:
    id: uuid.UUID
    reference: str
    title: str
    text: str  # title, description, work type and location description
    work_type: str
    department: str
    status: PlannedWorkStatus
    start: datetime
    end: datetime
    requirements: frozenset[str] = frozenset()
    has_point: bool = False
    has_zone: bool = False
    location: dict[str, float] | None = None
    department_id: uuid.UUID | None = None
    submitted_by: uuid.UUID | None = None
    # Asset codes named anywhere in the record (declared_codes), looked up by the service.
    asset_codes: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class PairGeometry:
    """Measured by PostGIS between two works' zones (or GPS points)."""

    distance_m: float | None = None
    zones_intersect: bool | None = None
    a_point_in_b_zone: bool | None = None
    b_point_in_a_zone: bool | None = None


@dataclass(frozen=True, slots=True)
class AssetLink:
    """An asset associated with one work, and how."""

    asset_id: uuid.UUID
    reference: str
    name: str | None
    category: str
    department: str
    data_source: str
    association: str  # DECLARED, INSIDE_ZONE or NEAR
    distance_m: float | None = None

    @property
    def simulated(self) -> bool:
        return self.data_source == sources.SIMULATED


@dataclass(frozen=True, slots=True)
class DependencyLink:
    """A declared dependency (dependency graph DEPENDS_ON edge) between two assets."""

    dependent_id: uuid.UUID
    supplier_id: uuid.UUID
    dependency_type: str
    basis: RelationshipBasis
    evidence: str | None = None


@dataclass(slots=True)
class Ground:
    type: ConflictType
    certainty: ConflictCertainty
    basis: str
    explanation: str
    evidence: list[str] = field(default_factory=list)
    not_confirmed_because: list[str] = field(default_factory=list)
    caveats: list[str] = field(default_factory=list)
    assets: list[dict[str, Any]] = field(default_factory=list)
    dependency: dict[str, Any] | None = None

    def as_dict(self) -> dict[str, Any]:
        kinds = {a["data_source"] == sources.SIMULATED for a in self.assets}
        data_basis = (
            None
            if not kinds
            else "MIXED"
            if len(kinds) == 2
            else ("SIMULATED" if True in kinds else "REAL")
        )
        return {
            "type": self.type.value,
            "certainty": self.certainty.value,
            "basis": self.basis,
            "explanation": self.explanation,
            "evidence": self.evidence,
            "not_confirmed_because": self.not_confirmed_because,
            "caveats": self.caveats,
            "data_basis": data_basis,
            "assets": self.assets,
            "dependency": self.dependency,
        }


# ----------------------------------------------------------------------------- helpers


def end_known(work: WorkFacts, now: datetime) -> bool:
    """False for a work still IN_PROGRESS after its planned end: its real end is unknown."""
    return not (work.status == PlannedWorkStatus.IN_PROGRESS and work.end <= now)


def is_active(work: WorkFacts, now: datetime) -> bool:
    """Scheduled (end still ahead) or ongoing. Closed works are filtered out before."""
    return work.status == PlannedWorkStatus.IN_PROGRESS or work.end > now


def movable(work: WorkFacts, now: datetime) -> bool:
    """Not started yet, so its schedule can still change."""
    return work.status != PlannedWorkStatus.IN_PROGRESS and work.start > now


def excavates(work: WorkFacts) -> bool:
    return bool(mentions(work.text.replace("_", " "), EXCAVATION_WORDS))


def resurfaces(work: WorkFacts) -> bool:
    return bool(mentions(work.text.replace("_", " "), SURFACE_WORDS))


def declared_codes(text: str) -> set[str]:
    """Tokens that look like asset codes (OSM-N123, SIM-WTR-AST-005); looked up afterwards."""
    return set(_CODE.findall(text.upper()))


def _day(value: datetime) -> str:
    return f"{value:%Y-%m-%d %H:%M}"


def _window(work: WorkFacts, now: datetime) -> str:
    if not end_known(work, now):
        return f"since {_day(work.start)}, planned end {_day(work.end)} passed, still in progress"
    return f"{_day(work.start)} to {_day(work.end)}"


def _asset_label(link: AssetLink) -> str:
    label = f"{link.name} ({link.reference})" if link.name else link.reference
    return ("[SIMULATED] " if link.simulated else "") + label


def _association(link: AssetLink, work: WorkFacts) -> str:
    if link.association == DECLARED:
        return f"named in {work.reference}'s record"
    if link.association == INSIDE_ZONE:
        return f"inside {work.reference}'s drawn work zone"
    return f"about {link.distance_m or 0:.0f} m from {work.reference}"


def _asset_dict(a: AssetLink, b: AssetLink | None) -> dict[str, Any]:
    return {
        "id": str(a.asset_id),
        "reference": a.reference,
        "name": a.name,
        "category": a.category,
        "department": a.department,
        "data_source": a.data_source,
        "association_a": a.association,
        "distance_a_m": None if a.distance_m is None else round(a.distance_m, 1),
        "association_b": b.association if b else None,
        "distance_b_m": None if b is None or b.distance_m is None else round(b.distance_m, 1),
    }


def _roads(links: Iterable[AssetLink], settings: ConflictSettings) -> dict[uuid.UUID, AssetLink]:
    return {
        link.asset_id: link
        for link in links
        if link.category == AssetCategory.ROAD
        and (link.association != NEAR or (link.distance_m or 0) <= settings.road_match_m)
    }


def _road_name(link: AssetLink) -> str | None:
    name = (link.name or "").strip()
    if not name or _UNNAMED.match(name):
        return None
    return re.sub(r"\s+", " ", name).casefold()


# ------------------------------------------------------------------------------ time


def time_relation(a: WorkFacts, b: WorkFacts, now: datetime) -> dict[str, Any]:
    """OVERLAP (with start, end or None when an end is unknown) or SEQUENCE (first, second)."""
    known_a, known_b = end_known(a, now), end_known(b, now)
    if known_a and known_b:
        start, end = max(a.start, b.start), min(a.end, b.end)
        if start < end:
            return {"relation": "OVERLAP", "certainty": CONFIRMED, "start": start, "end": end}
        first, second = (a, b) if a.end <= b.start else (b, a)
        return {
            "relation": "SEQUENCE",
            "first": first,
            "second": second,
            "gap": second.start - first.end,
        }
    open_ended = [w for w, known in ((a, known_a), (b, known_b)) if not known]
    known = [w for w, k in ((a, known_a), (b, known_b)) if k]
    return {
        "relation": "OVERLAP",
        "certainty": POTENTIAL,
        "start": max(a.start, b.start),
        "end": known[0].end if known else None,
        "open_ended": open_ended,
    }


def _time_ground(
    a: WorkFacts, b: WorkFacts, relation: dict[str, Any], now: datetime
) -> Ground | None:
    if relation["relation"] == "OVERLAP":
        evidence = [
            f"{a.reference} scheduled {_window(a, now)}.",
            f"{b.reference} scheduled {_window(b, now)}.",
        ]
        if relation["certainty"] is CONFIRMED:
            days = (relation["end"] - relation["start"]).total_seconds() / 86400
            return Ground(
                T.SCHEDULE_OVERLAP,
                CONFIRMED,
                "RECORDED_SCHEDULES_OVERLAP",
                f"The recorded schedules overlap from {_day(relation['start'])} to "
                f"{_day(relation['end'])} ({days:.1f} days).",
                evidence,
            )
        late = ", ".join(w.reference for w in relation["open_ended"])
        return Ground(
            T.SCHEDULE_OVERLAP,
            POTENTIAL,
            "END_DATE_UNKNOWN",
            f"{late} is still IN_PROGRESS after its planned end, so its real end is unknown; "
            "the two works may be under way at the same time.",
            evidence,
            not_confirmed_because=[
                f"The actual end of {late} is not recorded (still in progress after the "
                "planned end)."
            ],
        )
    first, second = relation["first"], relation["second"]
    if not (resurfaces(first) and excavates(second)) or excavates(first):
        return None
    return Ground(
        T.SCHEDULE_SEQUENCE,
        POTENTIAL,
        "EXCAVATION_AFTER_SURFACE_WORK",
        f"Surface work {first.reference} ends {_day(first.end)} and excavation "
        f"{second.reference} starts {_day(second.start)}, "
        f"{relation['gap'].total_seconds() / 86400:.0f} days later: the new surface may be "
        "dug up again.",
        [f"{first.reference}: {first.title}", f"{second.reference}: {second.title}"],
        not_confirmed_because=[
            "The schedules do not overlap; the rework risk depends on both works affecting "
            "the same stretch, which the records do not establish."
        ],
    )


# --------------------------------------------------------------------- spatial grounds


def _location_ground(
    a: WorkFacts, b: WorkFacts, g: PairGeometry, settings: ConflictSettings
) -> Ground | None:
    if g.zones_intersect:
        return Ground(
            T.LOCATION_OVERLAP,
            CONFIRMED,
            "DRAWN_ZONES_INTERSECT",
            f"The drawn work zones of {a.reference} and {b.reference} intersect.",
            ["Work zone geometries recorded on both works (PostGIS ST_Intersects)."],
        )
    if g.a_point_in_b_zone or g.b_point_in_a_zone:
        inside, zone = (a, b) if g.a_point_in_b_zone else (b, a)
        return Ground(
            T.LOCATION_OVERLAP,
            CONFIRMED,
            "POINT_IN_ZONE",
            f"The recorded location of {inside.reference} lies inside the drawn work zone of "
            f"{zone.reference}.",
            [f"GPS point of {inside.reference}; work zone of {zone.reference} (PostGIS)."],
            caveats=["GPS points can be several metres off."],
        )
    if g.distance_m is None or g.distance_m > settings.location_radius_m:
        return None
    if a.has_zone and b.has_zone:
        text = (
            f"The drawn work zones are about {g.distance_m:.0f} m apart: adjoining, not "
            "overlapping as drawn."
        )
        reason = "The drawn zones do not intersect."
    else:
        text = (
            f"The work locations are about {g.distance_m:.0f} m apart and the extent of "
            f"{'the works is' if not (a.has_zone or b.has_zone) else 'one work is'} not "
            "recorded, so they may overlap."
        )
        reason = "Only GPS points are recorded; the extent of the works is unknown."
    return Ground(
        T.LOCATION_OVERLAP,
        POTENTIAL,
        "NEARBY",
        text,
        [f"Distance between the works: {g.distance_m:.0f} m (PostGIS)."],
        not_confirmed_because=[reason],
    )


def _road_ground(
    a: WorkFacts,
    b: WorkFacts,
    links_a: Sequence[AssetLink],
    links_b: Sequence[AssetLink],
    settings: ConflictSettings,
) -> Ground | None:
    roads_a, roads_b = _roads(links_a, settings), _roads(links_b, settings)
    shared = sorted(
        roads_a.keys() & roads_b.keys(),
        key=lambda i: (
            not (roads_a[i].association != NEAR and roads_b[i].association != NEAR),
            roads_a[i].reference,
        ),
    )
    if shared:
        ra, rb = roads_a[shared[0]], roads_b[shared[0]]
        on_road = ra.association != NEAR and rb.association != NEAR
        reasons = []
        if not on_road:
            reasons.append(
                "A work is only near the road (GPS point within "
                f"{settings.road_match_m:g} m), not shown on it by a drawn zone or by name."
            )
        if ra.simulated:
            reasons.append("The road is SIMULATED sample data.")
        return Ground(
            T.SAME_ROAD,
            POTENTIAL if reasons else CONFIRMED,
            "SAME_ROAD_SEGMENT",
            f"Both works are on {_asset_label(ra)}: {_association(ra, a)}; {_association(rb, b)}.",
            [f"Road {ra.reference} ({ra.data_source})."],
            not_confirmed_because=reasons,
            assets=[_asset_dict(ra, rb)],
        )
    if not (a.requirements & ROAD_REQUIREMENTS and b.requirements & ROAD_REQUIREMENTS):
        return None
    names_b = {_road_name(r): r for r in roads_b.values() if _road_name(r)}
    for ra in sorted(roads_a.values(), key=lambda r: r.reference):
        rb = names_b.get(_road_name(ra)) if _road_name(ra) else None
        if rb is None:
            continue
        return Ground(
            T.SAME_ROAD,
            POTENTIAL,
            "SAME_ROAD_NAME",
            f"Both works need a road closure or diversion on '{ra.name}' (segments "
            f"{ra.reference} and {rb.reference}).",
            [f"Road segments {ra.reference} and {rb.reference} share the name '{ra.name}'."],
            not_confirmed_because=[
                "Different mapped segments with the same name: the closures may or may not "
                "affect the same stretch."
            ],
            assets=[_asset_dict(ra, None), _asset_dict(rb, None)],
        )
    return None


def _service_ground(
    a: WorkFacts, b: WorkFacts, g: PairGeometry, settings: ConflictSettings
) -> Ground | None:
    common = sorted(a.requirements & b.requirements & SERVICE_REQUIREMENTS)
    if not common or g.distance_m is None or g.distance_m > settings.service_radius_m:
        return None
    return Ground(
        T.SERVICE_AREA,
        POTENTIAL,
        "SAME_DECLARED_INTERRUPTION",
        f"Both works declare {', '.join(common)} about {g.distance_m:.0f} m apart; they may "
        "interrupt the same service area.",
        [f"Coordination requirements of both works include {', '.join(common)}."],
        not_confirmed_because=[
            "Service-area (supply zone, feeder, collection route) boundaries are not in the "
            "data, so whether the same consumers are affected cannot be confirmed."
        ],
    )


def _shared_grounds(
    a: WorkFacts, b: WorkFacts, links_a: Sequence[AssetLink], links_b: Sequence[AssetLink]
) -> list[Ground]:
    by_b = {link.asset_id: link for link in links_b if link.category != AssetCategory.ROAD}
    grounds = []
    for la in sorted(links_a, key=lambda link: link.reference):
        lb = by_b.get(la.asset_id)
        if lb is None or la.category == AssetCategory.ROAD:
            continue
        reasons = []
        if la.association not in ESTABLISHED or lb.association not in ESTABLISHED:
            reasons.append(
                "Spatial association only: it does not show that both works involve the "
                "asset (neither record names it, or only one does)."
            )
        if la.simulated:
            reasons.append("The asset is SIMULATED sample data.")
        grounds.append(
            Ground(
                T.SHARED_INFRASTRUCTURE,
                POTENTIAL if reasons else CONFIRMED,
                "DECLARED_BY_BOTH" if not reasons else "SPATIAL_ASSOCIATION",
                f"{_asset_label(la)} is {_association(la, a)} and {_association(lb, b)}.",
                [f"{la.category} {la.reference} ({la.department}, {la.data_source})."],
                not_confirmed_because=reasons,
                caveats=[] if not reasons else [PROXIMITY_NOTE],
                assets=[_asset_dict(la, lb)],
            )
        )
    return grounds


def _dependency_grounds(
    a: WorkFacts,
    b: WorkFacts,
    links_a: Sequence[AssetLink],
    links_b: Sequence[AssetLink],
    dependencies: Iterable[DependencyLink],
) -> list[Ground]:
    near_a = {link.asset_id: link for link in links_a}
    near_b = {link.asset_id: link for link in links_b}
    grounds = []
    for dep in dependencies:
        if dep.dependent_id in near_a and dep.supplier_id in near_b:
            down, up, d_link, s_link = a, b, near_a[dep.dependent_id], near_b[dep.supplier_id]
        elif dep.dependent_id in near_b and dep.supplier_id in near_a:
            down, up, d_link, s_link = b, a, near_b[dep.dependent_id], near_a[dep.supplier_id]
        else:
            continue
        cuts = sorted(up.requirements & SUPPLY_INTERRUPTION.get(dep.dependency_type, set()))
        reasons = []
        if dep.basis is RelationshipBasis.SIMULATED:
            reasons.append("The dependency involves SIMULATED sample assets: not real.")
        elif dep.basis is not RelationshipBasis.CONFIRMED:
            reasons.append(
                f"The dependency is {dep.basis}: declared without an evidence reference."
            )
        for link, work in ((d_link, down), (s_link, up)):
            if link.association not in ESTABLISHED:
                reasons.append(
                    f"{link.reference} is only {_association(link, work)}; the work's record "
                    "does not name it."
                )
        if not cuts:
            reasons.append(
                f"{up.reference} declares no interruption of {dep.dependency_type} "
                "(the interaction is possible, not established)."
            )
        text = (
            f"{_asset_label(d_link)} ({_association(d_link, down)}) depends on "
            f"{_asset_label(s_link)} ({_association(s_link, up)}) for {dep.dependency_type} "
            f"({dep.basis}"
            + (f", evidence: {dep.evidence}" if dep.evidence else "")
            + ")."
            + (
                f" {up.reference} declares {', '.join(cuts)}, which would cut that supply while "
                f"{down.reference} is working on the dependent asset."
                if cuts
                else ""
            )
        )
        grounds.append(
            Ground(
                T.DEPENDENT_INFRASTRUCTURE,
                POTENTIAL if reasons else CONFIRMED,
                "DECLARED_DEPENDENCY",
                text,
                ["Dependency configuration (dependency graph DEPENDS_ON edge)."],
                not_confirmed_because=reasons,
                caveats=[
                    "Only declared dependencies are used; none is inferred from distance, and "
                    "an absent dependency does not prove independence."
                ],
                assets=[_asset_dict(d_link, None), _asset_dict(s_link, None)],
                dependency={
                    "dependent": d_link.reference,
                    "supplier": s_link.reference,
                    "dependency_type": dep.dependency_type,
                    "basis": dep.basis.value,
                    "evidence": dep.evidence,
                    "upstream_work": up.reference,
                    "downstream_work": down.reference,
                    "interruptions": cuts,
                },
            )
        )
    return grounds


def spatial_grounds(
    a: WorkFacts,
    b: WorkFacts,
    geometry: PairGeometry,
    links_a: Sequence[AssetLink],
    links_b: Sequence[AssetLink],
    dependencies: Iterable[DependencyLink],
    settings: ConflictSettings = DEFAULT_SETTINGS,
) -> list[Ground]:
    """What the two works share, whatever their schedules."""
    grounds = [
        _location_ground(a, b, geometry, settings),
        _road_ground(a, b, links_a, links_b, settings),
        _service_ground(a, b, geometry, settings),
    ]
    result = [g for g in grounds if g is not None]
    result += _shared_grounds(a, b, links_a, links_b)
    result += _dependency_grounds(a, b, links_a, links_b, dependencies)
    return result


# ---------------------------------------------------------------------------- conflicts


def _severity(
    a: WorkFacts,
    b: WorkFacts,
    certainty: ConflictCertainty,
    grounds: list[Ground],
    relation: dict[str, Any],
    now: datetime,
    settings: ConflictSettings,
) -> tuple[Severity, list[dict[str, Any]]]:
    points: list[dict[str, Any]] = []

    def add(rule: str, value: int, detail: str) -> None:
        if value:
            points.append({"rule": rule, "points": value, "detail": detail})

    types = {g.type for g in grounds}
    add("confirmed", 2 if certainty is CONFIRMED else 0, "Established from recorded data.")
    dependency = [g for g in grounds if g.type is T.DEPENDENT_INFRASTRUCTURE]
    cuts = any(g.dependency and g.dependency["interruptions"] for g in dependency)
    add(
        "dependent_infrastructure",
        (1 if dependency else 0) + (1 if cuts else 0),
        "Linked by a declared dependency" + (" whose supply is interrupted." if cuts else "."),
    )
    rework = T.SCHEDULE_SEQUENCE in types or (
        (excavates(a) and resurfaces(b)) or (excavates(b) and resurfaces(a))
    )
    add("rework_risk", 1 if rework else 0, "Excavation and surface work at the same place.")
    disruptive = [w.reference for w in (a, b) if w.requirements & DISRUPTIVE_REQUIREMENTS]
    add("disruptive_requirements", len(disruptive), f"Closures or shutdowns: {disruptive}.")
    add(
        "cross_department",
        1 if a.department != b.department else 0,
        "Works of two departments.",
    )
    start = relation.get("start")
    add(
        "imminent",
        1 if start is not None and start <= now + settings.imminent else 0,
        f"The overlap is under way or starts within {settings.imminent.days} days.",
    )
    add(
        "both_committed",
        1 if a.status in COMMITTED and b.status in COMMITTED else 0,
        "Both works are approved or in progress.",
    )
    total = sum(p["points"] for p in points)
    level = Severity.HIGH if total >= 6 else Severity.MEDIUM if total >= 3 else Severity.LOW
    return level, points


def evaluate(
    a: WorkFacts,
    b: WorkFacts,
    geometry: PairGeometry,
    shared: list[Ground],
    now: datetime,
    settings: ConflictSettings = DEFAULT_SETTINGS,
) -> dict[str, Any] | None:
    """The conflict between `a` and `b` (a.id < b.id), or None. `shared` comes from
    spatial_grounds()."""
    relation = time_relation(a, b, now)
    time_ground = _time_ground(a, b, relation, now)
    if time_ground is None or not shared:
        return None
    if time_ground.type is T.SCHEDULE_SEQUENCE:
        shared = [g for g in shared if g.type in (T.LOCATION_OVERLAP, T.SAME_ROAD)]
        if not shared:
            return None
    grounds = [time_ground, *shared]
    confirmed_types = sorted({g.type.value for g in grounds if g.certainty is CONFIRMED})
    certainty = (
        CONFIRMED
        if time_ground.type is T.SCHEDULE_OVERLAP
        and time_ground.certainty is CONFIRMED
        and len(confirmed_types) >= 2
        else POTENTIAL
    )
    severity, points = _severity(a, b, certainty, grounds, relation, now, settings)
    types = list(dict.fromkeys(g.type.value for g in grounds))
    unconfirmed: list[str] = []
    if certainty is POTENTIAL:
        for g in grounds:
            unconfirmed += [f"{g.type.value}: {r}" for r in g.not_confirmed_because]
    sim = any(a_["data_source"] == sources.SIMULATED for g in grounds for a_ in g.assets)
    time = {
        "relation": relation["relation"],
        "start": relation.get("start"),
        "end": relation.get("end") if relation["relation"] == "OVERLAP" else None,
        "end_known": relation["relation"] == "SEQUENCE" or relation["certainty"] is CONFIRMED,
        "ongoing": relation.get("start") is not None and relation["start"] <= now,
        "gap_hours": round(relation["gap"].total_seconds() / 3600, 1)
        if relation["relation"] == "SEQUENCE"
        else None,
    }
    return {
        "work_a": a,
        "work_b": b,
        "certainty": certainty,
        "severity": severity,
        "severity_points": points,
        "conflict_types": types,
        "confirmed_types": confirmed_types,
        "cross_department": a.department != b.department,
        "uses_simulated_data": sim,
        "time": time,
        "distance_m": None if geometry.distance_m is None else round(geometry.distance_m, 1),
        "grounds": [g.as_dict() for g in grounds],
        "summary": (
            f"{certainty.value} conflict between {a.reference} "
            f"({department_name(a.department)}) and {b.reference} "
            f"({department_name(b.department)}): "
            + ", ".join(t.replace("_", " ").lower() for t in types)
            + "."
        ),
        "unconfirmed_because": unconfirmed,
    }


def fingerprint(conflict: Mapping[str, Any]) -> str:
    """The material facts: a change reopens a settled conflict. Severity and wording are left
    out (severity rises as the start approaches)."""
    a, b = conflict["work_a"], conflict["work_b"]
    facts = {
        "certainty": str(conflict["certainty"]),
        "types": sorted(conflict["conflict_types"]),
        "confirmed": sorted(conflict["confirmed_types"]),
        "works": [[w.reference, w.start.isoformat(), w.end.isoformat()] for w in (a, b)],
        "grounds": sorted(
            [g["type"], g["certainty"], g["basis"], sorted(x["reference"] for x in g["assets"])]
            for g in conflict["grounds"]
        ),
    }
    return hashlib.sha256(json.dumps(facts, sort_keys=True).encode()).hexdigest()


# ------------------------------------------------------------------------- alternatives


def _ceil_hour(value: datetime) -> datetime:
    floor = value.replace(minute=0, second=0, microsecond=0)
    return floor if floor == value else floor + timedelta(hours=1)


def _free_slot(
    duration: timedelta,
    earliest: datetime,
    blockers: Sequence[WorkFacts],
    now: datetime,
    settings: ConflictSettings,
) -> tuple[datetime | None, str | None]:
    """The first window of `duration` from `earliest` clear of every blocker (with buffer)."""
    start = _ceil_hour(max(earliest, now + settings.min_lead))
    for _ in range(100):
        if start > now + settings.horizon:
            return None, f"no free slot within {settings.horizon.days} days"
        end = start + duration
        clashes = []
        for w in blockers:
            if not end_known(w, now):
                return None, f"{w.reference} has no known end date"
            if start < w.end + settings.buffer and w.start - settings.buffer < end:
                clashes.append(w)
        if not clashes:
            return start, None
        start = _ceil_hour(max(w.end for w in clashes) + settings.buffer)
    return None, "too many clashes"


def _fits_before(
    work: WorkFacts,
    end: datetime,
    blockers: Sequence[WorkFacts],
    now: datetime,
    settings: ConflictSettings,
) -> datetime | None:
    start = end - (work.end - work.start)
    if start < now + settings.min_lead:
        return None
    for w in blockers:
        if not end_known(w, now):
            return None
        if start < w.end + settings.buffer and w.start - settings.buffer < end:
            return None
    return start


def alternatives(
    conflict: Mapping[str, Any],
    related: Mapping[uuid.UUID, Iterable[WorkFacts]],
    now: datetime,
    settings: ConflictSettings = DEFAULT_SETTINGS,
) -> tuple[list[dict[str, Any]], str | None]:
    """Scheduling alternatives when the data is sufficient, else (empty, reason).

    Only works that have not started are moved; a slot never starts within the minimum lead
    time; excavation is never placed after surface work at the same place; each slot is
    checked against every work that shares a location, road, service area or asset with the
    moved work (`related`)."""
    a, b = conflict["work_a"], conflict["work_b"]
    if not end_known(a, now) or not end_known(b, now):
        late = ", ".join(w.reference for w in (a, b) if not end_known(w, now))
        return [], (
            f"Insufficient data: {late} is still in progress after its planned end and its "
            "real end is not recorded, so no slot can be computed. Update its schedule first."
        )
    options: list[dict[str, Any]] = []
    notes: list[str] = []
    for work, other in ((a, b), (b, a)):
        if not movable(work, now):
            notes.append(f"{work.reference} has started (or starts now) and is not moved.")
            continue
        blockers = {w.id: w for w in related.get(work.id, ()) if w.id != work.id}
        blockers[other.id] = other
        checked = [
            {"reference": w.reference, "department": w.department}
            for w in sorted(blockers.values(), key=lambda w: w.reference)
        ]
        duration = work.end - work.start
        dig_after_surface = excavates(work) and resurfaces(other)
        surface_before_dig = resurfaces(work) and excavates(other)
        if not dig_after_surface:
            start, why = _free_slot(
                duration, other.end + settings.buffer, list(blockers.values()), now, settings
            )
            if start is not None:
                options.append(_option(work, "RESCHEDULE_AFTER", start, duration, other, checked))
            elif why:
                notes.append(f"{work.reference} after {other.reference}: {why}.")
        if not surface_before_dig:
            start = _fits_before(
                work, other.start - settings.buffer, list(blockers.values()), now, settings
            )
            if start is not None:
                options.append(_option(work, "RESCHEDULE_BEFORE", start, duration, other, checked))
    if (
        movable(a, now)
        and movable(b, now)
        and conflict["time"]["relation"] == "OVERLAP"
        and {T.LOCATION_OVERLAP.value, T.SAME_ROAD.value} & set(conflict["conflict_types"])
    ):
        start, end = min(a.start, b.start), max(a.end, b.end)
        options.append(
            {
                "kind": "COMBINE",
                "work_id": None,
                "work_reference": f"{a.reference} + {b.reference}",
                "current_start": None,
                "current_end": None,
                "proposed_start": start,
                "proposed_end": end,
                "shift_hours": None,
                "reason": "Carry out both works in one coordinated window at the shared site "
                "(one closure or traffic plan, shared excavation where possible).",
                "checked_against": [],
                "caveats": [
                    "Needs one site plan agreed by both departments; the window spans both "
                    "current schedules and is not checked against other works.",
                    *ALTERNATIVE_CAVEATS[:1],
                ],
            }
        )
    for number, option in enumerate(options, start=1):
        option["alternative_id"] = f"ALT{number}"
    if options:
        return options, None
    return [], " ".join(notes) or "No alternative slot found."


def _option(
    work: WorkFacts,
    kind: str,
    start: datetime,
    duration: timedelta,
    other: WorkFacts,
    checked: list[dict[str, str]],
) -> dict[str, Any]:
    where = "after" if kind == "RESCHEDULE_AFTER" else "before"
    return {
        "kind": kind,
        "work_id": str(work.id),
        "work_reference": work.reference,
        "current_start": work.start,
        "current_end": work.end,
        "proposed_start": start,
        "proposed_end": start + duration,
        "shift_hours": round((start - work.start).total_seconds() / 3600, 1),
        "reason": f"Move {work.reference} to {_day(start)} - {_day(start + duration)} (same "
        f"duration), {where} {other.reference}, clear of the related works checked.",
        "checked_against": checked,
        "caveats": list(ALTERNATIVE_CAVEATS),
    }
