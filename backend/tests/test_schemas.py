"""Pydantic schema validation and ORM -> response serialization, without a database."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from geoalchemy2.shape import from_shape
from pydantic import ValidationError
from shapely.geometry import LineString, Point

from app.models import Incident, InfrastructureAsset, Notification
from app.models.enums import (
    AssetCategory,
    AssetVerificationStatus,
    DataReliability,
    IncidentStatus,
    NotificationType,
    Priority,
    Severity,
)
from app.schemas.asset import InfrastructureAssetCreate, InfrastructureAssetResponse
from app.schemas.coordination import (
    ActionPlanCreate,
    ApprovalUpdate,
    TaskProgressUpdateCreate,
    VerificationUpdate,
)
from app.schemas.incident import IncidentCreate, IncidentResponse, PlannedWorkCreate
from app.schemas.organization import UserCreate
from app.schemas.records import EvidenceCreate, NotificationCreate, NotificationResponse
from app.utils.geo import db_to_geojson, geojson_to_db

NOW = datetime(2026, 12, 17, 9, 30, tzinfo=UTC)
CHENNAI = {"type": "Point", "coordinates": [80.2707, 13.0827]}


# ------------------------------------------------------------------------- GeoJSON


@pytest.mark.parametrize(
    "geometry",
    [
        {"type": "Point", "coordinates": [181, 0]},
        {"type": "Point", "coordinates": [0, 91]},
        {"type": "LineString", "coordinates": [[80.0, 13.0]]},
        {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1]]]},
        {"type": "GeometryCollection", "geometries": []},
    ],
    ids=["lon-range", "lat-range", "short-line", "open-ring", "unsupported-type"],
)
def test_invalid_geojson_is_rejected(geometry: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        InfrastructureAssetCreate(
            asset_code="WM-PIPE-1",
            name="Main",
            category=AssetCategory.WATER_PIPELINE,
            department_id=uuid.uuid4(),
            geometry=geometry,  # type: ignore[arg-type]
            data_source="survey",
        )


@pytest.mark.parametrize(
    "geometry",
    [
        CHENNAI,
        {"type": "LineString", "coordinates": [[80.27, 13.08], [80.28, 13.09]]},
        {"type": "Polygon", "coordinates": [[[80, 13], [80.01, 13], [80.01, 13.01], [80, 13]]]},
        {"type": "MultiLineString", "coordinates": [[[80, 13], [80.1, 13.1]]]},
    ],
)
def test_geojson_round_trips_through_postgis_values(geometry: dict[str, object]) -> None:
    element = geojson_to_db(geometry)

    assert element.srid == 4326
    result = db_to_geojson(element)
    assert result["type"] == geometry["type"]  # type: ignore[index]


def test_self_intersecting_polygon_is_rejected() -> None:
    bowtie = {"type": "Polygon", "coordinates": [[[0, 0], [1, 1], [1, 0], [0, 1], [0, 0]]]}
    with pytest.raises(ValueError, match="not valid"):
        geojson_to_db(bowtie)


# ------------------------------------------------------------------- create schemas


def _planned_work(**overrides: object) -> dict[str, object]:
    values: dict[str, object] = {
        "title": "Replace sluice valve",
        "description": "Valve at junction is seized.",
        "department_id": uuid.uuid4(),
        "work_type": "VALVE_REPLACEMENT",
        "location_description": "Anna Salai junction",
        "planned_start": NOW,
        "planned_end": NOW + timedelta(hours=4),
    }
    values.update(overrides)
    return values


def test_planned_end_must_follow_start() -> None:
    with pytest.raises(ValidationError, match="planned_end must be later"):
        PlannedWorkCreate(**_planned_work(planned_end=NOW))  # type: ignore[arg-type]


def test_planned_work_requires_timezone_aware_times() -> None:
    with pytest.raises(ValidationError):
        PlannedWorkCreate(**_planned_work(planned_start=datetime(2026, 12, 17, 9)))  # type: ignore[arg-type]


def test_planned_work_deduplicates_requirements() -> None:
    work = PlannedWorkCreate(
        **_planned_work(coordination_requirements=["ROAD_CLOSURE", "ROAD_CLOSURE"])  # type: ignore[arg-type]
    )
    assert work.coordination_requirements == ["ROAD_CLOSURE"]


def test_incident_requires_a_gps_point() -> None:
    with pytest.raises(ValidationError):
        IncidentCreate(
            title="Burst main",
            description="Water on road",
            incident_type="PIPE_BURST",
            department_id=uuid.uuid4(),
            severity=Severity.HIGH,
            location={"type": "LineString", "coordinates": [[80, 13], [80.1, 13]]},  # type: ignore[arg-type]
        )


def test_action_plan_needs_exactly_one_subject() -> None:
    with pytest.raises(ValidationError, match="exactly one"):
        ActionPlanCreate(title="Plan", description="Steps")
    with pytest.raises(ValidationError, match="exactly one"):
        ActionPlanCreate(
            incident_id=uuid.uuid4(),
            planned_work_id=uuid.uuid4(),
            title="Plan",
            description="Steps",
        )


def test_evidence_attaches_to_exactly_one_record() -> None:
    common = {"file_url": "https://files.example/p.jpg", "file_type": "image/jpeg", "file_size": 10}
    with pytest.raises(ValidationError, match="exactly one"):
        EvidenceCreate(**common)  # type: ignore[arg-type]
    evidence = EvidenceCreate(incident_id=uuid.uuid4(), **common)  # type: ignore[arg-type]
    assert evidence.file_type == "image/jpeg"


def test_verification_decision_cannot_be_pending() -> None:
    with pytest.raises(ValidationError):
        VerificationUpdate(verification_status="PENDING")  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="Explain"):
        VerificationUpdate(verification_status="REJECTED")


def test_rejection_requires_comments() -> None:
    with pytest.raises(ValidationError, match="Comments are required"):
        ApprovalUpdate(decision="REJECTED")
    assert ApprovalUpdate(decision="APPROVED").comments is None


def test_progress_update_requires_percentage() -> None:
    with pytest.raises(ValidationError, match="progress is required"):
        TaskProgressUpdateCreate(update_type="PROGRESS", note="Half done")  # type: ignore[arg-type]


def test_notification_link_is_complete_or_absent() -> None:
    with pytest.raises(ValidationError, match="both"):
        NotificationCreate(
            recipient_id=uuid.uuid4(),
            title="Task",
            message="Assigned",
            notification_type=NotificationType.TASK_ASSIGNED,
            related_entity_type="TASK",  # type: ignore[arg-type]
        )


def test_user_create_normalises_and_refuses_passwords() -> None:
    user = UserCreate(
        employee_id="wm-10482",
        full_name="Abishek Kumar",
        email=" Abishek@City.GOV.in ",
        role_id=uuid.uuid4(),
    )
    assert user.employee_id == "WM-10482"
    assert user.email == "abishek@city.gov.in"

    with pytest.raises(ValidationError, match="Extra inputs"):
        UserCreate(
            employee_id="WM-10482",
            full_name="A",
            email="a@b.in",
            role_id=uuid.uuid4(),
            password="secret",  # type: ignore[call-arg]
        )


# -------------------------------------------------------------- ORM -> response JSON


def test_incident_serializes_with_geojson() -> None:
    incident = Incident(
        id=uuid.uuid4(),
        incident_number="INC-000001",
        title="Burst main",
        description="Water on road",
        incident_type="PIPE_BURST",
        department_id=uuid.uuid4(),
        reported_by=None,
        status=IncidentStatus.REPORTED,
        severity=Severity.HIGH,
        priority=Priority.MEDIUM,
        situation=None,
        location=from_shape(Point(80.2707, 13.0827), srid=4326),
        location_description=None,
        geometry=None,
        reported_at=NOW,
        updated_at=NOW,
        resolved_at=None,
    )

    data = IncidentResponse.model_validate(incident).model_dump(mode="json")

    assert data["location"] == {"type": "Point", "coordinates": [80.2707, 13.0827]}
    assert data["status"] == "REPORTED"
    assert data["reported_at"] == "2026-12-17T09:30:00Z"


def test_asset_serializes_line_geometry() -> None:
    asset = InfrastructureAsset(
        id=uuid.uuid4(),
        asset_code="WM-PIPE-1",
        name="Trunk main",
        category=AssetCategory.WATER_PIPELINE,
        department_id=uuid.uuid4(),
        description=None,
        geometry=from_shape(LineString([(80.27, 13.08), (80.28, 13.09)]), srid=4326),
        location=from_shape(Point(80.275, 13.085), srid=4326),
        properties={"diameter_mm": 600},
        data_source="Water Board GIS 2024",
        data_reliability=DataReliability.MEDIUM,
        verification_status=AssetVerificationStatus.UNVERIFIED,
        last_verified_at=None,
        created_at=NOW,
        updated_at=NOW,
    )

    data = InfrastructureAssetResponse.model_validate(asset).model_dump(mode="json")

    assert data["geometry"]["type"] == "LineString"
    assert data["verification_status"] == "UNVERIFIED"
    assert data["properties"] == {"diameter_mm": 600}


def test_notification_serializes() -> None:
    notification = Notification(
        id=uuid.uuid4(),
        recipient_id=uuid.uuid4(),
        title="New task",
        message="Inspect valve",
        notification_type=NotificationType.TASK_ASSIGNED,
        related_entity_type=None,
        related_entity_id=None,
        is_read=False,
        created_at=NOW,
        read_at=None,
    )
    assert NotificationResponse.model_validate(notification).is_read is False
