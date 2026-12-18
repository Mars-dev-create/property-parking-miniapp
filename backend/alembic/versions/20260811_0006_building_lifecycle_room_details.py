"""Add room business attributes for building lifecycle slice.

Revision ID: 20260811_0006
Revises: 20260810_0005
Create Date: 2026-08-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260811_0006"
down_revision: str | None = "20260810_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("rooms", sa.Column("area_sqm", sa.Numeric(10, 2), nullable=True))
    op.add_column(
        "rooms",
        sa.Column(
            "living_status",
            sa.String(length=24),
            server_default="unknown",
            nullable=False,
        ),
    )
    op.add_column(
        "rooms",
        sa.Column(
            "owner_tags",
            postgresql.ARRAY(sa.String(length=30)),
            server_default=sa.text("'{}'::varchar[]"),
            nullable=False,
        ),
    )
    op.add_column(
        "rooms",
        sa.Column(
            "customer_nature",
            sa.String(length=24),
            server_default="unknown",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "room_area_sqm",
        "rooms",
        "area_sqm IS NULL OR area_sqm > 0",
    )
    op.create_check_constraint(
        "room_living_status",
        "rooms",
        "living_status IN ("
        "'unknown', 'long_stay', 'vacation', 'rented', 'awaiting_rental', "
        "'vacant', 'delivered', 'undelivered', 'renovating'"
        ")",
    )
    op.create_check_constraint(
        "room_customer_nature",
        "rooms",
        "customer_nature IN ('unknown', 'self_use', 'investment', 'tenant_use')",
    )
    op.create_check_constraint(
        "room_owner_tags_count",
        "rooms",
        "cardinality(owner_tags) <= 10",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_rooms_room_owner_tags_count"), "rooms", type_="check")
    op.drop_constraint(op.f("ck_rooms_room_customer_nature"), "rooms", type_="check")
    op.drop_constraint(op.f("ck_rooms_room_living_status"), "rooms", type_="check")
    op.drop_constraint(op.f("ck_rooms_room_area_sqm"), "rooms", type_="check")
    op.drop_column("rooms", "customer_nature")
    op.drop_column("rooms", "owner_tags")
    op.drop_column("rooms", "living_status")
    op.drop_column("rooms", "area_sqm")
