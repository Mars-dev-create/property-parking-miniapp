"""Add annual property bills and manual payment records.

Revision ID: 20260811_0009
Revises: 20260811_0008
Create Date: 2026-08-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260811_0009"
down_revision: str | None = "20260811_0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def lifecycle_columns() -> list[sa.Column]:
    return [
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
    ]


def upgrade() -> None:
    op.create_table(
        "property_fee_bills",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("room_id", sa.Uuid(), nullable=False),
        sa.Column("billing_period_start", sa.Date(), nullable=False),
        sa.Column("billing_period_end", sa.Date(), nullable=False),
        sa.Column("billing_year", sa.Integer(), nullable=False),
        sa.Column("amount_due_cents", sa.BigInteger(), nullable=False),
        sa.Column(
            "discount_amount_cents",
            sa.BigInteger(),
            server_default="0",
            nullable=False,
        ),
        sa.Column("amount_payable_cents", sa.BigInteger(), nullable=False),
        sa.Column("amount_paid_cents", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="draft", nullable=False),
        sa.Column("pricing_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        *lifecycle_columns(),
        sa.CheckConstraint(
            "billing_year BETWEEN 2000 AND 2100",
            name="ck_property_fee_bills_property_fee_bill_year",
        ),
        sa.CheckConstraint(
            "billing_period_end >= billing_period_start",
            name="ck_property_fee_bills_property_fee_bill_period",
        ),
        sa.CheckConstraint(
            "amount_due_cents > 0 AND discount_amount_cents >= 0 "
            "AND amount_payable_cents = amount_due_cents - discount_amount_cents "
            "AND amount_payable_cents >= 0 AND amount_paid_cents >= 0 "
            "AND amount_paid_cents <= amount_payable_cents",
            name="ck_property_fee_bills_property_fee_bill_amounts",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'issued', 'partially_paid', 'paid', 'overdue', 'void')",
            name="ck_property_fee_bills_property_fee_bill_status",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(pricing_snapshot) = 'object'",
            name="ck_property_fee_bills_property_fee_bill_pricing_snapshot",
        ),
        sa.CheckConstraint(
            "(status = 'draft' AND issued_at IS NULL AND voided_at IS NULL) OR "
            "(status IN ('issued', 'partially_paid', 'paid', 'overdue') "
            "AND issued_at IS NOT NULL AND voided_at IS NULL) OR "
            "(status = 'void' AND voided_at IS NOT NULL)",
            name="ck_property_fee_bills_property_fee_bill_lifecycle",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_property_fee_bills_tenant_id_tenants",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "room_id"],
            ["rooms.tenant_id", "rooms.community_id", "rooms.id"],
            name="fk_property_fee_bills_scope_room_rooms",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_property_fee_bills"),
        sa.UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_property_fee_bills_scope_id",
        ),
    )
    op.create_index("ix_property_fee_bills_tenant_id", "property_fee_bills", ["tenant_id"])
    op.create_index(
        "ix_property_fee_bills_community_id",
        "property_fee_bills",
        ["community_id"],
    )
    op.create_index("ix_property_fee_bills_room_id", "property_fee_bills", ["room_id"])
    op.create_index(
        "uq_property_fee_bills_room_year_active",
        "property_fee_bills",
        ["room_id", "billing_year"],
        unique=True,
        postgresql_where=sa.text("status <> 'void'"),
    )
    op.create_index(
        "ix_property_fee_bills_scope_status_due",
        "property_fee_bills",
        ["tenant_id", "community_id", "status", "due_date"],
    )
    op.create_index(
        "ix_property_fee_bills_room_year",
        "property_fee_bills",
        ["room_id", "billing_year"],
    )

    op.create_table(
        "payment_proofs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("object_key", sa.String(length=240), nullable=False),
        sa.Column("original_name", sa.String(length=200), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("uploaded_by_member_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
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
        sa.CheckConstraint(
            "content_type IN ('image/jpeg', 'image/png', 'application/pdf')",
            name="ck_payment_proofs_payment_proof_content_type",
        ),
        sa.CheckConstraint(
            "size_bytes BETWEEN 1 AND 5242880",
            name="ck_payment_proofs_payment_proof_size",
        ),
        sa.CheckConstraint(
            "char_length(sha256) = 64 AND sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_payment_proofs_payment_proof_sha256",
        ),
        sa.CheckConstraint(
            "status = 'active'",
            name="ck_payment_proofs_payment_proof_status",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_payment_proofs_tenant_id_tenants",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_payment_proofs_scope_communities",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by_member_id"],
            ["group_members.id"],
            name="fk_payment_proofs_uploaded_by_member_id_group_members",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_payment_proofs"),
        sa.UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_payment_proofs_scope_id",
        ),
        sa.UniqueConstraint("object_key", name="uq_payment_proofs_object_key"),
    )
    op.create_index("ix_payment_proofs_tenant_id", "payment_proofs", ["tenant_id"])
    op.create_index(
        "ix_payment_proofs_community_id",
        "payment_proofs",
        ["community_id"],
    )
    op.create_index(
        "ix_payment_proofs_uploaded_by_member_id",
        "payment_proofs",
        ["uploaded_by_member_id"],
    )
    op.create_index(
        "ix_payment_proofs_scope_created",
        "payment_proofs",
        ["tenant_id", "community_id", "created_at"],
    )

    op.create_table(
        "payments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("bill_id", sa.Uuid(), nullable=False),
        sa.Column("amount_cents", sa.BigInteger(), nullable=False),
        sa.Column("method", sa.String(length=24), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="succeeded", nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("operator_member_id", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("proof_file_id", sa.Uuid(), nullable=True),
        sa.Column("reverses_payment_id", sa.Uuid(), nullable=True),
        *lifecycle_columns(),
        sa.CheckConstraint("amount_cents <> 0", name="ck_payments_payment_amount_nonzero"),
        sa.CheckConstraint(
            "method IN ('cash', 'bank_transfer', 'wechat', 'other')",
            name="ck_payments_payment_method",
        ),
        sa.CheckConstraint(
            "source IN ('manual', 'reversal')",
            name="ck_payments_payment_source",
        ),
        sa.CheckConstraint(
            "status IN ('succeeded', 'reversed')",
            name="ck_payments_payment_status",
        ),
        sa.CheckConstraint(
            "(source = 'manual' AND amount_cents > 0 AND reverses_payment_id IS NULL) OR "
            "(source = 'reversal' AND amount_cents < 0 AND reverses_payment_id IS NOT NULL)",
            name="ck_payments_payment_source_amount",
        ),
        sa.CheckConstraint(
            "source <> 'reversal' OR char_length(reason) BETWEEN 2 AND 500",
            name="ck_payments_payment_reversal_reason",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_payments_tenant_id_tenants",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "bill_id"],
            [
                "property_fee_bills.tenant_id",
                "property_fee_bills.community_id",
                "property_fee_bills.id",
            ],
            name="fk_payments_scope_bill_property_fee_bills",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "proof_file_id"],
            ["payment_proofs.tenant_id", "payment_proofs.community_id", "payment_proofs.id"],
            name="fk_payments_scope_proof_payment_proofs",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["operator_member_id"],
            ["group_members.id"],
            name="fk_payments_operator_member_id_group_members",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "reverses_payment_id"],
            ["payments.tenant_id", "payments.community_id", "payments.id"],
            name="fk_payments_scope_reversed_payment_payments",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_payments"),
        sa.UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_payments_scope_id",
        ),
    )
    op.create_index("ix_payments_tenant_id", "payments", ["tenant_id"])
    op.create_index("ix_payments_community_id", "payments", ["community_id"])
    op.create_index("ix_payments_bill_id", "payments", ["bill_id"])
    op.create_index(
        "ix_payments_operator_member_id",
        "payments",
        ["operator_member_id"],
    )
    op.create_index(
        "uq_payments_reverses_payment",
        "payments",
        ["reverses_payment_id"],
        unique=True,
        postgresql_where=sa.text("reverses_payment_id IS NOT NULL"),
    )
    op.create_index("ix_payments_bill_paid_at", "payments", ["bill_id", "paid_at"])
    op.create_index(
        "uq_payments_proof_file_id",
        "payments",
        ["proof_file_id"],
        unique=True,
        postgresql_where=sa.text("proof_file_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_table("payments")
    op.drop_table("payment_proofs")
    op.drop_table("property_fee_bills")
