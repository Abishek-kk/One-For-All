"""Create the prototype demo accounts that do not exist yet.

    python -m app.auth.demo_users                 # password: UrbanATC@2026
    python -m app.auth.demo_users --reset         # also reset existing demo accounts' role,
                                                  # department, status and password
    python -m app.auth.demo_users --password X    # another password
    python -m app.auth.demo_users --set-password someone@city.gov.in --password X

Existing accounts are left alone by default, so changes made in the administrator website's
Settings (passwords, deactivations, role changes) survive a restart.

Needs DATABASE_URL and the migrations applied (`alembic upgrade head`). Departments and roles
come from the seed migration.
"""

import argparse
import sys

from sqlalchemy import select

from app.auth.passwords import hash_password
from app.core.config import get_settings
from app.db.session import Database
from app.models import Department, Role, User
from app.models.enums import DepartmentCode, RoleCode

DEFAULT_PASSWORD = "UrbanATC@2026"  # noqa: S105 (prototype demo accounts only)

# (employee ID, full name, email, role, department)
DEMO_USERS: list[tuple[str, str, str, RoleCode, DepartmentCode | None]] = [
    (
        "CA-0001",
        "Central Administrator",
        "central.admin@urbanatc.demo",
        RoleCode.CENTRAL_ADMIN,
        None,
    ),
    (
        "WM-ADMIN",
        "Water Department Admin",
        "water.admin@urbanatc.demo",
        RoleCode.DEPARTMENT_ADMIN,
        DepartmentCode.WATER,
    ),
    (
        "RT-ADMIN",
        "Roads Department Admin",
        "roads.admin@urbanatc.demo",
        RoleCode.DEPARTMENT_ADMIN,
        DepartmentCode.ROADS_TRAFFIC,
    ),
    (
        "EL-ADMIN",
        "Electricity Department Admin",
        "power.admin@urbanatc.demo",
        RoleCode.DEPARTMENT_ADMIN,
        DepartmentCode.ELECTRICITY,
    ),
    (
        "WS-ADMIN",
        "Waste Department Admin",
        "waste.admin@urbanatc.demo",
        RoleCode.DEPARTMENT_ADMIN,
        DepartmentCode.WASTE_MANAGEMENT,
    ),
    (
        "WM-1001",
        "Water Field Worker",
        "water.worker@urbanatc.demo",
        RoleCode.FIELD_WORKER,
        DepartmentCode.WATER,
    ),
    (
        "WM-1002",
        "Second Water Worker",
        "water.worker2@urbanatc.demo",
        RoleCode.FIELD_WORKER,
        DepartmentCode.WATER,
    ),
    (
        "RT-1001",
        "Roads Field Worker",
        "roads.worker@urbanatc.demo",
        RoleCode.FIELD_WORKER,
        DepartmentCode.ROADS_TRAFFIC,
    ),
    (
        "EL-1001",
        "Electricity Field Worker",
        "power.worker@urbanatc.demo",
        RoleCode.FIELD_WORKER,
        DepartmentCode.ELECTRICITY,
    ),
    (
        "WS-1001",
        "Waste Field Worker",
        "waste.worker@urbanatc.demo",
        RoleCode.FIELD_WORKER,
        DepartmentCode.WASTE_MANAGEMENT,
    ),
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.auth.demo_users")
    parser.add_argument("--password", default=DEFAULT_PASSWORD)
    parser.add_argument("--set-password", metavar="EMAIL_OR_EMPLOYEE_ID")
    parser.add_argument(
        "--reset", action="store_true", help="Also reset existing demo accounts to the defaults"
    )
    args = parser.parse_args(argv)

    settings = get_settings()
    if settings.DATABASE_URL is None:
        print("DATABASE_URL is not set (backend/.env).", file=sys.stderr)
        return 1
    database = Database.from_settings(settings)
    with database.session_factory() as session:
        if args.set_password:
            key = args.set_password.strip()
            user = session.scalars(
                select(User).where((User.email == key.lower()) | (User.employee_id == key))
            ).one_or_none()
            if user is None:
                print(f"No user {key}.", file=sys.stderr)
                return 1
            user.password_hash = hash_password(args.password)
            session.commit()
            print(f"Password set for {user.email}.")
            return 0

        roles = {r.code: r for r in session.scalars(select(Role))}
        departments = {d.code: d for d in session.scalars(select(Department))}
        if not roles or not departments:
            print("Roles/departments missing: run `alembic upgrade head` first.", file=sys.stderr)
            return 1
        hashed = hash_password(args.password)
        created = 0
        for employee_id, name, email, role, department in DEMO_USERS:
            user = session.scalars(
                select(User).where((User.email == email) | (User.employee_id == employee_id))
            ).first()
            if user is None:
                user = User(employee_id=employee_id, full_name=name, email=email)
                session.add(user)
                created += 1
            elif not args.reset:
                continue
            user.role_id = roles[role].id
            user.department_id = departments[department].id if department else None
            user.is_active = True
            user.password_hash = hashed
        session.commit()
    database.dispose()

    mode = "reset" if args.reset else f"{created} created, existing accounts unchanged"
    print(f"Demo accounts ready ({mode}). Default password: {args.password}")
    for employee_id, _name, email, role, _dept in DEMO_USERS:
        print(f"  {role:<17} {email:<32} (employee ID {employee_id})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
