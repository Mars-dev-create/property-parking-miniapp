"""Remove the obsolete compact display preference.

Revision ID: 20261026_0074
Revises: 20261025_0073
Create Date: 2026-10-26
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261026_0074"
down_revision: str | None = "20261025_0073"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("user_settings", "compact_mode")


def downgrade() -> None:
    op.add_column(
        "user_settings",
        sa.Column(
            "compact_mode",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
