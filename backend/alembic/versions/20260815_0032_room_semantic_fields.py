"""Make room usage fields match their authoritative semantics.

Revision ID: 20260815_0032
Revises: 20260815_0031
Create Date: 2026-08-15 13:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20260815_0032"
down_revision: str | None = "20260815_0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(op.f("ck_rooms_room_owner_tags_count"), "rooms", type_="check")
    op.drop_constraint(op.f("ck_rooms_room_customer_nature"), "rooms", type_="check")
    op.alter_column("rooms", "owner_tags", new_column_name="room_tags")
    op.alter_column("rooms", "customer_nature", new_column_name="usage_purpose")
    op.create_check_constraint(
        "room_tags_count",
        "rooms",
        "cardinality(room_tags) <= 10",
    )
    op.create_check_constraint(
        "room_usage_purpose",
        "rooms",
        "usage_purpose IN ('unknown', 'self_use', 'investment', 'tenant_use')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_rooms_room_usage_purpose"), "rooms", type_="check")
    op.drop_constraint(op.f("ck_rooms_room_tags_count"), "rooms", type_="check")
    op.alter_column("rooms", "usage_purpose", new_column_name="customer_nature")
    op.alter_column("rooms", "room_tags", new_column_name="owner_tags")
    op.create_check_constraint(
        "room_owner_tags_count",
        "rooms",
        "cardinality(owner_tags) <= 10",
    )
    op.create_check_constraint(
        "room_customer_nature",
        "rooms",
        "customer_nature IN ('unknown', 'self_use', 'investment', 'tenant_use')",
    )
