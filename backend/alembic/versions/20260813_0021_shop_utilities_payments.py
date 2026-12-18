"""Add shop utility assets and utility payment references.

Revision ID: 20260813_0021
Revises: 20260813_0020
Create Date: 2026-08-13
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260813_0021"
down_revision: str | None = "20260813_0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        "ck_file_bindings_file_binding_resource_type",
        "file_bindings",
        type_="check",
    )
    op.create_check_constraint(
        "ck_file_bindings_file_binding_resource_type",
        "file_bindings",
        "resource_type IN "
        "('shop', 'payment', 'utility_record', 'profile', 'community', 'vehicle', 'parking')",
    )

    op.alter_column("utility_meters", "room_id", existing_type=sa.Uuid(), nullable=True)
    op.add_column("utility_meters", sa.Column("shop_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_utility_meters_scope_shop_shops",
        "utility_meters",
        "shops",
        ["tenant_id", "community_id", "shop_id"],
        ["tenant_id", "community_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_utility_meters_utility_meter_exactly_one_asset",
        "utility_meters",
        "num_nonnulls(room_id, shop_id) = 1",
    )
    op.create_index("ix_utility_meters_shop_id", "utility_meters", ["shop_id"])
    op.create_index(
        "uq_utility_meters_shop_type_active",
        "utility_meters",
        ["shop_id", "utility_type"],
        unique=True,
        postgresql_where=sa.text("status = 'active' AND shop_id IS NOT NULL"),
    )
    op.create_index(
        "ix_utility_meters_shop_type",
        "utility_meters",
        ["shop_id", "utility_type", "installed_on"],
    )

    op.alter_column(
        "utility_meter_replacements",
        "room_id",
        existing_type=sa.Uuid(),
        nullable=True,
    )
    op.add_column("utility_meter_replacements", sa.Column("shop_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_utility_replacements_scope_shop_shops",
        "utility_meter_replacements",
        "shops",
        ["tenant_id", "community_id", "shop_id"],
        ["tenant_id", "community_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_utility_meter_replacements_utility_replacement_exactly_one_asset",
        "utility_meter_replacements",
        "num_nonnulls(room_id, shop_id) = 1",
    )
    op.create_index(
        "ix_utility_meter_replacements_shop_id",
        "utility_meter_replacements",
        ["shop_id"],
    )
    op.create_index(
        "ix_utility_replacements_shop_replaced",
        "utility_meter_replacements",
        ["shop_id", "replaced_at"],
    )

    op.drop_constraint(
        "ck_utility_records_utility_record_payment_status",
        "utility_records",
        type_="check",
    )
    op.drop_column("utility_records", "payment_status")
    op.alter_column("utility_records", "room_id", existing_type=sa.Uuid(), nullable=True)
    op.add_column("utility_records", sa.Column("shop_id", sa.Uuid(), nullable=True))
    op.add_column(
        "utility_records",
        sa.Column("amount_paid_cents", sa.BigInteger(), server_default="0", nullable=False),
    )
    op.create_foreign_key(
        "fk_utility_records_scope_shop_shops",
        "utility_records",
        "shops",
        ["tenant_id", "community_id", "shop_id"],
        ["tenant_id", "community_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_utility_records_utility_record_exactly_one_asset",
        "utility_records",
        "num_nonnulls(room_id, shop_id) = 1",
    )
    op.create_check_constraint(
        "ck_utility_records_utility_record_paid_amount",
        "utility_records",
        "amount_paid_cents >= 0 AND amount_paid_cents <= amount_payable_cents",
    )
    op.create_index("ix_utility_records_shop_id", "utility_records", ["shop_id"])
    op.create_index(
        "uq_utility_records_shop_type_period_current",
        "utility_records",
        ["shop_id", "utility_type", "billing_year", "billing_month"],
        unique=True,
        postgresql_where=sa.text(
            "reading_status NOT IN ('corrected', 'void') AND shop_id IS NOT NULL"
        ),
    )
    op.create_index(
        "ix_utility_records_shop_period",
        "utility_records",
        ["shop_id", "utility_type", "billing_year", "billing_month"],
    )

    op.drop_constraint("ck_payments_payment_exactly_one_bill", "payments", type_="check")
    op.add_column("payments", sa.Column("utility_record_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_payments_scope_utility_record_utility_records",
        "payments",
        "utility_records",
        ["tenant_id", "community_id", "utility_record_id"],
        ["tenant_id", "community_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_payments_payment_exactly_one_bill",
        "payments",
        "num_nonnulls(property_fee_bill_id, shop_fee_bill_id, utility_record_id) = 1",
    )
    op.create_index("ix_payments_utility_record_id", "payments", ["utility_record_id"])
    op.create_index(
        "ix_payments_utility_record_paid_at",
        "payments",
        ["utility_record_id", "paid_at"],
    )


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM file_bindings WHERE resource_type = 'utility_record'"))
    op.execute(sa.text("DELETE FROM payments WHERE utility_record_id IS NOT NULL"))
    op.drop_index("ix_payments_utility_record_paid_at", table_name="payments")
    op.drop_index("ix_payments_utility_record_id", table_name="payments")
    op.drop_constraint("ck_payments_payment_exactly_one_bill", "payments", type_="check")
    op.drop_constraint(
        "fk_payments_scope_utility_record_utility_records",
        "payments",
        type_="foreignkey",
    )
    op.drop_column("payments", "utility_record_id")
    op.create_check_constraint(
        "ck_payments_payment_exactly_one_bill",
        "payments",
        "num_nonnulls(property_fee_bill_id, shop_fee_bill_id) = 1",
    )

    op.execute(sa.text("DELETE FROM utility_records WHERE shop_id IS NOT NULL"))
    op.drop_index("ix_utility_records_shop_period", table_name="utility_records")
    op.drop_index("uq_utility_records_shop_type_period_current", table_name="utility_records")
    op.drop_index("ix_utility_records_shop_id", table_name="utility_records")
    op.drop_constraint(
        "ck_utility_records_utility_record_paid_amount",
        "utility_records",
        type_="check",
    )
    op.drop_constraint(
        "ck_utility_records_utility_record_exactly_one_asset",
        "utility_records",
        type_="check",
    )
    op.drop_constraint(
        "fk_utility_records_scope_shop_shops",
        "utility_records",
        type_="foreignkey",
    )
    op.drop_column("utility_records", "amount_paid_cents")
    op.drop_column("utility_records", "shop_id")
    op.alter_column("utility_records", "room_id", existing_type=sa.Uuid(), nullable=False)
    op.add_column(
        "utility_records",
        sa.Column("payment_status", sa.String(length=20), server_default="unpaid", nullable=False),
    )
    op.create_check_constraint(
        "ck_utility_records_utility_record_payment_status",
        "utility_records",
        "payment_status IN ('unpaid', 'paid', 'overdue')",
    )

    op.execute(sa.text("DELETE FROM utility_meter_replacements WHERE shop_id IS NOT NULL"))
    op.drop_index(
        "ix_utility_replacements_shop_replaced",
        table_name="utility_meter_replacements",
    )
    op.drop_index("ix_utility_meter_replacements_shop_id", table_name="utility_meter_replacements")
    op.drop_constraint(
        "ck_utility_meter_replacements_utility_replacement_exactly_one_asset",
        "utility_meter_replacements",
        type_="check",
    )
    op.drop_constraint(
        "fk_utility_replacements_scope_shop_shops",
        "utility_meter_replacements",
        type_="foreignkey",
    )
    op.drop_column("utility_meter_replacements", "shop_id")
    op.alter_column(
        "utility_meter_replacements",
        "room_id",
        existing_type=sa.Uuid(),
        nullable=False,
    )

    op.execute(sa.text("DELETE FROM utility_meters WHERE shop_id IS NOT NULL"))
    op.drop_index("ix_utility_meters_shop_type", table_name="utility_meters")
    op.drop_index("uq_utility_meters_shop_type_active", table_name="utility_meters")
    op.drop_index("ix_utility_meters_shop_id", table_name="utility_meters")
    op.drop_constraint(
        "ck_utility_meters_utility_meter_exactly_one_asset",
        "utility_meters",
        type_="check",
    )
    op.drop_constraint(
        "fk_utility_meters_scope_shop_shops",
        "utility_meters",
        type_="foreignkey",
    )
    op.drop_column("utility_meters", "shop_id")
    op.alter_column("utility_meters", "room_id", existing_type=sa.Uuid(), nullable=False)

    op.drop_constraint(
        "ck_file_bindings_file_binding_resource_type",
        "file_bindings",
        type_="check",
    )
    op.create_check_constraint(
        "ck_file_bindings_file_binding_resource_type",
        "file_bindings",
        "resource_type IN ('shop', 'payment', 'profile', 'community', 'vehicle', 'parking')",
    )
