"""Phase 06 GIS: the places table, and the WATER_ASSET asset category.

Revision ID: 20261217_0006
Revises: 20261217_0005
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import geoalchemy2
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261217_0006"
down_revision: str | Sequence[str] | None = "20261217_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ASSET_CATEGORY_CHECK = "ck_infrastructure_assets_asset_category"
_CATEGORIES = (
    "WATER_PIPELINE",
    "ROAD",
    "ELECTRICITY_LINE",
    "ELECTRICITY_ASSET",
    "WASTE_ROUTE",
    "WASTE_FACILITY",
    "DRAINAGE",
)


def _category_check(*extra: str) -> str:
    values = ", ".join(f"'{value}'" for value in (*_CATEGORIES[:1], *extra, *_CATEGORIES[1:]))
    return f"category IN ({values})"


def upgrade() -> None:
    op.drop_constraint(op.f(ASSET_CATEGORY_CHECK), "infrastructure_assets", type_="check")
    op.create_check_constraint(
        op.f(ASSET_CATEGORY_CHECK), "infrastructure_assets", _category_check("WATER_ASSET")
    )

    op.create_table(
        "places",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column(
            "category",
            sa.Enum(
                "SCHOOL",
                "COLLEGE",
                "HOSPITAL",
                "PARK",
                "HOTEL",
                "PUBLIC_FACILITY",
                name="place_category",
                native_enum=False,
                create_constraint=True,
                length=40,
            ),
            nullable=False,
        ),
        sa.Column(
            "location",
            geoalchemy2.types.Geometry(
                geometry_type="POINT",
                srid=4326,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
            ),
            nullable=False,
        ),
        sa.Column(
            "tags",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("data_source", sa.String(length=50), nullable=False),
        sa.Column("source_ref", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_places")),
        sa.UniqueConstraint("data_source", "source_ref", name=op.f("uq_places_data_source")),
    )
    op.create_index(op.f("ix_places_category"), "places", ["category"], unique=False)
    op.create_index(
        "ix_places_location", "places", ["location"], unique=False, postgresql_using="gist"
    )


def downgrade() -> None:
    op.drop_index("ix_places_location", table_name="places", postgresql_using="gist")
    op.drop_index(op.f("ix_places_category"), table_name="places")
    op.drop_table("places")
    op.execute("DELETE FROM infrastructure_assets WHERE category = 'WATER_ASSET'")
    op.drop_constraint(op.f(ASSET_CATEGORY_CHECK), "infrastructure_assets", type_="check")
    op.create_check_constraint(
        op.f(ASSET_CATEGORY_CHECK), "infrastructure_assets", _category_check()
    )
