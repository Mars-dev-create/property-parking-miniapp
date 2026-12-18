"""Add group invitation policy and typed team resource scopes.

Revision ID: 20260814_0029
Revises: 20260814_0028
Create Date: 2026-08-14
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260814_0029"
down_revision: str | None = "20260814_0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SECURITY_CLEANER_ROLE_ID = "ef439689-460c-5374-afe9-9e1fecba8ba2"


def upgrade() -> None:
    op.add_column(
        "groups",
        sa.Column(
            "default_role_id",
            sa.Uuid(),
            server_default=sa.text(f"'{SECURITY_CLEANER_ROLE_ID}'::uuid"),
            nullable=False,
        ),
    )
    op.add_column(
        "groups",
        sa.Column("invite_expires_in_hours", sa.Integer(), server_default="24", nullable=False),
    )
    op.add_column(
        "groups",
        sa.Column("invite_max_uses", sa.Integer(), server_default="20", nullable=False),
    )
    op.create_check_constraint(
        "ck_groups_group_invite_expiry",
        "groups",
        "invite_expires_in_hours BETWEEN 1 AND 168",
    )
    op.create_check_constraint(
        "ck_groups_group_invite_max_uses",
        "groups",
        "invite_max_uses BETWEEN 1 AND 20",
    )
    op.create_foreign_key(
        "fk_groups_default_role_id_roles",
        "groups",
        "roles",
        ["default_role_id"],
        ["id"],
    )
    op.create_index("ix_groups_default_role_id", "groups", ["default_role_id"])

    op.create_table(
        "group_resource_scopes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("resource_type", sa.String(length=24), nullable=False),
        sa.Column("building_id", sa.Uuid(), nullable=True),
        sa.Column("shop_id", sa.Uuid(), nullable=True),
        sa.Column("parking_ledger_id", sa.Uuid(), nullable=True),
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
        sa.CheckConstraint(
            "resource_type IN ('community', 'building', 'shop', 'parking_ledger')",
            name="ck_group_resource_scopes_group_resource_scope_type",
        ),
        sa.CheckConstraint(
            "(resource_type = 'community' AND building_id IS NULL AND shop_id IS NULL "
            "AND parking_ledger_id IS NULL) OR "
            "(resource_type = 'building' AND building_id IS NOT NULL AND shop_id IS NULL "
            "AND parking_ledger_id IS NULL) OR "
            "(resource_type = 'shop' AND building_id IS NULL AND shop_id IS NOT NULL "
            "AND parking_ledger_id IS NULL) OR "
            "(resource_type = 'parking_ledger' AND building_id IS NULL AND shop_id IS NULL "
            "AND parking_ledger_id IS NOT NULL)",
            name="ck_group_resource_scopes_group_resource_scope_target",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "group_id"],
            ["groups.tenant_id", "groups.id"],
            name="fk_group_resource_scopes_tenant_group_groups",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_group_resource_scopes_scope_communities",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "building_id"],
            ["buildings.tenant_id", "buildings.community_id", "buildings.id"],
            name="fk_group_resource_scopes_scope_buildings",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "shop_id"],
            ["shops.tenant_id", "shops.community_id", "shops.id"],
            name="fk_group_resource_scopes_scope_shops",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "parking_ledger_id"],
            [
                "parking_ledgers.tenant_id",
                "parking_ledgers.community_id",
                "parking_ledgers.id",
            ],
            name="fk_group_resource_scopes_scope_parking_ledgers",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_group_resource_scopes"),
    )
    op.create_index(
        "ix_group_resource_scopes_tenant_id",
        "group_resource_scopes",
        ["tenant_id"],
    )
    op.create_index("ix_group_resource_scopes_group_id", "group_resource_scopes", ["group_id"])
    op.create_index(
        "ix_group_resource_scopes_community_id",
        "group_resource_scopes",
        ["community_id"],
    )
    op.create_index(
        "ix_group_resource_scopes_building_id",
        "group_resource_scopes",
        ["building_id"],
    )
    op.create_index("ix_group_resource_scopes_shop_id", "group_resource_scopes", ["shop_id"])
    op.create_index(
        "ix_group_resource_scopes_parking_ledger_id",
        "group_resource_scopes",
        ["parking_ledger_id"],
    )
    op.create_index(
        "ix_group_resource_scopes_group_community",
        "group_resource_scopes",
        ["group_id", "community_id"],
    )
    op.create_index(
        "uq_group_resource_scopes_community",
        "group_resource_scopes",
        ["group_id", "community_id"],
        unique=True,
        postgresql_where=sa.text("resource_type = 'community'"),
    )
    op.create_index(
        "uq_group_resource_scopes_building",
        "group_resource_scopes",
        ["group_id", "building_id"],
        unique=True,
        postgresql_where=sa.text("resource_type = 'building'"),
    )
    op.create_index(
        "uq_group_resource_scopes_shop",
        "group_resource_scopes",
        ["group_id", "shop_id"],
        unique=True,
        postgresql_where=sa.text("resource_type = 'shop'"),
    )
    op.create_index(
        "uq_group_resource_scopes_parking_ledger",
        "group_resource_scopes",
        ["group_id", "parking_ledger_id"],
        unique=True,
        postgresql_where=sa.text("resource_type = 'parking_ledger'"),
    )

    groups = sa.table(
        "groups",
        sa.column("id", sa.Uuid()),
        sa.column("tenant_id", sa.Uuid()),
        sa.column("primary_community_id", sa.Uuid()),
    )
    scopes = sa.table(
        "group_resource_scopes",
        sa.column("id", sa.Uuid()),
        sa.column("tenant_id", sa.Uuid()),
        sa.column("group_id", sa.Uuid()),
        sa.column("community_id", sa.Uuid()),
        sa.column("resource_type", sa.String()),
    )
    op.execute(
        scopes.insert().from_select(
            ["id", "tenant_id", "group_id", "community_id", "resource_type"],
            sa.select(
                sa.func.gen_random_uuid(),
                groups.c.tenant_id,
                groups.c.id,
                groups.c.primary_community_id,
                sa.literal("community"),
            ).where(groups.c.primary_community_id.is_not(None)),
        )
    )


def downgrade() -> None:
    op.drop_table("group_resource_scopes")
    op.drop_index("ix_groups_default_role_id", table_name="groups")
    op.drop_constraint("fk_groups_default_role_id_roles", "groups", type_="foreignkey")
    op.drop_constraint("ck_groups_group_invite_max_uses", "groups", type_="check")
    op.drop_constraint("ck_groups_group_invite_expiry", "groups", type_="check")
    op.drop_column("groups", "invite_max_uses")
    op.drop_column("groups", "invite_expires_in_hours")
    op.drop_column("groups", "default_role_id")
