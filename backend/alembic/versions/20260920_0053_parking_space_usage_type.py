"""Add usage_type on parking spaces.

Revision ID: 20260920_0053
Revises: 20260916_0052
Create Date: 2026-09-20 21:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260920_0053"
down_revision: str | None = "20260916_0052"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "parking_spaces",
        sa.Column("usage_type", sa.String(length=16), nullable=True),
    )
    op.create_check_constraint(
        "parking_space_usage_type",
        "parking_spaces",
        "usage_type IS NULL OR usage_type IN ('owner_use', 'rented', 'self_leased')",
    )


def downgrade() -> None:
    op.drop_constraint("parking_space_usage_type", "parking_spaces", type_="check")
    op.drop_column("parking_spaces", "usage_type")
