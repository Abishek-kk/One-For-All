"""Server-side sign-in: users.password_hash.

Revision ID: 20261218_0015
Revises: 20261218_0014
Create Date: 2026-12-18

Sign-in no longer uses an external identity provider. Users sign in with their email or employee
ID and a password; the scrypt hash is stored here. Null: the account cannot sign in until a
password is set (python -m app.auth.demo_users, or an administrator).
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261218_0015"
down_revision: str | Sequence[str] | None = "20261218_0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("password_hash", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "password_hash")
