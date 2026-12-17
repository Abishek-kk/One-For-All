"""Link users to Firebase Authentication: users.firebase_uid.

Revision ID: 20261217_0004
Revises: 20261217_0003
Create Date: 2026-12-17

Nullable, because accounts are provisioned before their owner first signs in. Unique, so one
Firebase identity can never map to two Urban ATC users (the unique index also serves lookups).
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261217_0004"
down_revision: str | Sequence[str] | None = "20261217_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("firebase_uid", sa.String(length=128), nullable=True))
    op.create_unique_constraint(op.f("uq_users_firebase_uid"), "users", ["firebase_uid"])
    op.create_check_constraint(
        op.f("ck_users_firebase_uid_not_blank"),
        "users",
        "firebase_uid IS NULL OR char_length(btrim(firebase_uid)) > 0",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_users_firebase_uid_not_blank"), "users", type_="check")
    op.drop_constraint(op.f("uq_users_firebase_uid"), "users", type_="unique")
    op.drop_column("users", "firebase_uid")
