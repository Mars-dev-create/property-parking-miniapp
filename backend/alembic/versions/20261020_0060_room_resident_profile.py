"""Persist resident move-in date and count on rooms.

Revision ID: 20261020_0060
Revises: 20261020_0059
Create Date: 2026-10-20 23:20:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261020_0060"
down_revision: str | None = "20261020_0059"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("rooms", sa.Column("move_in_date", sa.Date(), nullable=True))
    op.add_column("rooms", sa.Column("resident_count", sa.Integer(), nullable=True))
    op.create_check_constraint(
        "ck_rooms_resident_count",
        "rooms",
        "resident_count IS NULL OR resident_count BETWEEN 0 AND 99",
    )


def downgrade() -> None:
    op.drop_constraint("ck_rooms_resident_count", "rooms", type_="check")
    op.drop_column("rooms", "resident_count")
    op.drop_column("rooms", "move_in_date")
