"""Authentication and authorization against a real PostgreSQL + PostGIS database.

Firebase is still MOCKED (FakeTokenVerifier): the database side, meaning user lookup, account
linking, inactive accounts and department-scoped queries, is real.
"""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import service
from app.auth.firebase import VerifiedToken
from app.core.config import Settings
from app.core.exceptions import PermissionDeniedError
from app.core.security import Permission, ensure_record_access, scope_filter
from app.db.session import get_db
from app.main import create_app
from app.models import AuditLog, Department, Role, User, Verification
from app.models.enums import DepartmentCode, RoleCode, VerificationReferenceType
from tests.auth_helpers import FakeTokenVerifier

pytestmark = pytest.mark.integration


def _department(session: Session, code: DepartmentCode) -> Department:
    return session.scalars(select(Department).where(Department.code == code)).one()


def _role(session: Session, code: RoleCode) -> Role:
    return session.scalars(select(Role).where(Role.code == code)).one()


@pytest.fixture
def people(session: Session) -> dict[str, User]:
    water = _department(session, DepartmentCode.WATER)
    power = _department(session, DepartmentCode.ELECTRICITY)
    specs = {
        "worker": ("WM-20001", RoleCode.FIELD_WORKER, water, True, "uid-worker"),
        "colleague": ("WM-20002", RoleCode.FIELD_WORKER, water, True, "uid-colleague"),
        "water_admin": ("WM-20003", RoleCode.DEPARTMENT_ADMIN, water, True, "uid-water-admin"),
        "power_admin": ("EL-20004", RoleCode.DEPARTMENT_ADMIN, power, True, "uid-power-admin"),
        "central": ("CA-20005", RoleCode.CENTRAL_ADMIN, None, True, "uid-central"),
        "inactive": ("WM-20006", RoleCode.FIELD_WORKER, water, False, "uid-inactive"),
        "unlinked": ("WM-20007", RoleCode.FIELD_WORKER, water, True, None),
    }
    users = {}
    for key, (employee_id, role, department, active, uid) in specs.items():
        user = User(
            employee_id=employee_id,
            full_name=key.replace("_", " ").title(),
            email=f"{key}@city.gov.in",
            role=_role(session, role),
            department=department,
            is_active=active,
            firebase_uid=uid,
        )
        session.add(user)
        users[key] = user
    session.flush()
    return users


def token(uid: str, email: str | None = None, verified: bool = False) -> VerifiedToken:
    return VerifiedToken(uid=uid, email=email, email_verified=verified)


@pytest.fixture
def api(session: Session, db_settings: Settings, people: dict[str, User]) -> Iterator[TestClient]:
    """The real app, sharing the test's rolled-back session, with Firebase mocked."""
    app = create_app(db_settings)
    app.state.token_verifier = FakeTokenVerifier(
        {
            f"token-{key}": token(user.firebase_uid)
            for key, user in people.items()
            if user.firebase_uid
        }
        | {
            "token-stranger": token("uid-stranger", "stranger@city.gov.in", verified=True),
            "token-link": token("uid-new", "unlinked@city.gov.in", verified=True),
            "token-link-unverified": token("uid-new", "unlinked@city.gov.in", verified=False),
        }
    )
    app.dependency_overrides[get_db] = lambda: session
    with TestClient(app) as client:
        yield client


def get(api: TestClient, path: str, who: str) -> dict[str, object]:
    response = api.get(path, headers={"Authorization": f"Bearer token-{who}"})
    return {"status": response.status_code, **response.json()}


# ------------------------------------------------------------------------- sign-in


def test_valid_user_auth_me(api: TestClient, people: dict[str, User]) -> None:
    body = get(api, "/api/v1/auth/me", "water_admin")
    assert body["status"] == 200
    assert body["id"] == str(people["water_admin"].id)
    assert body["email"] == "water_admin@city.gov.in"
    assert body["role"] == {"code": "DEPARTMENT_ADMIN", "name": "Department Administrator"}
    assert body["department"]["code"] == "WATER"  # type: ignore[index]
    assert body["account_status"] == "ACTIVE"


def test_users_me_returns_profile_without_secrets(api: TestClient) -> None:
    body = get(api, "/api/v1/users/me", "worker")
    assert body["status"] == 200
    assert body["employee_id"] == "WM-20001"
    assert "firebase_uid" not in body
    assert "uid-worker" not in str(body)


def test_permissions_come_from_the_database(api: TestClient) -> None:
    body = get(api, "/api/v1/auth/permissions", "central")
    assert body["scope"] == "CITY"
    assert Permission.USER_MANAGE in body["permissions"]  # type: ignore[operator]
    body = get(api, "/api/v1/auth/permissions", "worker")
    assert body["scope"] == "OWN"
    assert Permission.USER_MANAGE not in body["permissions"]  # type: ignore[operator]


def test_inactive_user_is_rejected(api: TestClient) -> None:
    for path in ("/api/v1/auth/me", "/api/v1/users/me"):
        body = get(api, path, "inactive")
        assert body["status"] == 403
        assert body["error"]["code"] == "account_inactive"  # type: ignore[index]


def test_user_of_deactivated_department_is_rejected(
    api: TestClient, session: Session, people: dict[str, User]
) -> None:
    people["power_admin"].department.is_active = False  # type: ignore[union-attr]
    session.flush()
    assert get(api, "/api/v1/auth/me", "power_admin")["status"] == 403


def test_unprovisioned_identity_is_rejected_not_registered(
    api: TestClient, session: Session
) -> None:
    body = get(api, "/api/v1/auth/me", "stranger")
    assert body["status"] == 403
    assert body["error"]["code"] == "account_not_provisioned"  # type: ignore[index]
    assert session.scalar(select(User).where(User.email == "stranger@city.gov.in")) is None


def test_first_sign_in_links_by_verified_email(
    api: TestClient, session: Session, people: dict[str, User]
) -> None:
    body = get(api, "/api/v1/auth/me", "link")
    assert body["status"] == 200
    assert body["id"] == str(people["unlinked"].id)
    session.refresh(people["unlinked"])
    assert people["unlinked"].firebase_uid == "uid-new"
    audit = session.scalars(
        select(AuditLog).where(AuditLog.action == service.IDENTITY_LINKED_ACTION)
    ).one()
    assert audit.entity_id == people["unlinked"].id


def test_unverified_email_is_never_linked(
    api: TestClient, session: Session, people: dict[str, User]
) -> None:
    body = get(api, "/api/v1/auth/me", "link-unverified")
    assert body["status"] == 403
    session.refresh(people["unlinked"])
    assert people["unlinked"].firebase_uid is None


def test_email_already_linked_to_another_identity_is_not_taken_over(
    session: Session, people: dict[str, User]
) -> None:
    hijack = token("uid-attacker", "worker@city.gov.in", verified=True)
    with pytest.raises(PermissionDeniedError):
        service.authenticate(session, hijack)
    session.refresh(people["worker"])
    assert people["worker"].firebase_uid == "uid-worker"


def test_firebase_uid_is_unique(session: Session, people: dict[str, User]) -> None:
    people["colleague"].firebase_uid = "uid-worker"
    with pytest.raises(IntegrityError, match="uq_users_firebase_uid"):
        session.flush()
    session.rollback()


# ------------------------------------------------------------- department isolation


@pytest.fixture
def verifications(session: Session, people: dict[str, User]) -> dict[str, Verification]:
    water = people["worker"].department_id
    power = people["power_admin"].department_id
    rows = {
        "water_by_worker": (water, people["worker"]),
        "water_by_colleague": (water, people["colleague"]),
        "power_by_admin": (power, people["power_admin"]),
    }
    created = {}
    for key, (department_id, requester) in rows.items():
        row = Verification(
            reference_type=VerificationReferenceType.INCIDENT,
            reference_id=uuid.uuid4(),
            department_id=department_id,
            requested_by=requester.id,
        )
        session.add(row)
        created[key] = row
    session.flush()
    return created


def _visible(session: Session, who: User, rows: dict[str, Verification]) -> set[str]:
    user = service.authenticate(session, token(str(who.firebase_uid)))
    clause = scope_filter(
        user,
        department_column=Verification.department_id,
        owner_columns=[Verification.requested_by],
    )
    ids = set(
        session.scalars(
            select(Verification.id).where(
                clause, Verification.id.in_([row.id for row in rows.values()])
            )
        )
    )
    return {key for key, row in rows.items() if row.id in ids}


def test_scoped_queries_isolate_departments(
    session: Session, people: dict[str, User], verifications: dict[str, Verification]
) -> None:
    assert _visible(session, people["central"], verifications) == set(verifications)
    assert _visible(session, people["water_admin"], verifications) == {
        "water_by_worker",
        "water_by_colleague",
    }
    assert _visible(session, people["power_admin"], verifications) == {"power_by_admin"}
    assert _visible(session, people["worker"], verifications) == {"water_by_worker"}


def test_cross_department_record_access_is_denied(
    session: Session, people: dict[str, User], verifications: dict[str, Verification]
) -> None:
    water_admin = service.authenticate(session, token("uid-water-admin"))
    worker = service.authenticate(session, token("uid-worker"))
    other = verifications["power_by_admin"]
    with pytest.raises(PermissionDeniedError):
        ensure_record_access(
            water_admin, Permission.REPORT_VERIFY, department_id=other.department_id
        )
    colleague_row = verifications["water_by_colleague"]
    with pytest.raises(PermissionDeniedError):
        ensure_record_access(
            worker,
            Permission.SUBMISSION_READ_OWN,
            department_id=colleague_row.department_id,
            owner_ids=[colleague_row.requested_by],
        )
    own = verifications["water_by_worker"]
    ensure_record_access(
        worker,
        Permission.SUBMISSION_READ_OWN,
        department_id=own.department_id,
        owner_ids=[own.requested_by],
    )
