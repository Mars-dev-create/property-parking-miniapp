"""Add owner communication note on rooms.

Revision ID: 20260916_0051
Revises: 20260916_0050
Create Date: 2026-09-16 16:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260916_0051"
down_revision: str | None = "20260916_0050"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "rooms",
        sa.Column(
            "owner_voice",
            sa.String(length=500),
            nullable=False,
            server_default=sa.text("''"),
        ),
    )
    op.create_check_constraint(
        "room_owner_voice",
        "rooms",
        "char_length(owner_voice) <= 500",
    )


def downgrade() -> None:
    raise NotImplementedError("room owner voice migration is irreversible")
