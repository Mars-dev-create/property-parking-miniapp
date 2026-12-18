"""Persist compact property-fee status and billing period on rooms."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260904_0043"
down_revision: str | None = "20260831_0042"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index("uq_property_fee_bills_room_year_active", table_name="property_fee_bills")
    op.create_index(
        "uq_property_fee_bills_room_period_active",
        "property_fee_bills",
        ["room_id", "billing_period_start"],
        unique=True,
        postgresql_where=sa.text("status <> 'void'"),
    )
    op.add_column(
        "rooms",
        sa.Column(
            "property_fee_mode",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'prepay'"),
        ),
    )
    op.add_column(
        "rooms",
        sa.Column(
            "property_fee_months",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.add_column(
        "rooms",
        sa.Column(
            "property_fee_monthly_fee_cents",
            sa.BigInteger(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.add_column("rooms", sa.Column("property_fee_period_start", sa.Date(), nullable=True))
    op.add_column("rooms", sa.Column("property_fee_period_end", sa.Date(), nullable=True))
    op.create_check_constraint(
        "room_property_fee_mode",
        "rooms",
        "property_fee_mode IN ('prepay', 'arrears')",
    )
    op.create_check_constraint(
        "room_property_fee_months",
        "rooms",
        "property_fee_months BETWEEN 0 AND 120",
    )
    op.create_check_constraint(
        "room_property_fee_monthly_fee_cents",
        "rooms",
        "property_fee_monthly_fee_cents >= 0",
    )
    op.create_check_constraint(
        "room_property_fee_period",
        "rooms",
        "(property_fee_period_start IS NULL AND property_fee_period_end IS NULL) OR "
        "(property_fee_period_start IS NOT NULL AND property_fee_period_end IS NOT NULL "
        "AND property_fee_period_end >= property_fee_period_start)",
    )


def downgrade() -> None:
    raise NotImplementedError("room property fee status migration is irreversible")
