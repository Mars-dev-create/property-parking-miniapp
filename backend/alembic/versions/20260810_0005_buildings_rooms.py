"""Create buildings, units and rooms schema.

Revision ID: 20260810_0005
Revises: 20260806_0004
Create Date: 2026-08-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260810_0005"
down_revision: str | None = "20260806_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def lifecycle_columns() -> list[sa.Column]:
    return [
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
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    ]


def upgrade() -> None:
    op.create_table(
        "buildings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("unit_count", sa.Integer(), nullable=False),
        sa.Column("highest_floor", sa.Integer(), nullable=False),
        sa.Column("start_floor", sa.Integer(), nullable=False),
        sa.Column("rooms_per_floor", sa.Integer(), nullable=False),
        sa.Column(
            "generation_config",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=20), server_default="draft", nullable=False),
        *lifecycle_columns(),
        sa.CheckConstraint(
            "status IN ('draft', 'active', 'inactive', 'archived')",
            name="ck_buildings_building_status",
        ),
        sa.CheckConstraint(
            "unit_count BETWEEN 1 AND 99",
            name="ck_buildings_building_unit_count",
        ),
        sa.CheckConstraint(
            "start_floor BETWEEN 1 AND 200 AND highest_floor BETWEEN start_floor AND 200",
            name="ck_buildings_building_floor_range",
        ),
        sa.CheckConstraint(
            "rooms_per_floor BETWEEN 1 AND 50",
            name="ck_buildings_building_rooms_per_floor",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_buildings_tenant_id_tenants",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_buildings_scope_communities",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_buildings"),
        sa.UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_buildings_tenant_community_id",
        ),
    )
    op.create_index("ix_buildings_tenant_id", "buildings", ["tenant_id"])
    op.create_index("ix_buildings_community_id", "buildings", ["community_id"])
    op.create_index(
        "uq_buildings_scope_name_active",
        "buildings",
        ["tenant_id", "community_id", "name"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "building_units",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("building_id", sa.Uuid(), nullable=False),
        sa.Column("unit_no", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="draft", nullable=False),
        *lifecycle_columns(),
        sa.CheckConstraint(
            "status IN ('draft', 'active', 'inactive', 'archived')",
            name="ck_building_units_building_unit_status",
        ),
        sa.CheckConstraint(
            "unit_no BETWEEN 1 AND 99",
            name="ck_building_units_building_unit_number",
        ),
        sa.CheckConstraint(
            "sort_order >= 1",
            name="ck_building_units_building_unit_sort_order",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "building_id"],
            ["buildings.tenant_id", "buildings.community_id", "buildings.id"],
            name="fk_building_units_scope_building_buildings",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_building_units"),
        sa.UniqueConstraint(
            "tenant_id",
            "community_id",
            "building_id",
            "id",
            name="uq_building_units_scope_building_id",
        ),
    )
    op.create_index("ix_building_units_tenant_id", "building_units", ["tenant_id"])
    op.create_index("ix_building_units_community_id", "building_units", ["community_id"])
    op.create_index("ix_building_units_building_id", "building_units", ["building_id"])
    op.create_index(
        "uq_building_units_building_number_active",
        "building_units",
        ["building_id", "unit_no"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "ix_building_units_building_sort",
        "building_units",
        ["building_id", "sort_order"],
    )

    op.create_table(
        "rooms",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("building_id", sa.Uuid(), nullable=False),
        sa.Column("unit_id", sa.Uuid(), nullable=False),
        sa.Column("floor_no", sa.Integer(), nullable=False),
        sa.Column("room_no", sa.String(length=16), nullable=False),
        sa.Column("display_name", sa.String(length=50), nullable=False),
        sa.Column("position_order", sa.Integer(), nullable=False),
        sa.Column("customer_nature_score", sa.Integer(), nullable=True),
        sa.Column("customer_type", sa.String(length=1), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="draft", nullable=False),
        *lifecycle_columns(),
        sa.CheckConstraint(
            "status IN ('draft', 'active', 'inactive', 'archived')",
            name="ck_rooms_room_status",
        ),
        sa.CheckConstraint(
            "floor_no BETWEEN 1 AND 200",
            name="ck_rooms_room_floor_number",
        ),
        sa.CheckConstraint(
            "position_order BETWEEN 1 AND 50",
            name="ck_rooms_room_position_order",
        ),
        sa.CheckConstraint(
            "char_length(room_no) BETWEEN 1 AND 16",
            name="ck_rooms_room_number",
        ),
        sa.CheckConstraint(
            "customer_nature_score IS NULL OR customer_nature_score BETWEEN 1 AND 5",
            name="ck_rooms_room_customer_nature_score",
        ),
        sa.CheckConstraint(
            "customer_type IS NULL OR customer_type IN ('A', 'B', 'C', 'D')",
            name="ck_rooms_room_customer_type",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "building_id", "unit_id"],
            [
                "building_units.tenant_id",
                "building_units.community_id",
                "building_units.building_id",
                "building_units.id",
            ],
            name="fk_rooms_scope_unit_building_units",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_rooms"),
    )
    op.create_index("ix_rooms_tenant_id", "rooms", ["tenant_id"])
    op.create_index("ix_rooms_community_id", "rooms", ["community_id"])
    op.create_index("ix_rooms_building_id", "rooms", ["building_id"])
    op.create_index("ix_rooms_unit_id", "rooms", ["unit_id"])
    op.create_index(
        "uq_rooms_unit_floor_number_active",
        "rooms",
        ["unit_id", "floor_no", "room_no"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "ix_rooms_building_unit_floor_position",
        "rooms",
        ["building_id", "unit_id", "floor_no", "position_order"],
    )


def downgrade() -> None:
    op.drop_table("rooms")
    op.drop_table("building_units")
    op.drop_table("buildings")
