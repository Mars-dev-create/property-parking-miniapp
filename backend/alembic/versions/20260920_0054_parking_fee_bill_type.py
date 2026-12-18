"""Add bill_type on parking fee bills.

Revision ID: 20260920_0054
Revises: 20260920_0053
Create Date: 2026-09-20 21:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260920_0054"
down_revision: str | None = "20260920_0053"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "parking_fee_bills",
        sa.Column(
            "bill_type",
            sa.String(length=16),
            nullable=False,
            server_default="management_fee",
        ),
    )
    op.create_check_constraint(
        "parking_fee_bill_type",
        "parking_fee_bills",
        "bill_type IN ('management_fee', 'rent')",
    )


def downgrade() -> None:
    op.drop_constraint("parking_fee_bill_type", "parking_fee_bills", type_="check")
    op.drop_column("parking_fee_bills", "bill_type")
