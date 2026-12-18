"""City Blueprint incident locations: how the location was chosen, the blueprint district,
the associated blueprint feature IDs, and a snapshot of that association.

All columns are nullable or defaulted, so existing incidents are unchanged.

Revision ID: 20261218_0014
Revises: 20261218_0013
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261218_0014"
down_revision: str | Sequence[str] | None = "20261218_0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "incidents"


def upgrade() -> None:
    op.add_column(TABLE, sa.Column("location_source", sa.String(length=32), nullable=True))
    op.add_column(TABLE, sa.Column("city_district_id", sa.String(length=32), nullable=True))
    op.add_column(
        TABLE,
        sa.Column(
            "city_feature_ids",
            postgresql.ARRAY(sa.String(length=64)),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
    )
    op.add_column(
        TABLE, sa.Column("city_reference", postgresql.JSONB(astext_type=sa.Text()), nullable=True)
    )
    op.create_check_constraint(
        "location_source_values",
        TABLE,
        "location_source IS NULL OR location_source IN ('CITY_BLUEPRINT', 'GPS')",
    )
    op.create_index("ix_incidents_city_district_id", TABLE, ["city_district_id"])
    op.create_index(
        "ix_incidents_city_feature_ids", TABLE, ["city_feature_ids"], postgresql_using="gin"
    )


def downgrade() -> None:
    op.drop_index("ix_incidents_city_feature_ids", table_name=TABLE)
    op.drop_index("ix_incidents_city_district_id", table_name=TABLE)
    op.drop_constraint("location_source_values", TABLE, type_="check")
    op.drop_column(TABLE, "city_reference")
    op.drop_column(TABLE, "city_feature_ids")
    op.drop_column(TABLE, "city_district_id")
    op.drop_column(TABLE, "location_source")
