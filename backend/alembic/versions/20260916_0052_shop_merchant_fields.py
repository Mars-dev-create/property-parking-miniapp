"""Add merchant register fields on shops.

Revision ID: 20260916_0052
Revises: 20260916_0051
Create Date: 2026-09-16 17:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260916_0052"
down_revision: str | None = "20260916_0051"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("shops", sa.Column("name", sa.String(length=80), nullable=True))
    op.add_column(
        "shops",
        sa.Column("contact_name", sa.String(length=80), nullable=True),
    )
    op.add_column(
        "shops",
        sa.Column("contact_phone_ciphertext", sa.LargeBinary(), nullable=True),
    )
    op.add_column(
        "shops",
        sa.Column("business_hours", sa.String(length=64), nullable=True),
    )
    op.add_column("shops", sa.Column("address", sa.String(length=200), nullable=True))


def downgrade() -> None:
    op.drop_column("shops", "address")
    op.drop_column("shops", "business_hours")
    op.drop_column("shops", "contact_phone_ciphertext")
    op.drop_column("shops", "contact_name")
    op.drop_column("shops", "name")
