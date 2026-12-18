"""Add governed shop ledger and lifecycle facts.

Revision ID: 20260813_0018
Revises: 20260813_0017
Create Date: 2026-08-13
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260813_0018"
down_revision: str | None = "20260813_0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "shops",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("building_id", sa.Uuid(), nullable=True),
        sa.Column("shop_no", sa.String(length=32), nullable=False),
        sa.Column("floor_no", sa.Integer(), nullable=False),
        sa.Column("area_sqm", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("business_type", sa.String(length=24), nullable=False),
        sa.Column("operation_status", sa.String(length=24), nullable=False),
        sa.Column("remark_ciphertext", sa.LargeBinary(), nullable=True),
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
            "char_length(shop_no) BETWEEN 1 AND 32",
            name="ck_shops_shop_number",
        ),
        sa.CheckConstraint(
            "floor_no BETWEEN -20 AND 200 AND floor_no <> 0",
            name="ck_shops_shop_floor_number",
        ),
        sa.CheckConstraint("area_sqm > 0", name="ck_shops_shop_area_sqm"),
        sa.CheckConstraint(
            "business_type IN ('retail', 'catering', 'service', 'office', 'warehouse', 'other')",
            name="ck_shops_shop_business_type",
        ),
        sa.CheckConstraint(
            "operation_status IN ('self_operated', 'leased', 'vacant', 'renovating')",
            name="ck_shops_shop_operation_status",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'active', 'inactive', 'archived')",
            name="ck_shops_shop_status",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_shops_scope_communities",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "building_id"],
            ["buildings.tenant_id", "buildings.community_id", "buildings.id"],
            name="fk_shops_scope_building_buildings",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_shops_tenant_id_tenants",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_shops"),
        sa.UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_shops_tenant_community_id",
        ),
    )
    op.create_index("ix_shops_tenant_id", "shops", ["tenant_id"])
    op.create_index("ix_shops_community_id", "shops", ["community_id"])
    op.create_index("ix_shops_building_id", "shops", ["building_id"])
    op.create_index(
        "uq_shops_scope_number_active",
        "shops",
        ["tenant_id", "community_id", "shop_no"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "ix_shops_scope_filters",
        "shops",
        ["tenant_id", "community_id", "status", "operation_status", "business_type"],
    )
    op.create_index(
        "ix_shops_building_floor",
        "shops",
        ["building_id", "floor_no", "shop_no"],
    )


def downgrade() -> None:
    op.drop_index("ix_shops_building_floor", table_name="shops")
    op.drop_index("ix_shops_scope_filters", table_name="shops")
    op.drop_index("uq_shops_scope_number_active", table_name="shops")
    op.drop_index("ix_shops_building_id", table_name="shops")
    op.drop_index("ix_shops_community_id", table_name="shops")
    op.drop_index("ix_shops_tenant_id", table_name="shops")
    op.drop_table("shops")
