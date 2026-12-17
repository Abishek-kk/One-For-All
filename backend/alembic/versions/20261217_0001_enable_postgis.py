"""Enable the PostGIS extension.

Revision ID: 20261217_0001
Revises:
Create Date: 2026-12-17

The postgis/postgis Docker image already creates the extension in the urban_atc database. This
migration makes the same guarantee on any PostgreSQL server (managed cloud databases, local
installs), and fails clearly if PostGIS is not installed there. It creates no tables.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261217_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")


def downgrade() -> None:
    # Only valid while no table uses PostGIS types; PostgreSQL refuses otherwise.
    op.execute("DROP EXTENSION IF EXISTS postgis")
