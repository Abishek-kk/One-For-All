"""Rule-based incident classification (no AI, no database)."""

import pytest

from app.intelligence.classification import classify
from app.models.enums import DepartmentCode, IncidentCategory

C = IncidentCategory


@pytest.mark.parametrize(
    ("incident_type", "expected"),
    [
        ("WATER_PIPELINE_LEAKAGE", C.PIPELINE_LEAKAGE),
        ("WATER_SUPPLY_DISRUPTION", C.WATER_SUPPLY_DISRUPTION),
        ("WATER_DRAINAGE_ISSUE", C.DRAINAGE_BLOCKAGE),
        ("ROADS_DAMAGE", C.ROAD_DAMAGE),
        ("ROADS_TRAFFIC_DISRUPTION", C.TRAFFIC_DISRUPTION),
        ("POWER_OUTAGE", C.POWER_DISRUPTION),
        ("POWER_TRANSFORMER_ISSUE", C.ELECTRICAL_INFRASTRUCTURE_DAMAGE),
        ("WASTE_GARBAGE_OVERFLOW", C.WASTE_OVERFLOW),
        ("WASTE_COLLECTION_DELAY", C.COLLECTION_DISRUPTION),
        ("road_excavation", C.ROAD_EXCAVATION),  # a category code itself, any case
    ],
)
def test_incident_type_maps_to_category(incident_type: str, expected: IncidentCategory) -> None:
    result = classify(
        incident_type=incident_type, title="Report", description="", reported_department=None
    )
    assert result.category is expected
    assert result.source == "INCIDENT_TYPE"
    assert incident_type in result.explanation


def test_keywords_when_type_is_unknown() -> None:
    result = classify(
        incident_type="OTHER",
        title="Burst pipe",
        description="Water main leak gushing onto the street",
        reported_department=DepartmentCode.WATER,
    )
    assert result.category is C.PIPELINE_LEAKAGE
    assert result.department is DepartmentCode.WATER
    assert result.source == "KEYWORDS"
    assert {"burst", "pipe", "water main", "leak", "gushing"} <= set(result.matched_keywords)


def test_examples_from_each_department() -> None:
    def category(title: str, description: str) -> IncidentCategory | None:
        return classify(
            incident_type="OTHER", title=title, description=description, reported_department=None
        ).category

    assert category("Garbage bins overflowing", "Rubbish on the footpath") is C.WASTE_OVERFLOW
    assert category("Power cut", "No electricity since the transformer tripped") in (
        C.POWER_DISRUPTION,
        C.ELECTRICAL_INFRASTRUCTURE_DAMAGE,
    )
    assert category("Huge pothole", "Crack across the lane, sinkhole forming") is C.ROAD_DAMAGE
    assert category("Drain clogged", "Sewer manhole overflowing, stagnant water") is (
        C.DRAINAGE_BLOCKAGE
    )


def test_unknown_when_nothing_matches() -> None:
    result = classify(
        incident_type="OTHER", title="Hello", description="Something odd", reported_department=None
    )
    assert result.category is None
    assert result.label == "UNKNOWN"
    assert result.source == "NONE"
    assert "administrator" in result.notes[0]


def test_text_disagreeing_with_type_and_department_is_noted() -> None:
    result = classify(
        incident_type="WASTE_COLLECTION_DELAY",
        title="Transformer sparking",
        description="Live wire and sparks from the transformer cable",
        reported_department=DepartmentCode.WATER,
    )
    assert result.category is C.COLLECTION_DISRUPTION
    assert any("ELECTRICAL_INFRASTRUCTURE_DAMAGE" in note for note in result.notes)
    assert any("reported to WATER" in note for note in result.notes)
