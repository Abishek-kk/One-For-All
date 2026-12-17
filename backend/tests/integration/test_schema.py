"""The Phase 03 schema, migrated into a real PostgreSQL + PostGIS database."""

import re
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from geoalchemy2.shape import from_shape
from shapely.geometry import LineString, Point, Polygon
from sqlalchemy import func, inspect, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from alembic import command
from app.db.base import Base
from app.db.session import Database
from app.models import (
    ActionPlan,
    Approval,
    AuditLog,
    Department,
    Evidence,
    Incident,
    InfrastructureAsset,
    Notification,
    PlannedWork,
    Role,
    Task,
    TaskProgressUpdate,
    User,
    Verification,
)
from app.models.enums import (
    ActionPlanStatus,
    ApprovalDecision,
    AssetCategory,
    DepartmentCode,
    EntityType,
    NotificationType,
    RoleCode,
    Severity,
    TaskStatus,
    TaskUpdateType,
    VerificationReferenceType,
    VerificationStatus,
)
from app.schemas.asset import InfrastructureAssetResponse
from app.schemas.incident import IncidentResponse
from tests.integration.conftest import alembic_config

pytestmark = pytest.mark.integration

NOW = datetime.now(UTC)


def point(lon: float = 80.2707, lat: float = 13.0827):  # noqa: ANN201
    return from_shape(Point(lon, lat), srid=4326)


def violates(session: Session, constraint: str, action: Callable[[], None]) -> None:
    """Assert that `action` (plus a flush) breaks the named constraint, then carry on."""
    with pytest.raises(IntegrityError, match=constraint), session.begin_nested():
        action()
        session.flush()


def violates_sql(session: Session, constraint: str, sql: str, **params: object) -> None:
    """Assert that a raw SQL statement breaks the named constraint, then carry on."""
    with pytest.raises(IntegrityError, match=constraint), session.begin_nested():
        session.execute(text(sql), params)


# --------------------------------------------------------------------------- fixtures


@pytest.fixture
def water(session: Session) -> Department:
    return session.scalars(select(Department).where(Department.code == DepartmentCode.WATER)).one()


@pytest.fixture
def worker(session: Session, water: Department) -> User:
    role = session.scalars(select(Role).where(Role.code == RoleCode.FIELD_WORKER)).one()
    user = User(
        employee_id="WM-10482",
        full_name="Abishek Kumar",
        email="abishek@city.gov.in",
        department=water,
        role=role,
    )
    session.add(user)
    session.flush()
    return user


@pytest.fixture
def incident(session: Session, water: Department, worker: User) -> Incident:
    record = Incident(
        title="Water main burst",
        description="Water flowing across the road near the bus stand.",
        incident_type="PIPE_BURST",
        department=water,
        reporter=worker,
        severity=Severity.HIGH,
        location=point(),
    )
    session.add(record)
    session.flush()
    return record


# -------------------------------------------------------------------- tables and data


def test_migrations_create_every_table(session: Session) -> None:
    tables = set(inspect(session.connection()).get_table_names())

    assert tables == set(Base.metadata.tables) | {"alembic_version", "spatial_ref_sys"}


def test_reference_data_is_seeded(session: Session) -> None:
    departments = dict(session.execute(select(Department.code, Department.name)).tuples().all())
    roles = set(session.scalars(select(Role.code)))

    assert departments == {
        DepartmentCode.WATER: "Water Management",
        DepartmentCode.ROADS_TRAFFIC: "Roads & Traffic",
        DepartmentCode.ELECTRICITY: "Electricity",
        DepartmentCode.WASTE_MANAGEMENT: "Waste Management",
    }
    assert roles == set(RoleCode)


def test_models_match_the_migrated_database(database: Database) -> None:
    def include_name(name: str | None, type_: str, parent_names: object) -> bool:
        return not (type_ == "table" and name == "spatial_ref_sys")

    with database.engine.connect() as connection:
        context = MigrationContext.configure(
            connection, opts={"compare_type": True, "include_name": include_name}
        )
        differences = compare_metadata(context, Base.metadata)

    assert differences == []


# ------------------------------------------------------------------------ relationships


def test_relationships_load_from_the_database(
    session: Session, water: Department, worker: User, incident: Incident
) -> None:
    plan = ActionPlan(incident=incident, title="Isolate and repair", description="Steps")
    task = Task(
        action_plan=plan,
        assignee=worker,
        department=water,
        title="Close valve V-12",
        description="Isolate the section",
    )
    session.add_all(
        [
            plan,
            task,
            Approval(action_plan=plan),
            Evidence(
                uploader=worker,
                incident=incident,
                file_url="https://files.example/1.jpg",
                file_type="image/jpeg",
                file_size=2048,
                location=point(),
            ),
            TaskProgressUpdate(
                task=task,
                author=worker,
                update_type=TaskUpdateType.PROGRESS,
                note="Valve closed",
                progress=40,
            ),
            Notification(
                recipient=worker,
                title="New task",
                message="Close valve V-12",
                notification_type=NotificationType.TASK_ASSIGNED,
            ),
        ]
    )
    session.flush()
    session.expire_all()

    reloaded = session.get(User, worker.id)
    assert reloaded is not None
    assert [i.title for i in reloaded.reported_incidents] == ["Water main burst"]
    assert [t.title for t in reloaded.assigned_tasks] == ["Close valve V-12"]
    assert len(reloaded.notifications) == 1
    assert reloaded in session.get_one(Department, water.id).users

    stored_plan = session.get_one(ActionPlan, plan.id)
    assert stored_plan.incident is not None
    assert stored_plan.incident.id == incident.id
    assert [t.id for t in stored_plan.tasks] == [task.id]
    assert [a.decision for a in stored_plan.approvals] == [ApprovalDecision.PENDING]
    assert len(session.get_one(Incident, incident.id).evidence) == 1
    assert session.get_one(Task, task.id).progress_updates[0].progress == 40


def test_reference_numbers_come_from_sequences(session: Session, incident: Incident) -> None:
    second = Incident(
        title="Second",
        description="Another",
        incident_type="LEAK",
        department_id=incident.department_id,
        severity=Severity.LOW,
        location=point(),
    )
    session.add(second)
    session.flush()
    session.refresh(incident)
    session.refresh(second)

    assert re.fullmatch(r"INC-\d{6}", incident.incident_number)
    assert incident.incident_number != second.incident_number


# ---------------------------------------------------------------- keys and constraints


def test_foreign_keys_are_enforced(session: Session, worker: User) -> None:
    violates(
        session,
        "fk_incidents_department_id_departments",
        lambda: session.add(
            Incident(
                title="X",
                description="X",
                incident_type="X",
                department_id=uuid.uuid4(),
                severity=Severity.LOW,
                location=point(),
            )
        ),
    )


def test_referenced_rows_cannot_be_deleted(
    session: Session, water: Department, worker: User
) -> None:
    violates_sql(
        session,
        "fk_users_department_id_departments",
        "DELETE FROM departments WHERE id = :id",
        id=water.id,
    )


def test_unique_constraints(session: Session, worker: User) -> None:
    def duplicate_email() -> None:
        session.add(
            User(
                employee_id="WM-99999",
                full_name="Someone Else",
                email="abishek@city.gov.in",
                role_id=worker.role_id,
            )
        )

    violates(session, "uq_users_email", duplicate_email)
    with pytest.raises(IntegrityError, match="uq_departments_code"), session.begin_nested():
        session.execute(
            text("INSERT INTO departments (code, name) VALUES ('WATER', 'Water Board 2')")
        )


def test_enum_columns_reject_unknown_values(session: Session, incident: Incident) -> None:
    violates_sql(
        session,
        "ck_incidents_incident_status",
        "UPDATE incidents SET status = 'IGNORED' WHERE id = :id",
        id=incident.id,
    )
    violates_sql(
        session,
        "ck_departments_department_code",
        "INSERT INTO departments (code, name) VALUES ('PARKS', 'Parks')",
    )


def test_users_email_must_be_lowercase(session: Session, worker: User) -> None:
    with pytest.raises(IntegrityError, match="ck_users_email_lowercase"), session.begin_nested():
        session.execute(
            text("UPDATE users SET email = 'Abishek@City.gov.in' WHERE id = :id"), {"id": worker.id}
        )


def test_planned_end_must_follow_start(session: Session, water: Department, worker: User) -> None:
    violates(
        session,
        "ck_planned_works_planned_end_after_start",
        lambda: session.add(
            PlannedWork(
                title="Valve",
                description="Replace",
                department=water,
                submitter=worker,
                work_type="VALVE_REPLACEMENT",
                location_description="Junction",
                planned_start=NOW,
                planned_end=NOW - timedelta(hours=1),
            )
        ),
    )


def test_coordination_requirements_are_checked(
    session: Session, water: Department, worker: User
) -> None:
    violates(
        session,
        "ck_planned_works_coordination_requirements_values",
        lambda: session.add(
            PlannedWork(
                title="Valve",
                description="Replace",
                department=water,
                submitter=worker,
                work_type="VALVE_REPLACEMENT",
                location_description="Junction",
                planned_start=NOW,
                planned_end=NOW + timedelta(hours=1),
                coordination_requirements=["FREE_PARKING"],
            )
        ),
    )


def test_generated_plan_is_not_approved(session: Session, incident: Incident) -> None:
    plan = ActionPlan(incident=incident, title="Plan", description="Steps")
    session.add(plan)
    session.flush()
    session.refresh(plan)
    assert plan.status == ActionPlanStatus.PENDING_APPROVAL

    def approve_without_approver() -> None:
        plan.status = ActionPlanStatus.APPROVED

    violates(session, "ck_action_plans_approved_by_a_person", approve_without_approver)


def test_plan_has_exactly_one_subject(session: Session, incident: Incident) -> None:
    violates(
        session,
        "ck_action_plans_exactly_one_subject",
        lambda: session.add(ActionPlan(title="Orphan", description="No subject")),
    )


def test_rejection_needs_comments(session: Session, incident: Incident, worker: User) -> None:
    plan = ActionPlan(incident=incident, title="Plan", description="Steps")
    session.add(plan)
    session.flush()
    violates(
        session,
        "ck_approvals_negative_decision_has_comments",
        lambda: session.add(
            Approval(
                action_plan=plan,
                reviewer=worker,
                decision=ApprovalDecision.REJECTED,
                reviewed_at=func.now(),
            )
        ),
    )


def test_verification_needs_a_verifier(
    session: Session, water: Department, incident: Incident
) -> None:
    pending = Verification(
        reference_type=VerificationReferenceType.INCIDENT,
        reference_id=incident.id,
        department=water,
    )
    session.add(pending)
    session.flush()
    session.refresh(pending)
    assert pending.verification_status == VerificationStatus.PENDING

    violates(
        session,
        "ck_verifications_decision_has_verifier",
        lambda: session.add(
            Verification(
                reference_type=VerificationReferenceType.INCIDENT,
                reference_id=incident.id,
                department=water,
                verification_status=VerificationStatus.VERIFIED,
                verified_at=func.now(),
            )
        ),
    )


def test_evidence_needs_exactly_one_subject(session: Session, worker: User) -> None:
    violates(
        session,
        "ck_evidence_exactly_one_subject",
        lambda: session.add(
            Evidence(
                uploader=worker,
                file_url="https://files.example/1.jpg",
                file_type="image/jpeg",
                file_size=1,
            )
        ),
    )


def test_task_status_timestamps_are_consistent(
    session: Session, water: Department, worker: User
) -> None:
    violates(
        session,
        "ck_tasks_completed_has_timestamp",
        lambda: session.add(
            Task(
                assignee=worker,
                department=water,
                title="T",
                description="T",
                status=TaskStatus.COMPLETED,
            )
        ),
    )


def test_read_notification_needs_read_at(session: Session, worker: User) -> None:
    violates(
        session,
        "ck_notifications_read_has_timestamp",
        lambda: session.add(
            Notification(
                recipient=worker,
                title="T",
                message="M",
                notification_type=NotificationType.GENERAL,
                is_read=True,
            )
        ),
    )


# ---------------------------------------------------------------------------- spatial


def test_assets_store_lines_and_derive_a_location(session: Session, water: Department) -> None:
    pipe = InfrastructureAsset(
        asset_code="WM-PIPE-0001",
        name="Trunk main",
        category=AssetCategory.WATER_PIPELINE,
        department=water,
        geometry=from_shape(LineString([(80.27, 13.08), (80.28, 13.09)]), srid=4326),
        data_source="Water Board GIS 2024",
    )
    session.add(pipe)
    session.flush()
    session.refresh(pipe)

    kind, location_kind, on_line = session.execute(
        select(
            func.GeometryType(InfrastructureAsset.geometry),
            func.GeometryType(InfrastructureAsset.location),
            func.ST_DWithin(InfrastructureAsset.location, InfrastructureAsset.geometry, 1e-9),
        ).where(InfrastructureAsset.id == pipe.id)
    ).one()
    assert (kind, location_kind, on_line) == ("LINESTRING", "POINT", True)
    assert pipe.verification_status == "UNVERIFIED"
    assert pipe.data_reliability == "UNKNOWN"

    data = InfrastructureAssetResponse.model_validate(pipe).model_dump(mode="json")
    assert data["geometry"]["type"] == "LineString"
    assert data["location"]["type"] == "Point"


def test_assets_accept_polygons(session: Session, water: Department) -> None:
    session.add(
        InfrastructureAsset(
            asset_code="WM-RES-0001",
            name="Reservoir",
            category=AssetCategory.WATER_PIPELINE,
            department=water,
            geometry=from_shape(
                Polygon([(80, 13), (80.01, 13), (80.01, 13.01), (80, 13.01)]), srid=4326
            ),
            data_source="Survey",
        )
    )
    session.flush()


def test_unsupported_geometry_types_are_rejected(session: Session, water: Department) -> None:
    violates_sql(
        session,
        "ck_infrastructure_assets_geometry_type",
        "INSERT INTO infrastructure_assets "
        "(asset_code, name, category, department_id, geometry, data_source) "
        "VALUES ('X-1', 'X', 'ROAD', :department, "
        "ST_GeomFromText('GEOMETRYCOLLECTION(POINT(80 13))', 4326), 'test')",
        department=water.id,
    )


def test_other_coordinate_systems_are_rejected(session: Session, incident: Incident) -> None:
    with pytest.raises(DBAPIError, match="SRID"), session.begin_nested():
        session.execute(
            text(
                "UPDATE incidents SET location = ST_SetSRID(ST_MakePoint(8936000, 1469000), 3857) "
                "WHERE id = :id"
            ),
            {"id": incident.id},
        )


def test_spatial_query_finds_nearby_incidents(session: Session, incident: Incident) -> None:
    # About 50 m east of the incident.
    nearby = func.ST_SetSRID(func.ST_MakePoint(80.2712, 13.0827), 4326)
    found = session.scalars(
        select(Incident.id).where(
            func.ST_DWithin(func.Geography(Incident.location), func.Geography(nearby), 100)
        )
    ).all()

    assert incident.id in found


def test_every_geometry_column_has_a_gist_index(session: Session) -> None:
    rows = session.execute(
        text("SELECT tablename, indexname FROM pg_indexes WHERE indexdef ILIKE '%USING gist%'")
    ).all()
    gist = {(table, index) for table, index in rows if table != "spatial_ref_sys"}

    assert gist == {
        ("infrastructure_assets", "ix_infrastructure_assets_geometry"),
        ("infrastructure_assets", "ix_infrastructure_assets_location"),
        ("incidents", "ix_incidents_geometry"),
        ("incidents", "ix_incidents_location"),
        ("planned_works", "ix_planned_works_geometry"),
        ("planned_works", "ix_planned_works_location"),
        ("tasks", "ix_tasks_location"),
        ("evidence", "ix_evidence_location"),
    }


# -------------------------------------------------------------- timestamps and output


def test_timestamps_are_utc(session: Session, incident: Incident, worker: User) -> None:
    session.refresh(incident)
    session.refresh(worker)

    for value in (incident.reported_at, incident.updated_at, worker.created_at):
        assert value.tzinfo is not None
        assert value.utcoffset() == timedelta(0)


def test_incident_serializes_from_the_database(session: Session, incident: Incident) -> None:
    session.expire_all()
    stored = session.get_one(Incident, incident.id)

    data = IncidentResponse.model_validate(stored).model_dump(mode="json")

    assert data["location"] == {"type": "Point", "coordinates": [80.2707, 13.0827]}
    assert data["status"] == "REPORTED"
    assert data["priority"] == "MEDIUM"
    assert data["reported_at"].endswith("Z")


# ------------------------------------------------------------------------- audit log


def test_audit_log_is_append_only(session: Session, worker: User, incident: Incident) -> None:
    entry = AuditLog(
        actor=worker,
        action="INCIDENT_SUBMITTED",
        entity_type=EntityType.INCIDENT,
        entity_id=incident.id,
        new_values={"status": "REPORTED"},
    )
    session.add(entry)
    session.flush()

    for statement in (
        "UPDATE audit_logs SET description = 'rewritten' WHERE id = :id",
        "DELETE FROM audit_logs WHERE id = :id",
    ):
        with pytest.raises(IntegrityError, match="append-only"), session.begin_nested():
            session.execute(text(statement), {"id": entry.id})

    with pytest.raises(IntegrityError, match="append-only"), session.begin_nested():
        session.execute(text("TRUNCATE audit_logs"))


# ------------------------------------------------------------------------ migrations


def test_downgrade_to_base_and_upgrade_again(database: Database) -> None:
    with database.engine.begin() as connection:
        command.downgrade(alembic_config(connection), "base")
    with database.engine.connect() as connection:
        remaining = set(inspect(connection).get_table_names())
    assert remaining <= {"alembic_version"}

    with database.engine.begin() as connection:
        command.upgrade(alembic_config(connection), "head")
    with database.engine.connect() as connection:
        assert set(Base.metadata.tables) <= set(inspect(connection).get_table_names())
