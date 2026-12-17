"""Planned work starts PENDING (was SUBMITTED), matching the Phase 05 API.

Revision ID: 20261217_0005
Revises: 20261217_0004
Create Date: 2026-12-17

The status is a VARCHAR with a CHECK constraint, so renaming a value is: drop the constraint,
rewrite existing rows, recreate the constraint, change the column default.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261217_0005"
down_revision: str | Sequence[str] | None = "20261217_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CONSTRAINT = "ck_planned_works_planned_work_status"
_OTHER = (
    "UNDER_REVIEW",
    "MODIFICATION_REQUESTED",
    "APPROVED",
    "REJECTED",
    "IN_PROGRESS",
    "COMPLETED",
    "CANCELLED",
)


def _check(initial: str) -> str:
    values = ", ".join(f"'{value}'" for value in (initial, *_OTHER))
    return f"status IN ({values})"


def _rename(old: str, new: str) -> None:
    op.drop_constraint(op.f(CONSTRAINT), "planned_works", type_="check")
    op.execute(
        sa.text("UPDATE planned_works SET status = :new WHERE status = :old").bindparams(
            new=new, old=old
        )
    )
    op.create_check_constraint(op.f(CONSTRAINT), "planned_works", _check(new))
    op.alter_column("planned_works", "status", server_default=new)


def upgrade() -> None:
    _rename("SUBMITTED", "PENDING")


def downgrade() -> None:
    _rename("PENDING", "SUBMITTED")
