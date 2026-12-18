"""Add subscription payment orders, provider events and refunds.

Revision ID: 20261030_0075
Revises: 20261026_0074
Create Date: 2026-10-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261030_0075"
down_revision: str | None = "20261026_0074"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "subscription_orders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("plan_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("billing_cycle", sa.String(length=16), nullable=False),
        sa.Column("amount_cents", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default=sa.text("'CNY'")),
        sa.Column(
            "status", sa.String(length=20), nullable=False, server_default=sa.text("'pending'")
        ),
        sa.Column(
            "provider", sa.String(length=20), nullable=False, server_default=sa.text("'huifu'")
        ),
        sa.Column("provider_order_id", sa.String(length=128), nullable=True),
        sa.Column("provider_transaction_id", sa.String(length=128), nullable=True),
        sa.Column("req_seq_id", sa.String(length=64), nullable=False),
        sa.Column("request_date", sa.String(length=8), nullable=False),
        sa.Column("idempotency_key", sa.Uuid(), nullable=False),
        sa.Column(
            "plan_snapshot_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "pay_params_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_code", sa.String(length=64), nullable=True),
        sa.Column("failure_message", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "billing_cycle IN ('monthly', 'quarterly', 'annual')",
            name="ck_subscription_orders_subscription_order_billing_cycle",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'paid', 'failed', 'expired', "
            "'cancelled', 'refund_pending', 'refunded')",
            name="ck_subscription_orders_subscription_order_status",
        ),
        sa.CheckConstraint(
            "amount_cents > 0",
            name="ck_subscription_orders_subscription_order_amount_positive",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_subscription_orders_tenant_id_tenants"
        ),
        sa.ForeignKeyConstraint(
            ["plan_id"], ["plans.id"], name="fk_subscription_orders_plan_id_plans"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["user_profiles.id"],
            name="fk_subscription_orders_creator_user_profiles",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_subscription_orders"),
        sa.UniqueConstraint(
            "provider",
            "req_seq_id",
            name="uq_subscription_orders_provider_req_seq",
        ),
        sa.UniqueConstraint(
            "created_by_user_id",
            "idempotency_key",
            name="uq_subscription_orders_creator_idempotency",
        ),
    )
    op.create_index("ix_subscription_orders_tenant_id", "subscription_orders", ["tenant_id"])
    op.create_index("ix_subscription_orders_plan_id", "subscription_orders", ["plan_id"])
    op.create_index(
        "ix_subscription_orders_created_by_user_id",
        "subscription_orders",
        ["created_by_user_id"],
    )
    op.create_index(
        "ix_subscription_orders_tenant_status",
        "subscription_orders",
        ["tenant_id", "status"],
    )

    op.create_table(
        "subscription_payment_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column(
            "provider", sa.String(length=20), nullable=False, server_default=sa.text("'huifu'")
        ),
        sa.Column("event_key", sa.String(length=128), nullable=False),
        sa.Column("req_seq_id", sa.String(length=64), nullable=False),
        sa.Column("sign_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("payload_digest", sa.String(length=64), nullable=False),
        sa.Column("trans_stat", sa.String(length=1), nullable=False, server_default=sa.text("''")),
        sa.Column("processed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "trans_stat IN ('S', 'F', 'P', 'I', '')",
            name="ck_subscription_payment_events_subscription_payment_event_trans_stat",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_subscription_payment_events_tenant_id_tenants",
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["subscription_orders.id"],
            name="fk_subscription_payment_events_order_id",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_subscription_payment_events"),
        sa.UniqueConstraint(
            "provider",
            "event_key",
            name="uq_subscription_payment_events_provider_event",
        ),
    )
    op.create_index(
        "ix_subscription_payment_events_tenant_id", "subscription_payment_events", ["tenant_id"]
    )
    op.create_index(
        "ix_subscription_payment_events_order_id", "subscription_payment_events", ["order_id"]
    )

    op.create_table(
        "subscription_refunds",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "provider", sa.String(length=20), nullable=False, server_default=sa.text("'huifu'")
        ),
        sa.Column("req_seq_id", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.Uuid(), nullable=False),
        sa.Column("provider_refund_id", sa.String(length=128), nullable=True),
        sa.Column("amount_cents", sa.BigInteger(), nullable=False),
        sa.Column(
            "status", sa.String(length=20), nullable=False, server_default=sa.text("'pending'")
        ),
        sa.Column("reason", sa.String(length=200), nullable=False),
        sa.Column("failure_message", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'succeeded', 'failed')",
            name="ck_subscription_refunds_subscription_refund_status",
        ),
        sa.CheckConstraint(
            "amount_cents > 0",
            name="ck_subscription_refunds_subscription_refund_amount_positive",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"], ["tenants.id"], name="fk_subscription_refunds_tenant_id_tenants"
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["subscription_orders.id"],
            name="fk_subscription_refunds_order_id",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["user_profiles.id"],
            name="fk_subscription_refunds_creator_user_profiles",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_subscription_refunds"),
        sa.UniqueConstraint(
            "provider",
            "req_seq_id",
            name="uq_subscription_refunds_provider_req_seq",
        ),
        sa.UniqueConstraint(
            "created_by_user_id",
            "idempotency_key",
            name="uq_subscription_refunds_creator_idempotency",
        ),
    )
    op.create_index("ix_subscription_refunds_tenant_id", "subscription_refunds", ["tenant_id"])
    op.create_index("ix_subscription_refunds_order_id", "subscription_refunds", ["order_id"])


def downgrade() -> None:
    op.drop_index("ix_subscription_refunds_order_id", table_name="subscription_refunds")
    op.drop_index("ix_subscription_refunds_tenant_id", table_name="subscription_refunds")
    op.drop_table("subscription_refunds")
    op.drop_index(
        "ix_subscription_payment_events_order_id", table_name="subscription_payment_events"
    )
    op.drop_index(
        "ix_subscription_payment_events_tenant_id", table_name="subscription_payment_events"
    )
    op.drop_table("subscription_payment_events")
    op.drop_index("ix_subscription_orders_tenant_status", table_name="subscription_orders")
    op.drop_index("ix_subscription_orders_created_by_user_id", table_name="subscription_orders")
    op.drop_index("ix_subscription_orders_plan_id", table_name="subscription_orders")
    op.drop_index("ix_subscription_orders_tenant_id", table_name="subscription_orders")
    op.drop_table("subscription_orders")
