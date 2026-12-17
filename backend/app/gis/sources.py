"""Data source labels and the rules attached to them."""

import re

from app.models.enums import AssetCategory, DataReliability, DepartmentCode

OPENSTREETMAP = "OPENSTREETMAP"
SIMULATED = "SIMULATED"
# Sources of operational records (shared urban state), not of infrastructure registers.
FIELD_REPORT = "FIELD_REPORT"  # an incident reported by a person
AUTOMATED_SOURCE = "AUTOMATED_SOURCE"  # an incident raised with no reporting user
DEPARTMENT_SUBMISSION = "DEPARTMENT_SUBMISSION"  # planned work submitted by a department

# Public map data: any signed-in user may see it. Everything else (official registers,
# simulated stand-ins for them) is visible to the owning department and central admins only.
PUBLIC_SOURCES = frozenset({OPENSTREETMAP})

OSM_ATTRIBUTION = "© OpenStreetMap contributors, ODbL 1.0 (https://www.openstreetmap.org/copyright)"
SIMULATED_PREFIX = "[SIMULATED] "
SIMULATED_DISCLAIMER = (
    "Synthetic sample data for the Urban ATC prototype. Not real infrastructure; do not use "
    "for field work."
)

DEFAULT_RELIABILITY = {
    OPENSTREETMAP: DataReliability.MEDIUM,
    SIMULATED: DataReliability.LOW,
}

CATEGORY_DEPARTMENT: dict[AssetCategory, DepartmentCode] = {
    AssetCategory.WATER_PIPELINE: DepartmentCode.WATER,
    AssetCategory.WATER_ASSET: DepartmentCode.WATER,
    AssetCategory.DRAINAGE: DepartmentCode.WATER,
    AssetCategory.ROAD: DepartmentCode.ROADS_TRAFFIC,
    AssetCategory.ELECTRICITY_LINE: DepartmentCode.ELECTRICITY,
    AssetCategory.ELECTRICITY_ASSET: DepartmentCode.ELECTRICITY,
    AssetCategory.WASTE_ROUTE: DepartmentCode.WASTE_MANAGEMENT,
    AssetCategory.WASTE_FACILITY: DepartmentCode.WASTE_MANAGEMENT,
}

_SOURCE = re.compile(r"^[A-Z][A-Z0-9_.:-]{1,49}$")


def normalize_source(value: str) -> str:
    """'simulated' -> 'SIMULATED'; 'official:cmwssb' -> 'OFFICIAL:CMWSSB'."""
    source = value.strip().upper()
    if not _SOURCE.match(source):
        raise ValueError(
            "data_source must be 2-50 characters: letters, digits and _ . : - "
            "(e.g. OPENSTREETMAP, SIMULATED, OFFICIAL:CMWSSB)."
        )
    return source


def is_public(source: str) -> bool:
    return source in PUBLIC_SOURCES
