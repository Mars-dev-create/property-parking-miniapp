"""Add property fee formula rules.

Revision ID: 20261205_0076
Revises: 20261030_0075
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261205_0076"
down_revision: str | None = "20261030_0075"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "property_fee_rules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("scope_type", sa.String(length=16), nullable=False),
        sa.Column("building_id", sa.Uuid(), nullable=True),
        sa.Column("room_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("expression", sa.String(length=500), nullable=False),
        sa.Column(
            "status", sa.String(length=16), nullable=False, server_default=sa.text("'active'")
        ),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id", "community_id", "id", name="uq_property_fee_rules_scope_id"
        ),
        sa.CheckConstraint(
            "scope_type IN ('community', 'building', 'room')",
            name="property_fee_rule_scope_type",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'inactive')",
            name="property_fee_rule_status",
        ),
        sa.CheckConstraint(
            "(scope_type = 'community' AND building_id IS NULL AND room_id IS NULL) OR "
            "(scope_type = 'building' AND building_id IS NOT NULL AND room_id IS NULL) OR "
            "(scope_type = 'room' AND building_id IS NULL AND room_id IS NOT NULL)",
            name="property_fee_rule_scope_shape",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_property_fee_rules_scope_communities",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "building_id"],
            ["buildings.tenant_id", "buildings.community_id", "buildings.id"],
            name="fk_property_fee_rules_scope_building",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "room_id"],
            ["rooms.tenant_id", "rooms.community_id", "rooms.id"],
            name="fk_property_fee_rules_scope_room",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_property_fee_rules_lookup",
        "property_fee_rules",
        ["tenant_id", "community_id", "scope_type", "status"],
    )
    op.create_index(
        "ix_property_fee_rules_building_id",
        "property_fee_rules",
        ["building_id"],
    )
    op.create_index(
        "ix_property_fee_rules_room_id",
        "property_fee_rules",
        ["room_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_property_fee_rules_room_id", table_name="property_fee_rules")
    op.drop_index("ix_property_fee_rules_building_id", table_name="property_fee_rules")
    op.drop_index("ix_property_fee_rules_lookup", table_name="property_fee_rules")
    op.drop_table("property_fee_rules")
