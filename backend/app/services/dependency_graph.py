"""Infrastructure dependency graph (NetworkX, in memory, built per request).

Nodes are shared-urban-state records (assets, incidents, planned works) with their department,
location, verification status, data source and reliability. Edges exist only for a supported
relationship, and every edge says what it rests on (`basis`):

    relationship_type      basis                         meaning
    SPATIAL_PROXIMITY      SPATIAL                       within the radius; NOT a connection
    WITHIN_AFFECTED_AREA   SPATIAL                       inside an incident's drawn area
    DEPENDS_ON             CONFIRMED/ASSUMED/SIMULATED   declared in the dependency config

Proximity edges run from the centre entity to each nearby asset only: two nearby pipes, roads
or cables are never linked to each other, and never called connected, because they are close.
DEPENDS_ON edges run dependent -> supplier and are taken from configuration, never inferred.

The graph is a MultiDiGraph, so a pair can be both nearby and declared dependent.
"""

import uuid
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import networkx as nx
from geoalchemy2 import Geography
from sqlalchemy import cast, func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.core.security import AuthenticatedUser
from app.gis import queries
from app.gis.dependencies import Dependency, effective_basis
from app.gis.queries import asset_visibility
from app.models import Incident, InfrastructureAsset, PlannedWork
from app.models.enums import EntityType, RelationshipBasis, RelationshipType
from app.models.types import SRID
from app.services import reports, urban_state

Asset = InfrastructureAsset
_GEOGRAPHY = Geography(srid=SRID)
MAX_NEIGHBOURS = 100

NOTES = [
    "SPATIAL_PROXIMITY means only that the assets are within the search radius. It does not "
    "mean they are physically connected or dependent.",
    "DEPENDS_ON comes from the dependency configuration. CONFIRMED has an evidence reference; "
    "ASSUMED has none; SIMULATED involves synthetic sample data.",
]


@dataclass(frozen=True, slots=True)
class SpatialLink:
    """A relationship measured by PostGIS between the centre entity and an asset."""

    source_id: uuid.UUID
    target_id: uuid.UUID
    relationship_type: RelationshipType
    distance_m: float


# ---------------------------------------------------------------------- pure graph building


def _explain_spatial(link: SpatialLink, radius_m: float | None) -> str:
    if link.relationship_type is RelationshipType.WITHIN_AFFECTED_AREA:
        return "Inside the affected area drawn on the incident (spatial overlap)."
    within = f" (search radius {radius_m:g} m)" if radius_m else ""
    return (
        f"About {link.distance_m:.0f} m away{within}. Spatial proximity only: not evidence of "
        "a physical connection or dependency."
    )


def _explain_dependency(dependency: Dependency, basis: RelationshipBasis) -> str:
    text = {
        RelationshipBasis.CONFIRMED: f"Confirmed {dependency.dependency_type} dependency "
        f"(evidence: {dependency.evidence}).",
        RelationshipBasis.ASSUMED: f"Assumed {dependency.dependency_type} dependency: declared "
        "in configuration without an evidence reference.",
        RelationshipBasis.SIMULATED: f"Simulated {dependency.dependency_type} dependency between "
        "sample assets: not a real relationship.",
    }[basis]
    if dependency.basis is RelationshipBasis.CONFIRMED and basis is not RelationshipBasis.CONFIRMED:
        text += " Declared CONFIRMED, downgraded."
    return text + (f" Note: {dependency.note}" if dependency.note else "")


def build_graph(
    nodes: Iterable[dict[str, Any]],
    *,
    spatial: Iterable[SpatialLink] = (),
    dependencies: Iterable[Dependency] = (),
    radius_m: float | None = None,
) -> nx.MultiDiGraph:
    """A graph of `nodes` (shared-state records). Edges whose two ends are not both nodes are
    skipped, so callers control visibility by choosing the nodes."""
    graph = nx.MultiDiGraph()
    by_code: dict[str, uuid.UUID] = {}
    for node in nodes:
        graph.add_node(node["entity_id"], **node)
        if node["entity_type"] == EntityType.INFRASTRUCTURE_ASSET:
            by_code[node["reference"]] = node["entity_id"]

    for link in spatial:
        if link.source_id in graph and link.target_id in graph:
            graph.add_edge(
                link.source_id,
                link.target_id,
                key=link.relationship_type.value,
                relationship_type=link.relationship_type,
                basis=RelationshipBasis.SPATIAL,
                distance_m=round(link.distance_m, 1),
                dependency_type=None,
                evidence=None,
                explanation=_explain_spatial(link, radius_m),
            )

    for dependency in dependencies:
        source, target = by_code.get(dependency.dependent), by_code.get(dependency.depends_on)
        if source is None or target is None:
            continue
        basis = effective_basis(
            dependency, graph.nodes[source]["data_source"], graph.nodes[target]["data_source"]
        )
        graph.add_edge(
            source,
            target,
            key=f"DEPENDS_ON:{dependency.dependency_type}",
            relationship_type=RelationshipType.DEPENDS_ON,
            basis=basis,
            distance_m=None,
            dependency_type=dependency.dependency_type,
            evidence=dependency.evidence if basis is RelationshipBasis.CONFIRMED else None,
            explanation=_explain_dependency(dependency, basis),
        )
    return graph


def serialize(graph: nx.MultiDiGraph, center: uuid.UUID) -> dict[str, Any]:
    nodes = [{**data, "is_center": node == center} for node, data in graph.nodes(data=True)]
    nodes.sort(key=lambda n: (not n["is_center"], str(n["entity_type"]), str(n["reference"])))
    edges = [
        {"source": source, "target": target, **data}
        for source, target, data in graph.edges(data=True)
    ]
    edges.sort(key=lambda e: (str(e["relationship_type"]), e["distance_m"] or 0, str(e["target"])))
    return {
        "nodes": nodes,
        "edges": edges,
        "summary": {
            "nodes": graph.number_of_nodes(),
            "edges": graph.number_of_edges(),
            "by_relationship_type": dict(Counter(str(e["relationship_type"]) for e in edges)),
            "by_basis": dict(Counter(str(e["basis"]) for e in edges)),
        },
    }


def dependents_of(graph: nx.MultiDiGraph, supplier: uuid.UUID) -> list[tuple[uuid.UUID, dict]]:
    """Direct (one-hop) dependents of `supplier`, with the DEPENDS_ON edge data."""
    return [
        (source, data)
        for source, _, data in graph.in_edges(supplier, data=True)
        if data["relationship_type"] == RelationshipType.DEPENDS_ON
    ]


# ------------------------------------------------------------------------ database access


@dataclass(slots=True)
class EntityGraph:
    graph: nx.MultiDiGraph
    center: dict[str, Any]
    radius_m: float
    # Declared dependencies left out: the other asset is outside the caller's access or not
    # in the database. Which one is not said.
    omitted_relationships: int


def load_center(
    session: Session, user: AuthenticatedUser, entity_id: uuid.UUID
) -> tuple[dict[str, Any], Any]:
    """The centre record and its geometry expression. Incidents and planned works follow the
    usual record rules (403 outside scope); assets outside visibility are simply not found."""
    asset = urban_state.records_for(
        session, user, EntityType.INFRASTRUCTURE_ASSET, [Asset.id == entity_id]
    )
    if asset:
        return asset[0], select(Asset.geometry).where(Asset.id == entity_id).correlate(
            None
        ).scalar_subquery()

    incident = session.get(Incident, entity_id)
    if incident is not None:
        reports.ensure_can_view(
            user, department_id=incident.department_id, owner_id=incident.reported_by
        )
        record = urban_state.records_for(
            session, user, EntityType.INCIDENT, [Incident.id == entity_id]
        )
        # The reported area when drawn, else the GPS point.
        geometry = select(func.coalesce(Incident.geometry, Incident.location)).where(
            Incident.id == entity_id
        )
        return record[0], geometry.correlate(None).scalar_subquery()

    work = session.get(PlannedWork, entity_id)
    if work is not None:
        reports.ensure_can_view(user, department_id=work.department_id, owner_id=work.submitted_by)
        record = urban_state.records_for(
            session, user, EntityType.PLANNED_WORK, [PlannedWork.id == entity_id]
        )
        geometry = select(func.coalesce(PlannedWork.geometry, PlannedWork.location)).where(
            PlannedWork.id == entity_id
        )
        return record[0], geometry.correlate(None).scalar_subquery()

    raise NotFoundError("No infrastructure asset, incident or planned work with this ID.")


def _nearby_asset_distances(
    session: Session,
    user: AuthenticatedUser,
    center: dict[str, Any],
    geometry: Any,
    radius_m: float,
) -> dict[uuid.UUID, float]:
    if center["location"] is None:
        return {}
    if center["entity_type"] == EntityType.INCIDENT:
        # Distance from the reported GPS point (index-assisted search).
        found = queries.nearby_assets(
            session,
            user,
            latitude=center["location"]["latitude"],
            longitude=center["location"]["longitude"],
            radius_m=radius_m,
            limit=MAX_NEIGHBOURS,
        )
        return {f["id"]: f["properties"]["distance_m"] for f in found}
    distance = func.ST_Distance(cast(Asset.geometry, _GEOGRAPHY), cast(geometry, _GEOGRAPHY))
    rows = session.execute(
        select(Asset.id, distance.label("distance_m"))
        .where(
            asset_visibility(user),
            Asset.id != center["entity_id"],
            func.ST_DWithin(cast(Asset.geometry, _GEOGRAPHY), cast(geometry, _GEOGRAPHY), radius_m),
        )
        .order_by(distance, Asset.asset_code)
        .limit(MAX_NEIGHBOURS)
    )
    return {row.id: row.distance_m for row in rows}


def _assets_in_area(
    session: Session, user: AuthenticatedUser, incident_id: uuid.UUID
) -> list[uuid.UUID]:
    area = (
        select(Incident.geometry)
        .where(Incident.id == incident_id)
        .correlate(None)
        .scalar_subquery()
    )
    return list(
        session.scalars(
            select(Asset.id)
            .where(asset_visibility(user), func.ST_Intersects(Asset.geometry, area))
            .limit(MAX_NEIGHBOURS)
        )
    )


def entity_graph(
    session: Session,
    user: AuthenticatedUser,
    entity_id: uuid.UUID,
    *,
    radius_m: float,
    dependencies: Sequence[Dependency],
) -> EntityGraph:
    now = datetime.now(UTC)
    center, geometry = load_center(session, user, entity_id)
    distances = _nearby_asset_distances(session, user, center, geometry, radius_m)
    spatial = [
        SpatialLink(entity_id, asset_id, RelationshipType.SPATIAL_PROXIMITY, distance)
        for asset_id, distance in distances.items()
    ]
    if center["entity_type"] == EntityType.INCIDENT:
        spatial += [
            SpatialLink(entity_id, asset_id, RelationshipType.WITHIN_AFFECTED_AREA, 0.0)
            for asset_id in _assets_in_area(session, user, entity_id)
        ]

    neighbour_ids = {link.target_id for link in spatial}
    nodes = {center["entity_id"]: center}
    if neighbour_ids:
        for record in urban_state.records_for(
            session,
            user,
            EntityType.INFRASTRUCTURE_ASSET,
            [Asset.id.in_(sorted(neighbour_ids))],
            now=now,
        ):
            nodes[record["entity_id"]] = record

    # Declared dependencies touching any asset in the graph: bring in the other end.
    codes = {n["reference"] for n in nodes.values() if n["entity_type"] == "INFRASTRUCTURE_ASSET"}
    relevant = [d for d in dependencies if d.dependent in codes or d.depends_on in codes]
    wanted = {d.dependent for d in relevant} | {d.depends_on for d in relevant}
    if wanted - codes:
        for record in urban_state.records_for(
            session,
            user,
            EntityType.INFRASTRUCTURE_ASSET,
            [Asset.asset_code.in_(sorted(wanted - codes))],
            now=now,
        ):
            nodes[record["entity_id"]] = record
            codes.add(record["reference"])
    omitted = sum(1 for d in relevant if d.dependent not in codes or d.depends_on not in codes)

    graph = build_graph(nodes.values(), spatial=spatial, dependencies=relevant, radius_m=radius_m)
    return EntityGraph(graph=graph, center=center, radius_m=radius_m, omitted_relationships=omitted)


def graph_response(result: EntityGraph) -> dict[str, Any]:
    center = result.center
    notes = list(NOTES)
    if center["location"] is None:
        notes.append(
            "This record has no GPS location, so no spatial relationships could be computed."
        )
    return {
        "entity_id": center["entity_id"],
        "entity_type": center["entity_type"],
        "radius_m": result.radius_m,
        "location_available": center["location"] is not None,
        **serialize(result.graph, center["entity_id"]),
        "omitted_relationships": result.omitted_relationships,
        "notes": notes,
    }
