"""Potential impacts of an incident: what is near it, and what depends on what is near it.

Steps: read the incident's location -> nearby assets and assets inside its drawn area (PostGIS)
-> nearby important places -> declared dependencies of those assets (one hop) -> one list of
potentially affected entities, each with its evidence and reliability.

Nothing here says an entity IS damaged or disrupted. Every item is a candidate for assessment.
No cascading or chained prediction is made: only direct dependents of a nearby asset.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser
from app.gis import queries, sources
from app.gis.dependencies import Dependency
from app.models.enums import PlaceCategory, RelationshipBasis, RelationshipType
from app.services import dependency_graph, incident_service, reliability

IMPORTANT_PLACES = (
    PlaceCategory.HOSPITAL,
    PlaceCategory.SCHOOL,
    PlaceCategory.COLLEGE,
    PlaceCategory.PUBLIC_FACILITY,
    PlaceCategory.PARK,
)
ASSESSMENT_NOTE = (
    "Potential impacts only. They are identified from location and declared dependencies; none "
    "has been confirmed as damaged or disrupted. Each needs assessment on site."
)


def _impact(
    incident_id: uuid.UUID,
    entity: dict[str, Any],
    *,
    relationship_type: RelationshipType,
    basis: RelationshipBasis,
    distance_m: float | None,
    explanation: str,
    via_entity_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    return {
        "incident_id": incident_id,
        "entity_id": entity["entity_id"],
        "entity_type": entity["entity_type"],
        "reference": entity["reference"],
        "name": entity["name"],
        "category": entity["category"],
        "department": entity["department"],
        "relationship_type": relationship_type,
        "relationship_basis": basis,
        "distance_meters": distance_m,
        "via_entity_id": via_entity_id,
        "verification_status": entity["verification_status"],
        "data_source": entity["data_source"],
        "reliability": entity["reliability"],
        "explanation": explanation,
    }


def _place_record(place: dict[str, Any], now: datetime) -> dict[str, Any]:
    rel = reliability.classify(
        data_source=place["data_source"],
        updated_at=place["updated_at"],
        has_location=True,
        is_active=False,  # public map reference data: no staleness rule
        now=now,
    )
    return {
        "entity_id": place["id"],
        "entity_type": "PLACE",
        "reference": place["source_ref"],
        "name": place["name"],
        "category": place["category"],
        "department": None,
        "verification_status": "UNVERIFIED",
        "data_source": place["data_source"],
        "reliability": rel.as_dict(),
    }


def potential_impacts(
    session: Session,
    user: AuthenticatedUser,
    incident_id: uuid.UUID,
    *,
    radius_m: float,
    place_radius_m: float,
    dependencies: Sequence[Dependency],
) -> dict[str, Any]:
    incident = incident_service.get_visible(session, user, incident_id)  # 404 / 403
    now = datetime.now(UTC)
    result = dependency_graph.entity_graph(
        session, user, incident.id, radius_m=radius_m, dependencies=dependencies
    )
    graph, center = result.graph, result.center
    location = center["location"]

    nearby: list[dict[str, Any]] = []
    for _, asset_id, edge in graph.out_edges(incident.id, data=True):
        nearby.append(
            _impact(
                incident.id,
                graph.nodes[asset_id],
                relationship_type=edge["relationship_type"],
                basis=edge["basis"],
                distance_m=edge["distance_m"],
                explanation=edge["explanation"],
            )
        )
    nearby.sort(key=lambda i: (i["distance_meters"] or 0, str(i["reference"])))
    nearby_ids = {item["entity_id"] for item in nearby}

    confirmed, unconfirmed, dependents = [], [], []
    for supplier in sorted(nearby_ids, key=str):
        for dependent_id, edge in dependency_graph.dependents_of(graph, supplier):
            dependent, supplier_node = graph.nodes[dependent_id], graph.nodes[supplier]
            link = {
                "dependent_entity_id": dependent_id,
                "dependent_reference": dependent["reference"],
                "depends_on_entity_id": supplier,
                "depends_on_reference": supplier_node["reference"],
                "dependency_type": edge["dependency_type"],
                "basis": edge["basis"],
                "evidence": edge["evidence"],
                "explanation": edge["explanation"],
            }
            target = confirmed if edge["basis"] is RelationshipBasis.CONFIRMED else unconfirmed
            target.append(link)
            dependents.append(
                _impact(
                    incident.id,
                    dependent,
                    relationship_type=RelationshipType.DEPENDS_ON_NEARBY_ASSET,
                    basis=edge["basis"],
                    distance_m=None,
                    via_entity_id=supplier,
                    explanation=f"Depends on {supplier_node['reference']}, which is near the "
                    f"incident. {edge['explanation']}",
                )
            )

    places: list[dict[str, Any]] = []
    if location is not None:
        for place in queries.nearby_places(
            session,
            latitude=location["latitude"],
            longitude=location["longitude"],
            radius_m=place_radius_m,
            categories=IMPORTANT_PLACES,
            limit=50,
        ):
            places.append(
                _impact(
                    incident.id,
                    _place_record(place, now),
                    relationship_type=RelationshipType.NEAR_IMPORTANT_PLACE,
                    basis=RelationshipBasis.SPATIAL,
                    distance_m=place["distance_m"],
                    explanation=f"{str(place['category']).title()} about "
                    f"{place['distance_m']:.0f} m from the reported location. Proximity only.",
                )
            )

    affected = nearby + dependents + places
    notes = [ASSESSMENT_NOTE, *dependency_graph.NOTES]
    if location is None:
        notes.append("The incident has no GPS location: no spatial search was possible.")
    if any(item["reliability"]["simulated"] for item in affected):
        notes.append("Some results are SIMULATED sample data and do not exist in reality.")
    uses_osm = any(item["data_source"] == sources.OPENSTREETMAP for item in affected)

    return {
        "incident_id": incident.id,
        "incident_number": incident.incident_number,
        "incident": center,
        "location_available": location is not None,
        "search": {"asset_radius_m": radius_m, "place_radius_m": place_radius_m},
        "nearby_infrastructure": nearby,
        "nearby_important_places": places,
        "confirmed_dependencies": confirmed,
        "unconfirmed_dependencies": unconfirmed,
        "potentially_affected": affected,
        "summary": {
            "potentially_affected": len(affected),
            "nearby_infrastructure": len(nearby),
            "nearby_important_places": len(places),
            "dependents": len(dependents),
            "by_department": _by_department(affected),
            "by_reliability": _by_reliability(affected),
        },
        "omitted_relationships": result.omitted_relationships,
        "attribution": sources.OSM_ATTRIBUTION if uses_osm else None,
        "notes": notes,
    }


def _by_department(items: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in items:
        key = str(item["department"]["code"]) if item["department"] else "NONE"
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items()))


def _by_reliability(items: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in items:
        key = str(item["reliability"]["status"])
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items()))
