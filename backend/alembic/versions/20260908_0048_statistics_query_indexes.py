"""Add composite indexes used by scoped statistics aggregations."""

from collections.abc import Sequence

from alembic import op

revision: str = "20260908_0048"
down_revision: str | None = "20260908_0047"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_property_fee_bills_scope_year_room_status",
        "property_fee_bills",
        ["tenant_id", "community_id", "billing_year", "room_id", "status"],
    )
    op.create_index(
        "ix_shop_fee_bills_scope_year_shop_status",
        "shop_fee_bills",
        ["tenant_id", "community_id", "billing_year", "shop_id", "status"],
    )
    op.create_index(
        "ix_parking_fee_bills_scope_year_space_status",
        "parking_fee_bills",
        ["tenant_id", "community_id", "billing_year", "space_id", "status"],
    )
    op.create_index(
        "ix_utility_records_scope_year_room_status",
        "utility_records",
        ["tenant_id", "community_id", "billing_year", "reading_status", "room_id"],
    )
    op.create_index(
        "ix_utility_records_scope_year_shop_status",
        "utility_records",
        ["tenant_id", "community_id", "billing_year", "reading_status", "shop_id"],
    )
    op.create_index(
        "ix_utility_records_scope_year_parking_status",
        "utility_records",
        [
            "tenant_id",
            "community_id",
            "billing_year",
            "reading_status",
            "parking_space_id",
        ],
    )


def downgrade() -> None:
    op.drop_index("ix_utility_records_scope_year_parking_status", table_name="utility_records")
    op.drop_index("ix_utility_records_scope_year_shop_status", table_name="utility_records")
    op.drop_index("ix_utility_records_scope_year_room_status", table_name="utility_records")
    op.drop_index("ix_parking_fee_bills_scope_year_space_status", table_name="parking_fee_bills")
    op.drop_index("ix_shop_fee_bills_scope_year_shop_status", table_name="shop_fee_bills")
    op.drop_index("ix_property_fee_bills_scope_year_room_status", table_name="property_fee_bills")
