"""Prevent overlapping parking and shop billing periods.

Revision ID: 20261022_0070
Revises: 20261020_0060
Create Date: 2026-10-22
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261022_0070"
down_revision: str | None = "20261020_0060"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    op.drop_index(
        "uq_shop_fee_bills_shop_year_active",
        table_name="shop_fee_bills",
    )
    op.drop_index(
        "uq_parking_fee_bills_space_period_active",
        table_name="parking_fee_bills",
    )

    op.execute(
        """
        ALTER TABLE shop_fee_bills
        ADD CONSTRAINT ex_shop_fee_bills_shop_period_active
        EXCLUDE USING gist (
            shop_id WITH =,
            daterange(billing_period_start, billing_period_end, '[]') WITH &&
        )
        WHERE (status <> 'void')
        """
    )
    op.execute(
        """
        ALTER TABLE parking_fee_bills
        ADD CONSTRAINT ex_parking_fee_bills_space_period_active
        EXCLUDE USING gist (
            space_id WITH =,
            daterange(billing_period_start, billing_period_end, '[]') WITH &&
        )
        WHERE (status <> 'void')
        """
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE parking_fee_bills "
        "DROP CONSTRAINT IF EXISTS ex_parking_fee_bills_space_period_active"
    )
    op.execute(
        "ALTER TABLE shop_fee_bills DROP CONSTRAINT IF EXISTS ex_shop_fee_bills_shop_period_active"
    )
    op.create_index(
        "uq_parking_fee_bills_space_period_active",
        "parking_fee_bills",
        ["space_id", "billing_period_start", "billing_period_end"],
        unique=True,
        postgresql_where=sa.text("status <> 'void'"),
    )
    op.create_index(
        "uq_shop_fee_bills_shop_year_active",
        "shop_fee_bills",
        ["shop_id", "billing_year"],
        unique=True,
        postgresql_where=sa.text("status <> 'void'"),
    )
