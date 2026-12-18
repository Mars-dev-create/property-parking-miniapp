"""Add the notification feed ordering index.

Revision ID: 20260814_0028
Revises: 20260814_0027
Create Date: 2026-08-14
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260814_0028"
down_revision: str | None = "20260814_0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_notifications_user_delivery_created",
        "notifications",
        ["user_id", "delivery_status", sa.text("created_at DESC"), sa.text("id DESC")],
    )


def downgrade() -> None:
    op.drop_index("ix_notifications_user_delivery_created", table_name="notifications")
