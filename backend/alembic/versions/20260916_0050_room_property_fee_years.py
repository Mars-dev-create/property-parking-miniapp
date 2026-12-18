"""Add calendar-year prepaid property fee amounts per room.

Revision ID: 20260916_0050
Revises: 20260908_0049
Create Date: 2026-09-16 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260916_0050"
down_revision: str | None = "20260908_0049"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "room_property_fee_years",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("room_id", sa.Uuid(), nullable=False),
        sa.Column("billing_year", sa.Integer(), nullable=False),
        sa.Column("amount_cents", sa.BigInteger(), nullable=False),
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
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "billing_year BETWEEN 2000 AND 2100",
            name="ck_room_property_fee_years_room_property_fee_year_billing_year",
        ),
        sa.CheckConstraint(
            "amount_cents >= 0",
            name="ck_room_property_fee_years_room_property_fee_year_amount_cents",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "room_id"],
            ["rooms.tenant_id", "rooms.community_id", "rooms.id"],
            name="fk_room_property_fee_years_scope_room_rooms",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_room_property_fee_years_tenant_id_tenants",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_room_property_fee_years"),
        sa.UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_room_property_fee_years_tenant_community_id",
        ),
    )
    op.create_index(
        "ix_room_property_fee_years_community_id",
        "room_property_fee_years",
        ["community_id"],
    )
    op.create_index(
        "ix_room_property_fee_years_room_id",
        "room_property_fee_years",
        ["room_id"],
    )
    op.create_index(
        "ix_room_property_fee_years_tenant_id",
        "room_property_fee_years",
        ["tenant_id"],
    )
    op.create_index(
        "ix_room_property_fee_years_scope_year",
        "room_property_fee_years",
        ["tenant_id", "community_id", "billing_year"],
    )
    op.create_index(
        "uq_room_property_fee_years_room_year_active",
        "room_property_fee_years",
        ["room_id", "billing_year"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_room_property_fee_years_room_year_active",
        table_name="room_property_fee_years",
    )
    op.drop_index(
        "ix_room_property_fee_years_scope_year",
        table_name="room_property_fee_years",
    )
    op.drop_index(
        "ix_room_property_fee_years_tenant_id",
        table_name="room_property_fee_years",
    )
    op.drop_index(
        "ix_room_property_fee_years_room_id",
        table_name="room_property_fee_years",
    )
    op.drop_index(
        "ix_room_property_fee_years_community_id",
        table_name="room_property_fee_years",
    )
    op.drop_table("room_property_fee_years")
