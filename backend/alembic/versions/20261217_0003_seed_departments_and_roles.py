"""Seed reference data: the four departments and the three roles.

Revision ID: 20261217_0003
Revises: 20261217_0002
Create Date: 2026-12-17

These rows are required reference data (users, assets, incidents and tasks point at them),
not demo data. Names match the mobile app. Re-running is safe: existing codes are skipped.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261217_0003"
down_revision: str | Sequence[str] | None = "20261217_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DEPARTMENTS = (
    ("WATER", "Water Management", "Water supply, pipelines, valves and pumping stations."),
    ("ROADS_TRAFFIC", "Roads & Traffic", "Roads, signals, diversions and traffic management."),
    ("ELECTRICITY", "Electricity", "Power lines, substations, transformers and street lighting."),
    ("WASTE_MANAGEMENT", "Waste Management", "Collection routes, bins and waste facilities."),
)

ROLES = (
    ("FIELD_WORKER", "Field Worker", "Reports, verifies and carries out assigned work on site."),
    (
        "DEPARTMENT_ADMIN",
        "Department Administrator",
        "Reviews reports and manages work within one department.",
    ),
    (
        "CENTRAL_ADMIN",
        "Central Administrator",
        "Coordinates across departments and approves action plans.",
    ),
)

_INSERT = (
    "INSERT INTO {table} (code, name, description) VALUES (:code, :name, :description) "
    "ON CONFLICT (code) DO NOTHING"
)


def upgrade() -> None:
    for table, rows in (("departments", DEPARTMENTS), ("roles", ROLES)):
        statement = sa.text(_INSERT.format(table=table))
        for code, name, description in rows:
            op.execute(statement.bindparams(code=code, name=name, description=description))


def downgrade() -> None:
    # Fails, as it should, if users or other records still reference these rows.
    for table, rows in (("roles", ROLES), ("departments", DEPARTMENTS)):
        codes = [code for code, _, _ in rows]
        op.execute(
            sa.text(f"DELETE FROM {table} WHERE code IN :codes").bindparams(  # noqa: S608
                sa.bindparam("codes", value=codes, expanding=True)
            )
        )
