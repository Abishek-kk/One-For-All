"""Synthetic sample infrastructure for the prototype, where no official dataset is available.

Everything generated here is fictional and labelled as such on every feature: the name starts
with "[SIMULATED]", `simulated` is true, a disclaimer is attached, and it must be imported with
data_source SIMULATED (so it is stored UNVERIFIED with LOW reliability). The shapes are random
walks and boxes from a fixed seed: they do not trace real pipes, cables or routes. No
electricity network connections are generated at all.
"""

import math
import random
from typing import Any

from app.gis import sources
from app.gis.overpass import BBox
from app.models.enums import AssetCategory

# Chennai central demo area (min_lon, min_lat, max_lon, max_lat).
DEFAULT_SEED = 2026
_M_PER_DEG_LAT = 110_574.0


def _offset(lon: float, lat: float, east_m: float, north_m: float) -> list[float]:
    m_per_deg_lon = 111_320.0 * math.cos(math.radians(lat))
    return [round(lon + east_m / m_per_deg_lon, 6), round(lat + north_m / _M_PER_DEG_LAT, 6)]


class _Generator:
    def __init__(self, bbox: BBox, seed: int) -> None:
        self.bbox = bbox
        self.rng = random.Random(seed)  # noqa: S311 (sample geometry, not security)
        self.features: list[dict[str, Any]] = []

    def point(self) -> list[float]:
        b, margin = self.bbox, 0.08
        lon_span, lat_span = b.max_lon - b.min_lon, b.max_lat - b.min_lat
        return [
            round(
                self.rng.uniform(b.min_lon + lon_span * margin, b.max_lon - lon_span * margin), 6
            ),
            round(
                self.rng.uniform(b.min_lat + lat_span * margin, b.max_lat - lat_span * margin), 6
            ),
        ]

    def inside(self, lon: float, lat: float) -> bool:
        b = self.bbox
        return b.min_lon <= lon <= b.max_lon and b.min_lat <= lat <= b.max_lat

    def walk(self, steps: int, step_m: tuple[float, float]) -> list[list[float]]:
        """A random line from a random start, turning back at the area's edge."""
        coords = [self.point()]
        bearing = self.rng.uniform(0, 2 * math.pi)
        for _ in range(steps):
            bearing += self.rng.uniform(-0.5, 0.5)
            length = self.rng.uniform(*step_m)
            lon, lat = coords[-1]
            for turn in (0.0, math.pi / 2, math.pi, -math.pi / 2):
                east, north = length * math.sin(bearing + turn), length * math.cos(bearing + turn)
                candidate = _offset(lon, lat, east, north)
                if self.inside(*candidate):
                    bearing += turn
                    coords.append(candidate)
                    break
        return coords

    def box(self, width_m: float, height_m: float) -> list[list[list[float]]]:
        lon, lat = self.point()
        corners = [(0, 0), (width_m, 0), (width_m, height_m), (0, height_m), (0, 0)]
        return [[_offset(lon, lat, east, north) for east, north in corners]]

    def add(
        self,
        code: str,
        name: str,
        category: AssetCategory,
        geometry: dict[str, Any],
        **attributes: Any,
    ) -> None:
        self.features.append(
            {
                "type": "Feature",
                "geometry": geometry,
                "properties": {
                    "asset_code": code,
                    "name": sources.SIMULATED_PREFIX + name,
                    "category": category.value,
                    "department": sources.CATEGORY_DEPARTMENT[category].value,
                    "description": "Synthetic sample asset for demonstration only.",
                    "simulated": True,
                    "disclaimer": sources.SIMULATED_DISCLAIMER,
                    **attributes,
                },
            }
        )


def generate(bbox: BBox, seed: int = DEFAULT_SEED) -> dict[str, Any]:
    g = _Generator(bbox, seed)
    pick = g.rng.choice

    for i in range(1, 7):
        g.add(
            f"SIM-WTR-PIPE-{i:03d}",
            f"Sample water main {i}",
            AssetCategory.WATER_PIPELINE,
            {"type": "LineString", "coordinates": g.walk(g.rng.randint(3, 6), (90, 220))},
            diameter_mm=pick([150, 200, 300, 450]),
            material=pick(["DI", "CI", "HDPE"]),
        )
    for i, kind in enumerate(
        ["valve", "valve", "valve", "valve", "pumping_station", "overhead_tank", "meter_chamber"],
        start=1,
    ):
        g.add(
            f"SIM-WTR-AST-{i:03d}",
            f"Sample {kind.replace('_', ' ')} {i}",
            AssetCategory.WATER_ASSET,
            {"type": "Point", "coordinates": g.point()},
            asset_type=kind.upper(),
        )
    for i in range(1, 3):
        g.add(
            f"SIM-WTR-DRN-{i:03d}",
            f"Sample storm drain {i}",
            AssetCategory.DRAINAGE,
            {"type": "LineString", "coordinates": g.walk(4, (80, 160))},
            width_m=pick([0.6, 0.9, 1.2]),
        )
    for i in range(1, 9):
        g.add(
            f"SIM-ELE-TRF-{i:03d}",
            f"Sample distribution transformer {i}",
            AssetCategory.ELECTRICITY_ASSET,
            {"type": "Point", "coordinates": g.point()},
            asset_type="DISTRIBUTION_TRANSFORMER",
            rating_kva=pick([250, 500, 630]),
        )
    for i in range(1, 11):
        g.add(
            f"SIM-WST-PT-{i:03d}",
            f"Sample waste collection point {i}",
            AssetCategory.WASTE_FACILITY,
            {"type": "Point", "coordinates": g.point()},
            asset_type="COLLECTION_POINT",
            bins=pick([2, 4, 6]),
        )
    g.add(
        "SIM-WST-TS-001",
        "Sample waste transfer station",
        AssetCategory.WASTE_FACILITY,
        {"type": "Polygon", "coordinates": g.box(70, 45)},
        asset_type="TRANSFER_STATION",
    )
    for i in range(1, 3):
        g.add(
            f"SIM-WST-RT-{i:03d}",
            f"Sample collection route {i}",
            AssetCategory.WASTE_ROUTE,
            {"type": "LineString", "coordinates": g.walk(8, (120, 260))},
            shift=pick(["MORNING", "NIGHT"]),
        )
    for i in range(1, 3):
        g.add(
            f"SIM-RD-WZ-{i:03d}",
            f"Sample road work zone {i}",
            AssetCategory.ROAD,
            {"type": "Polygon", "coordinates": g.box(60, 18)},
            feature="work_zone",
        )

    return {
        "type": "FeatureCollection",
        "metadata": {
            "data_source": sources.SIMULATED,
            "seed": seed,
            "bbox": bbox.as_list(),
            "disclaimer": sources.SIMULATED_DISCLAIMER,
        },
        "features": g.features,
    }
