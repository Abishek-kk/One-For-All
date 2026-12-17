"""Cascading impacts, confidence and risk (deterministic, no database)."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from app.gis.dependencies import Dependency
from app.intelligence import assessment, cascade
from app.intelligence.classification import classify
from app.models.enums import (
    ConfidenceLevel,
    ImpactStatus,
    RelationshipBasis,
    RiskLevel,
)

NOW = datetime.now(UTC)
B = RelationshipBasis
DEPTS = {
    code: {"id": uuid.uuid4(), "code": code, "name": code}
    for code in ("WATER", "ROADS_TRAFFIC", "ELECTRICITY")
}


def rec(code: str, category: str, dept: str, status: str = "UNVERIFIED", **kw: Any) -> dict:
    return {
        "entity_id": uuid.uuid5(uuid.NAMESPACE_DNS, code),
        "entity_type": kw.pop("entity_type", "INFRASTRUCTURE_ASSET"),
        "reference": code,
        "name": code,
        "category": category,
        "department": DEPTS[dept] if dept else None,
        "data_source": "SIMULATED" if status == "SIMULATED" else "OFFICIAL:T",
        "verification_status": "UNVERIFIED",
        "reliability": {"status": status, "simulated": status == "SIMULATED"},
        **kw,
    }


def near(item: dict, distance: float = 20, inside: bool = False) -> dict:
    return {
        **item,
        "relationship_type": "WITHIN_AFFECTED_AREA" if inside else "SPATIAL_PROXIMITY",
        "distance_meters": 0 if inside else distance,
        "explanation": "near",
    }


def run(
    nearby: list[dict],
    *,
    text: str = "Water main leak",
    verified: bool = False,
    deps: list[Dependency] = (),  # type: ignore[assignment]
    others: list[dict] = (),  # type: ignore[assignment]
    depth: int = 2,
    places: list[dict] = (),  # type: ignore[assignment]
) -> dict[str, Any]:
    incident = rec("INC-1", "PIPELINE_LEAKAGE", "WATER", "VERIFIED" if verified else "UNVERIFIED")
    pool = {r["reference"]: r for r in others}
    return cascade.analyse(
        cascade.CascadeInput(
            incident=incident,
            classification=classify(
                incident_type="WATER_PIPELINE_LEAKAGE",
                title="Leak",
                description=text,
                reported_department="WATER",
            ),
            report_text=text,
            first_order={
                "nearby_infrastructure": nearby,
                "nearby_important_places": list(places),
                "omitted_relationships": 0,
            },
            dependencies=list(deps),
            lookup_assets=lambda codes: [pool[c] for c in codes if c in pool],
            max_depth=depth,
        )
    )


def by_ref(result: dict, source: str) -> dict[str, dict]:
    return {i["entity"]["reference"]: i for i in result["impacts"] if i["source"] == source}


def test_first_order_statuses() -> None:
    result = run(
        [
            near(rec("PIPE-1", "WATER_PIPELINE", "WATER"), inside=True),
            near(rec("PIPE-2", "WATER_PIPELINE", "WATER")),
            near(rec("SIM-TRF", "ELECTRICITY_ASSET", "ELECTRICITY", "SIMULATED")),
        ],
        verified=True,
    )
    gis = by_ref(result, "GIS")
    assert gis["PIPE-1"]["status"] is ImpactStatus.CONFIRMED  # verified + inside drawn area
    assert gis["PIPE-2"]["status"] is ImpactStatus.POTENTIAL
    assert gis["SIM-TRF"]["status"] is ImpactStatus.UNVERIFIED  # simulated never confirmed
    assert gis["PIPE-1"]["confidence_level"] is ConfidenceLevel.HIGH


def test_unverified_incident_is_never_confirmed() -> None:
    result = run([near(rec("PIPE-1", "WATER_PIPELINE", "WATER"), inside=True)])
    assert by_ref(result, "GIS")["PIPE-1"]["status"] is ImpactStatus.POTENTIAL


def test_rule_status_depends_on_reported_condition() -> None:
    road = near(rec("RD-1", "ROAD", "ROADS_TRAFFIC"))
    quiet = by_ref(run([road], text="Water main leak"), "RULE")["RD-1"]
    assert quiet["status"] is ImpactStatus.UNKNOWN
    assert quiet["department"] == "ROADS_TRAFFIC"
    flooded = run([road], text="Leak flooding the carriageway")
    rules = [i for i in flooded["impacts"] if i["source"] == "RULE"]
    assert {i["rule_id"] for i in rules} == {"WATER_TO_ROAD_SURFACE", "OBSTRUCTION_TO_TRAFFIC"}
    surface = next(i for i in rules if i["rule_id"] == "WATER_TO_ROAD_SURFACE")
    assert surface["status"] is ImpactStatus.POTENTIAL
    assert flooded["affected_departments"][0]["department"] == "ROADS_TRAFFIC"


def test_electrical_exposure_on_simulated_asset_is_unverified() -> None:
    trf = near(rec("SIM-TRF", "ELECTRICITY_ASSET", "ELECTRICITY", "SIMULATED"))
    rule = by_ref(run([trf], text="Leak next to the transformer"), "RULE")["SIM-TRF"]
    assert rule["rule_id"] == "WATER_TO_ELECTRICAL_EXPOSURE"
    assert rule["status"] is ImpactStatus.UNVERIFIED


def test_dependency_chains_basis_and_depth() -> None:
    trf = near(rec("TRF-1", "ELECTRICITY_ASSET", "ELECTRICITY"))
    pump = rec("PS-1", "WATER_ASSET", "WATER")
    tank = rec("TANK-1", "WATER_ASSET", "WATER")
    deps = [
        Dependency("PS-1", "TRF-1", "POWER_SUPPLY", B.CONFIRMED, "Map 3"),
        Dependency("TANK-1", "PS-1", "WATER_SUPPLY", B.ASSUMED),
        Dependency("HIDDEN-1", "TRF-1", "POWER_SUPPLY", B.CONFIRMED, "x"),
    ]
    result = run([trf], deps=deps, others=[pump, tank], depth=2)
    chains = by_ref(result, "DEPENDENCY_CONFIG")
    assert chains["PS-1"]["status"] is ImpactStatus.POTENTIAL
    assert chains["PS-1"]["order"] == 2
    assert chains["TANK-1"]["status"] is ImpactStatus.UNVERIFIED  # assumed link in the chain
    assert chains["TANK-1"]["basis"] is B.ASSUMED
    assert chains["TANK-1"]["path"] == ["INC-1", "TRF-1", "PS-1", "TANK-1"]
    assert result["omitted_relationships"] == 1  # HIDDEN-1 not visible / not found
    shallow = by_ref(run([trf], deps=deps, others=[pump, tank], depth=1), "DEPENDENCY_CONFIG")
    assert set(shallow) == {"PS-1"}


def test_no_infrastructure_means_no_impacts() -> None:
    result = run([])
    assert result["impacts"] == []
    assert result["affected_departments"] == []


REPORT = {
    "description": "Large burst main flooding the road near the bus stop",
    "location_description": "MG Road",
    "gps_available": True,
    "evidence_count": 2,
    "situation": "ONGOING",
}


def impact(status: ImpactStatus, source: str = "GIS", rel: str = "VERIFIED") -> dict:
    return {
        "status": status,
        "source": source,
        "basis": B.CONFIRMED,
        "entity": {
            "entity_type": "INFRASTRUCTURE_ASSET",
            "reliability_status": rel,
            "simulated": rel == "SIMULATED",
            "category": "ROAD",
            "name": "x",
        },  # fmt: skip
    }


def test_confidence_levels() -> None:
    def level(report: dict, reliability: str, impacts: list, age: float = 1) -> dict:
        return assessment.confidence(
            report=report,
            incident_reliability=reliability,
            incident_updated_at=NOW - timedelta(hours=age),
            impacts=impacts,
            now=NOW,
        )

    good = [impact(ImpactStatus.POTENTIAL)]
    high = level(REPORT, "VERIFIED", good)
    assert high["level"] is ConfidenceLevel.HIGH
    assert 0 <= high["heuristic_score"] <= 1
    assert "not a calibrated probability" in high["score_label"]
    capped = level(REPORT, "UNVERIFIED", good)
    assert capped["level"] is ConfidenceLevel.MEDIUM
    assert any("not verified" in r for r in capped["reasons"])
    assert level({**REPORT, "gps_available": False}, "VERIFIED", good)["level"] is (
        ConfidenceLevel.INSUFFICIENT_DATA
    )
    assert level({"gps_available": True}, "VERIFIED", good)["level"] is (
        ConfidenceLevel.INSUFFICIENT_DATA
    )
    simulated = level(REPORT, "UNVERIFIED", [impact(ImpactStatus.UNVERIFIED, rel="SIMULATED")], 200)
    assert simulated["factors"]["infrastructure_data_quality"]["value"] == 0
    assert simulated["level"] is ConfidenceLevel.LOW
    assert abs(sum(assessment.WEIGHTS.values()) - 1) < 1e-9


def test_risk_levels() -> None:
    def risk(severity: str, situation: str | None, text: str, impacts=(), depts=()) -> dict:
        return assessment.risk(
            severity=severity,
            situation=situation,
            report_text=text,
            impacts=list(impacts),
            affected_departments=list(depts),
            confidence_level=ConfidenceLevel.MEDIUM,
        )

    low = risk("LOW", None, "Small leak")
    assert low["level"] is RiskLevel.LOW and not low["requires_immediate_human_review"]
    place = {"entity_type": "PLACE", "category": "HOSPITAL", "name": "H"}
    hospital = {"status": ImpactStatus.POTENTIAL, "source": "GIS", "basis": B.SPATIAL,
                "entity": place}  # fmt: skip
    depts = [{"department": "ROADS_TRAFFIC", "status": ImpactStatus.POTENTIAL},
             {"department": "ELECTRICITY", "status": ImpactStatus.UNKNOWN}]  # fmt: skip
    high = risk("HIGH", "ESCALATING", "Burst main", [hospital], depts)
    assert high["points"] == 2 + 1 + 2 + 2  # severity, 1 known dept, hospital, escalating
    assert high["level"] is RiskLevel.HIGH
    critical = risk("HIGH", "ESCALATING", "Live wire sparking, one person injured", [hospital])
    assert critical["level"] is RiskLevel.CRITICAL
    assert critical["requires_immediate_human_review"]
    floor = risk("CRITICAL", None, "Leak")
    assert floor["level"] is RiskLevel.HIGH and floor["floors_applied"]
    assert floor["requires_immediate_human_review"]
    weak = assessment.risk(
        severity="LOW", situation=None, report_text="x", impacts=[], affected_departments=[],
        confidence_level=ConfidenceLevel.INSUFFICIENT_DATA,
    )  # fmt: skip
    assert weak["provisional"] and "Provisional" in weak["explanation"]
