"""Add annual shop bills and typed payment bill references.

Revision ID: 20260813_0020
Revises: 20260813_0019
Create Date: 2026-08-13
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260813_0020"
down_revision: str | None = "20260813_0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "shop_fee_bills",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("shop_id", sa.Uuid(), nullable=False),
        sa.Column("billing_period_start", sa.Date(), nullable=False),
        sa.Column("billing_period_end", sa.Date(), nullable=False),
        sa.Column("billing_year", sa.Integer(), nullable=False),
        sa.Column("amount_due_cents", sa.BigInteger(), nullable=False),
        sa.Column("discount_amount_cents", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("amount_payable_cents", sa.BigInteger(), nullable=False),
        sa.Column("amount_paid_cents", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="draft", nullable=False),
        sa.Column("pricing_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint(
            "billing_year BETWEEN 2000 AND 2100",
            name="ck_shop_fee_bills_shop_fee_bill_year",
        ),
        sa.CheckConstraint(
            "billing_period_end >= billing_period_start",
            name="ck_shop_fee_bills_shop_fee_bill_period",
        ),
        sa.CheckConstraint(
            "amount_due_cents > 0 AND discount_amount_cents >= 0 "
            "AND amount_payable_cents = amount_due_cents - discount_amount_cents "
            "AND amount_payable_cents >= 0 AND amount_paid_cents >= 0 "
            "AND amount_paid_cents <= amount_payable_cents",
            name="ck_shop_fee_bills_shop_fee_bill_amounts",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'issued', 'partially_paid', 'paid', 'overdue', 'void')",
            name="ck_shop_fee_bills_shop_fee_bill_status",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(pricing_snapshot) = 'object'",
            name="ck_shop_fee_bills_shop_fee_bill_pricing_snapshot",
        ),
        sa.CheckConstraint(
            "(status = 'draft' AND issued_at IS NULL AND voided_at IS NULL) OR "
            "(status IN ('issued', 'partially_paid', 'paid', 'overdue') "
            "AND issued_at IS NOT NULL AND voided_at IS NULL) OR "
            "(status = 'void' AND voided_at IS NOT NULL)",
            name="ck_shop_fee_bills_shop_fee_bill_lifecycle",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_shop_fee_bills_tenant_id_tenants",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "shop_id"],
            ["shops.tenant_id", "shops.community_id", "shops.id"],
            name="fk_shop_fee_bills_scope_shop_shops",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_shop_fee_bills"),
        sa.UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_shop_fee_bills_scope_id",
        ),
    )
    op.create_index("ix_shop_fee_bills_tenant_id", "shop_fee_bills", ["tenant_id"])
    op.create_index("ix_shop_fee_bills_community_id", "shop_fee_bills", ["community_id"])
    op.create_index("ix_shop_fee_bills_shop_id", "shop_fee_bills", ["shop_id"])
    op.create_index(
        "uq_shop_fee_bills_shop_year_active",
        "shop_fee_bills",
        ["shop_id", "billing_year"],
        unique=True,
        postgresql_where=sa.text("status <> 'void'"),
    )
    op.create_index(
        "ix_shop_fee_bills_scope_status_due",
        "shop_fee_bills",
        ["tenant_id", "community_id", "status", "due_date"],
    )
    op.create_index(
        "ix_shop_fee_bills_shop_year",
        "shop_fee_bills",
        ["shop_id", "billing_year"],
    )

    op.drop_index("ix_payments_bill_paid_at", table_name="payments")
    op.drop_index("ix_payments_bill_id", table_name="payments")
    op.drop_constraint("fk_payments_scope_bill_property_fee_bills", "payments", type_="foreignkey")
    op.alter_column("payments", "bill_id", new_column_name="property_fee_bill_id")
    op.alter_column("payments", "property_fee_bill_id", existing_type=sa.Uuid(), nullable=True)
    op.add_column("payments", sa.Column("shop_fee_bill_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_payments_scope_property_bill_property_fee_bills",
        "payments",
        "property_fee_bills",
        ["tenant_id", "community_id", "property_fee_bill_id"],
        ["tenant_id", "community_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_payments_scope_shop_bill_shop_fee_bills",
        "payments",
        "shop_fee_bills",
        ["tenant_id", "community_id", "shop_fee_bill_id"],
        ["tenant_id", "community_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_payments_payment_exactly_one_bill",
        "payments",
        "num_nonnulls(property_fee_bill_id, shop_fee_bill_id) = 1",
    )
    op.create_index(
        "ix_payments_property_bill_paid_at",
        "payments",
        ["property_fee_bill_id", "paid_at"],
    )
    op.create_index(
        "ix_payments_property_fee_bill_id",
        "payments",
        ["property_fee_bill_id"],
    )
    op.create_index(
        "ix_payments_shop_bill_paid_at",
        "payments",
        ["shop_fee_bill_id", "paid_at"],
    )
    op.create_index("ix_payments_shop_fee_bill_id", "payments", ["shop_fee_bill_id"])


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM payments WHERE shop_fee_bill_id IS NOT NULL"))
    op.drop_index("ix_payments_shop_fee_bill_id", table_name="payments")
    op.drop_index("ix_payments_property_fee_bill_id", table_name="payments")
    op.drop_index("ix_payments_shop_bill_paid_at", table_name="payments")
    op.drop_index("ix_payments_property_bill_paid_at", table_name="payments")
    op.drop_constraint("ck_payments_payment_exactly_one_bill", "payments", type_="check")
    op.drop_constraint(
        "fk_payments_scope_shop_bill_shop_fee_bills",
        "payments",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_payments_scope_property_bill_property_fee_bills",
        "payments",
        type_="foreignkey",
    )
    op.drop_column("payments", "shop_fee_bill_id")
    op.alter_column("payments", "property_fee_bill_id", existing_type=sa.Uuid(), nullable=False)
    op.alter_column("payments", "property_fee_bill_id", new_column_name="bill_id")
    op.create_foreign_key(
        "fk_payments_scope_bill_property_fee_bills",
        "payments",
        "property_fee_bills",
        ["tenant_id", "community_id", "bill_id"],
        ["tenant_id", "community_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_payments_bill_id", "payments", ["bill_id"])
    op.create_index("ix_payments_bill_paid_at", "payments", ["bill_id", "paid_at"])
    op.drop_table("shop_fee_bills")
