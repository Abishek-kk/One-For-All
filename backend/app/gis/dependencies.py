"""Explicitly configured infrastructure dependencies.

A dependency says that one asset needs another to work, e.g. a pumping station needs the
transformer that feeds it. It is never inferred from distance: it must be written down in the
configuration file (`<GIS_DATA_DIR>/dependencies/explicit_dependencies.json`):

    {"dependencies": [
      {"dependent": "PS-012", "depends_on": "TRF-104", "dependency_type": "POWER_SUPPLY",
       "basis": "CONFIRMED", "evidence": "TANGEDCO feeder map 2026-03, sheet 4",
       "note": "Feeds the pumps"}
    ]}

`basis` as declared is checked against the assets before use (`effective_basis`):

* either asset SIMULATED          -> SIMULATED (whatever was declared)
* CONFIRMED without `evidence`    -> ASSUMED (a confirmation needs a reference to check)
* otherwise                       -> as declared (CONFIRMED or ASSUMED)
"""

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.gis import sources
from app.models.enums import RelationshipBasis

FILE_NAME = "explicit_dependencies.json"
_TYPE = re.compile(r"^[A-Z][A-Z0-9_]{1,39}$")


class DependencyConfigError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Dependency:
    dependent: str  # asset_code of the asset that needs the other
    depends_on: str  # asset_code of the supplier
    dependency_type: str  # POWER_SUPPLY, WATER_SUPPLY, ACCESS...
    basis: RelationshipBasis  # as declared
    evidence: str | None = None
    note: str | None = None


def parse(data: Any) -> list[Dependency]:
    if not isinstance(data, dict) or not isinstance(data.get("dependencies"), list):
        raise DependencyConfigError('Expected {"dependencies": [...]}.')
    result = []
    for index, item in enumerate(data["dependencies"]):
        if not isinstance(item, dict):
            raise DependencyConfigError(f"dependencies[{index}] is not an object.")
        try:
            dependent = str(item["dependent"]).strip()
            depends_on = str(item["depends_on"]).strip()
            dependency_type = str(item["dependency_type"]).strip().upper()
            basis = RelationshipBasis(str(item.get("basis", "ASSUMED")).strip().upper())
        except (KeyError, ValueError) as exc:
            raise DependencyConfigError(f"dependencies[{index}]: {exc}") from None
        if basis is RelationshipBasis.SPATIAL:
            raise DependencyConfigError(
                f"dependencies[{index}]: basis SPATIAL is not a dependency; use proximity."
            )
        if not dependent or not depends_on or dependent == depends_on:
            raise DependencyConfigError(f"dependencies[{index}]: needs two different assets.")
        if not _TYPE.match(dependency_type):
            raise DependencyConfigError(f"dependencies[{index}]: invalid dependency_type.")
        evidence = str(item.get("evidence") or "").strip() or None
        note = str(item.get("note") or "").strip() or None
        result.append(Dependency(dependent, depends_on, dependency_type, basis, evidence, note))
    return result


@lru_cache(maxsize=4)
def _load(path: Path, modified: float) -> tuple[Dependency, ...]:
    return tuple(parse(json.loads(path.read_text("utf-8"))))


def load(data_dir: Path) -> list[Dependency]:
    """The configured dependencies (none if the file does not exist). Re-read when the file
    changes."""
    path = data_dir / "dependencies" / FILE_NAME
    if not path.is_file():
        return []
    return list(_load(path, path.stat().st_mtime))


def effective_basis(
    dependency: Dependency, dependent_source: str | None, supplier_source: str | None
) -> RelationshipBasis:
    if sources.SIMULATED in (dependent_source, supplier_source):
        return RelationshipBasis.SIMULATED
    if dependency.basis is RelationshipBasis.CONFIRMED and not dependency.evidence:
        return RelationshipBasis.ASSUMED
    return dependency.basis
