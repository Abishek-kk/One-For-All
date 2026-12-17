"""Import validated GeoJSON into PostGIS, with a report.

Assets: new asset codes are inserted; codes already stored (or repeated in the file) are
counted as duplicates and left untouched, so re-running an import changes nothing.
Places: upserted by (data_source, source_ref), so a fresh OSM download refreshes them.
"""

from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass, field
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.gis import sources
from app.gis.geojson import FeatureRejectedError, feature_list, parse_asset, parse_place
from app.models import AuditLog, Department, InfrastructureAsset, Place
from app.models.enums import AssetVerificationStatus, EntityType
from app.utils.geo import geojson_to_db

BATCH = 500
MAX_ERRORS = 100


@dataclass
class ImportReport:
    data_source: str
    total: int = 0
    imported: int = 0
    updated: int = 0
    duplicates: int = 0
    rejected: int = 0
    errors: list[dict[str, Any]] = field(default_factory=list)

    def reject(self, index: int, ref: str | None, reason: str) -> None:
        self.rejected += 1
        if len(self.errors) < MAX_ERRORS:
            self.errors.append({"index": index, "ref": ref, "reason": reason})

    def summary(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if k != "errors"}


def _chunks[T](items: list[T], size: int = BATCH) -> Iterator[list[T]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def _ref(feature: object, key: str) -> str | None:
    if isinstance(feature, dict) and isinstance(feature.get("properties"), dict):
        value = feature["properties"].get(key)
        return str(value)[:64] if value is not None else None
    return None


def _existing(session: Session, column: Any, values: Iterable[str], *where: Any) -> set[str]:
    found: set[str] = set()
    for chunk in _chunks(list(values), 1000):
        found.update(session.scalars(select(column).where(column.in_(chunk), *where)))
    return found


def import_assets(
    session: Session,
    data: object,
    *,
    data_source: str,
    actor_id: Any = None,
    commit: bool = True,
) -> ImportReport:
    """Raises GeoJSONError for a file that cannot be imported at all."""
    source = sources.normalize_source(data_source)
    features = feature_list(data)
    report = ImportReport(data_source=source, total=len(features))
    departments = {d.code: d.id for d in session.scalars(select(Department))}

    drafts, seen = [], set()
    for index, feature in enumerate(features):
        try:
            draft = parse_asset(feature, data_source=source)
        except FeatureRejectedError as exc:
            report.reject(index, _ref(feature, "asset_code"), str(exc))
            continue
        if draft.asset_code in seen:
            report.duplicates += 1
            continue
        seen.add(draft.asset_code)
        drafts.append(draft)

    stored = _existing(session, InfrastructureAsset.asset_code, seen)
    rows = []
    for draft in drafts:
        if draft.asset_code in stored:
            report.duplicates += 1
            continue
        rows.append(
            {
                "asset_code": draft.asset_code,
                "name": draft.name,
                "category": draft.category,
                "department_id": departments[draft.department],
                "description": draft.description,
                "geometry": geojson_to_db(draft.geometry),
                "properties": draft.properties,
                "data_source": source,
                "data_reliability": draft.data_reliability,
                "verification_status": AssetVerificationStatus.UNVERIFIED,
            }
        )
    for chunk in _chunks(rows):
        statement = (
            insert(InfrastructureAsset)
            .values(chunk)
            .on_conflict_do_nothing(index_elements=["asset_code"])
            .returning(InfrastructureAsset.asset_code)
        )
        inserted = len(session.execute(statement).scalars().all())
        report.imported += inserted
        report.duplicates += len(chunk) - inserted

    session.add(
        AuditLog(
            actor_id=actor_id,
            action="INFRASTRUCTURE_IMPORTED",
            entity_type=EntityType.INFRASTRUCTURE_ASSET,
            entity_id=None,
            new_values=report.summary(),
            description=f"GeoJSON import, data source {source}.",
        )
    )
    if commit:
        session.commit()
    return report


def import_places(
    session: Session,
    data: object,
    *,
    data_source: str = sources.OPENSTREETMAP,
    commit: bool = True,
) -> ImportReport:
    source = sources.normalize_source(data_source)
    features = feature_list(data)
    report = ImportReport(data_source=source, total=len(features))

    rows: dict[str, dict[str, Any]] = {}
    for index, feature in enumerate(features):
        try:
            draft = parse_place(feature)
        except FeatureRejectedError as exc:
            report.reject(index, _ref(feature, "source_ref"), str(exc))
            continue
        if draft.source_ref in rows:
            report.duplicates += 1
            continue
        rows[draft.source_ref] = {
            "name": draft.name,
            "category": draft.category,
            "location": geojson_to_db(draft.geometry),
            "tags": draft.tags,
            "data_source": source,
            "source_ref": draft.source_ref,
        }

    stored = _existing(session, Place.source_ref, rows, Place.data_source == source)
    for chunk in _chunks(list(rows.values())):
        statement = insert(Place).values(chunk)
        statement = statement.on_conflict_do_update(
            index_elements=["data_source", "source_ref"],
            set_={
                "name": statement.excluded.name,
                "category": statement.excluded.category,
                "location": statement.excluded.location,
                "tags": statement.excluded.tags,
                "updated_at": func.now(),
            },
        )
        session.execute(statement)
    report.updated = len(stored)
    report.imported = len(rows) - report.updated
    if commit:
        session.commit()
    return report
