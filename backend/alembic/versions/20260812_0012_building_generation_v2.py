"""Replace uniform building generation with floor facts and V2 rules.

Revision ID: 20260812_0012
Revises: 20260812_0011
Create Date: 2026-08-12
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260812_0012"
down_revision: str | None = "20260812_0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("ck_buildings_building_floor_range", "buildings", type_="check")
    op.create_check_constraint(
        "ck_buildings_building_floor_range",
        "buildings",
        "start_floor BETWEEN -20 AND 200 AND start_floor <> 0 "
        "AND highest_floor BETWEEN -20 AND 200 AND highest_floor <> 0 "
        "AND highest_floor >= start_floor",
    )
    op.drop_constraint("ck_rooms_room_floor_number", "rooms", type_="check")
    op.create_check_constraint(
        "ck_rooms_room_floor_number",
        "rooms",
        "floor_no BETWEEN -20 AND 200 AND floor_no <> 0",
    )
    op.create_table(
        "building_floors",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("building_id", sa.Uuid(), nullable=False),
        sa.Column("unit_id", sa.Uuid(), nullable=False),
        sa.Column("floor_no", sa.Integer(), nullable=False),
        sa.Column("floor_label", sa.String(length=16), nullable=False),
        sa.Column("usage", sa.String(length=24), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="draft", nullable=False),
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
        sa.CheckConstraint(
            "floor_no BETWEEN -20 AND 200 AND floor_no <> 0",
            name="ck_building_floors_building_floor_number",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'active', 'inactive', 'archived')",
            name="ck_building_floors_building_floor_status",
        ),
        sa.CheckConstraint(
            "usage IN ('residential', 'commercial', 'refuge', 'equipment', 'lobby', 'other')",
            name="ck_building_floors_building_floor_usage",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "building_id", "unit_id"],
            [
                "building_units.tenant_id",
                "building_units.community_id",
                "building_units.building_id",
                "building_units.id",
            ],
            name="fk_building_floors_scope_unit_building_units",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_building_floors"),
        sa.UniqueConstraint(
            "tenant_id",
            "community_id",
            "building_id",
            "unit_id",
            "id",
            name="uq_building_floors_scope_unit_id",
        ),
    )
    op.create_index("ix_building_floors_tenant_id", "building_floors", ["tenant_id"])
    op.create_index("ix_building_floors_community_id", "building_floors", ["community_id"])
    op.create_index("ix_building_floors_building_id", "building_floors", ["building_id"])
    op.create_index("ix_building_floors_unit_id", "building_floors", ["unit_id"])
    op.create_index(
        "uq_building_floors_unit_number_active",
        "building_floors",
        ["unit_id", "floor_no"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "ix_building_floors_building_unit_sort",
        "building_floors",
        ["building_id", "unit_id", "floor_no"],
    )


def downgrade() -> None:
    op.drop_table("building_floors")
    op.drop_constraint("ck_rooms_room_floor_number", "rooms", type_="check")
    op.create_check_constraint(
        "ck_rooms_room_floor_number",
        "rooms",
        "floor_no BETWEEN 1 AND 200",
    )
    op.drop_constraint("ck_buildings_building_floor_range", "buildings", type_="check")
    op.create_check_constraint(
        "ck_buildings_building_floor_range",
        "buildings",
        "start_floor BETWEEN 1 AND 200 AND highest_floor BETWEEN start_floor AND 200",
    )
