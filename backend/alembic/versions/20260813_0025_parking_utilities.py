"""Add parking-space utility assets with scoped foreign keys.

Revision ID: 20260813_0025
Revises: 20260813_0024
Create Date: 2026-08-13
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260813_0025"
down_revision: str | None = "20260813_0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_parking_spaces_scope_id",
        "parking_spaces",
        ["tenant_id", "community_id", "id"],
    )

    op.drop_constraint(
        "ck_utility_meters_utility_meter_exactly_one_asset",
        "utility_meters",
        type_="check",
    )
    op.add_column("utility_meters", sa.Column("parking_space_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_utility_meters_scope_parking_space_parking_spaces",
        "utility_meters",
        "parking_spaces",
        ["tenant_id", "community_id", "parking_space_id"],
        ["tenant_id", "community_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_utility_meters_utility_meter_exactly_one_asset",
        "utility_meters",
        "num_nonnulls(room_id, shop_id, parking_space_id) = 1",
    )
    op.create_index(
        "ix_utility_meters_parking_space_id",
        "utility_meters",
        ["parking_space_id"],
    )
    op.create_index(
        "uq_utility_meters_parking_type_active",
        "utility_meters",
        ["parking_space_id", "utility_type"],
        unique=True,
        postgresql_where=sa.text("status = 'active' AND parking_space_id IS NOT NULL"),
    )
    op.create_index(
        "ix_utility_meters_parking_type",
        "utility_meters",
        ["parking_space_id", "utility_type", "installed_on"],
    )

    op.drop_constraint(
        "ck_utility_meter_replacements_utility_replacement_exactly_one_asset",
        "utility_meter_replacements",
        type_="check",
    )
    op.add_column(
        "utility_meter_replacements",
        sa.Column("parking_space_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_utility_replacements_scope_parking_space_parking_spaces",
        "utility_meter_replacements",
        "parking_spaces",
        ["tenant_id", "community_id", "parking_space_id"],
        ["tenant_id", "community_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_utility_meter_replacements_utility_replacement_exactly_one_asset",
        "utility_meter_replacements",
        "num_nonnulls(room_id, shop_id, parking_space_id) = 1",
    )
    op.create_index(
        "ix_utility_meter_replacements_parking_space_id",
        "utility_meter_replacements",
        ["parking_space_id"],
    )
    op.create_index(
        "ix_utility_replacements_parking_replaced",
        "utility_meter_replacements",
        ["parking_space_id", "replaced_at"],
    )

    op.drop_constraint(
        "ck_utility_records_utility_record_exactly_one_asset",
        "utility_records",
        type_="check",
    )
    op.add_column("utility_records", sa.Column("parking_space_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_utility_records_scope_parking_space_parking_spaces",
        "utility_records",
        "parking_spaces",
        ["tenant_id", "community_id", "parking_space_id"],
        ["tenant_id", "community_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_utility_records_utility_record_exactly_one_asset",
        "utility_records",
        "num_nonnulls(room_id, shop_id, parking_space_id) = 1",
    )
    op.create_index(
        "ix_utility_records_parking_space_id",
        "utility_records",
        ["parking_space_id"],
    )
    op.create_index(
        "uq_utility_records_parking_type_period_current",
        "utility_records",
        ["parking_space_id", "utility_type", "billing_year", "billing_month"],
        unique=True,
        postgresql_where=sa.text(
            "reading_status NOT IN ('corrected', 'void') AND parking_space_id IS NOT NULL"
        ),
    )
    op.create_index(
        "ix_utility_records_parking_period",
        "utility_records",
        ["parking_space_id", "utility_type", "billing_year", "billing_month"],
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "DELETE FROM payments WHERE utility_record_id IN "
            "(SELECT id FROM utility_records WHERE parking_space_id IS NOT NULL)"
        )
    )
    op.execute(sa.text("DELETE FROM utility_records WHERE parking_space_id IS NOT NULL"))
    op.execute(sa.text("DELETE FROM utility_meter_replacements WHERE parking_space_id IS NOT NULL"))
    op.execute(sa.text("DELETE FROM utility_meters WHERE parking_space_id IS NOT NULL"))

    op.drop_index("ix_utility_records_parking_period", table_name="utility_records")
    op.drop_index(
        "uq_utility_records_parking_type_period_current",
        table_name="utility_records",
    )
    op.drop_index("ix_utility_records_parking_space_id", table_name="utility_records")
    op.drop_constraint(
        "ck_utility_records_utility_record_exactly_one_asset",
        "utility_records",
        type_="check",
    )
    op.drop_constraint(
        "fk_utility_records_scope_parking_space_parking_spaces",
        "utility_records",
        type_="foreignkey",
    )
    op.drop_column("utility_records", "parking_space_id")
    op.create_check_constraint(
        "ck_utility_records_utility_record_exactly_one_asset",
        "utility_records",
        "num_nonnulls(room_id, shop_id) = 1",
    )

    op.drop_index(
        "ix_utility_replacements_parking_replaced",
        table_name="utility_meter_replacements",
    )
    op.drop_index(
        "ix_utility_meter_replacements_parking_space_id",
        table_name="utility_meter_replacements",
    )
    op.drop_constraint(
        "ck_utility_meter_replacements_utility_replacement_exactly_one_asset",
        "utility_meter_replacements",
        type_="check",
    )
    op.drop_constraint(
        "fk_utility_replacements_scope_parking_space_parking_spaces",
        "utility_meter_replacements",
        type_="foreignkey",
    )
    op.drop_column("utility_meter_replacements", "parking_space_id")
    op.create_check_constraint(
        "ck_utility_meter_replacements_utility_replacement_exactly_one_asset",
        "utility_meter_replacements",
        "num_nonnulls(room_id, shop_id) = 1",
    )

    op.drop_index("ix_utility_meters_parking_type", table_name="utility_meters")
    op.drop_index("uq_utility_meters_parking_type_active", table_name="utility_meters")
    op.drop_index("ix_utility_meters_parking_space_id", table_name="utility_meters")
    op.drop_constraint(
        "ck_utility_meters_utility_meter_exactly_one_asset",
        "utility_meters",
        type_="check",
    )
    op.drop_constraint(
        "fk_utility_meters_scope_parking_space_parking_spaces",
        "utility_meters",
        type_="foreignkey",
    )
    op.drop_column("utility_meters", "parking_space_id")
    op.create_check_constraint(
        "ck_utility_meters_utility_meter_exactly_one_asset",
        "utility_meters",
        "num_nonnulls(room_id, shop_id) = 1",
    )
    op.drop_constraint("uq_parking_spaces_scope_id", "parking_spaces", type_="unique")
