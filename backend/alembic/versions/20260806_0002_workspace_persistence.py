"""Add workspace initialization persistence schema.

Revision ID: 20260806_0002
Revises: 20260804_0001
Create Date: 2026-08-06
"""

from collections.abc import Sequence
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260806_0002"
down_revision: str | None = "20260804_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TRIAL_PLAN_ID = UUID("1d9e83d6-3b6d-5bc2-b66c-183d83c0a1a7")


def lifecycle_columns(*, versioned: bool = True, soft_delete: bool = True) -> list[sa.Column]:
    columns = [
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
    ]
    if versioned:
        columns.append(sa.Column("version", sa.Integer(), server_default="1", nullable=False))
    if soft_delete:
        columns.append(sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    return columns


def upgrade() -> None:
    op.create_table(
        "plans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        sa.Column("trial_days", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "price_config_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "entitlements_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        *lifecycle_columns(),
        sa.CheckConstraint(
            "status IN ('active', 'inactive', 'retired')",
            name="ck_plans_plan_status",
        ),
        sa.CheckConstraint(
            "trial_days >= 0",
            name="ck_plans_plan_trial_days_nonnegative",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_plans"),
        sa.UniqueConstraint("code", name="uq_plans_code"),
    )

    op.create_table(
        "subscriptions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("plan_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("grace_ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_order_id", sa.Uuid(), nullable=True),
        sa.Column(
            "entitlement_snapshot_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        *lifecycle_columns(),
        sa.CheckConstraint(
            "status IN ('trial', 'active', 'grace', 'expired', 'cancelled')",
            name="ck_subscriptions_subscription_status",
        ),
        sa.CheckConstraint(
            "source IN ('trial', 'admin', 'purchase')",
            name="ck_subscriptions_subscription_source",
        ),
        sa.CheckConstraint(
            "ends_at > starts_at",
            name="ck_subscriptions_subscription_period",
        ),
        sa.CheckConstraint(
            "grace_ends_at IS NULL OR grace_ends_at >= ends_at",
            name="ck_subscriptions_subscription_grace_period",
        ),
        sa.ForeignKeyConstraint(
            ["plan_id"],
            ["plans.id"],
            name="fk_subscriptions_plan_id_plans",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_subscriptions_tenant_id_tenants",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_subscriptions"),
    )
    op.create_index("ix_subscriptions_tenant_id", "subscriptions", ["tenant_id"])
    op.create_index("ix_subscriptions_plan_id", "subscriptions", ["plan_id"])
    op.create_index(
        "ix_subscriptions_tenant_period",
        "subscriptions",
        ["tenant_id", "starts_at", "ends_at"],
    )
    op.create_index(
        "uq_subscriptions_tenant_current",
        "subscriptions",
        ["tenant_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL AND status IN ('trial', 'active', 'grace')"),
    )

    op.create_table(
        "idempotency_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=True),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.Uuid(), nullable=False),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="processing", nullable=False),
        sa.Column("resource_type", sa.String(length=64), nullable=True),
        sa.Column("resource_id", sa.Uuid(), nullable=True),
        sa.Column("response_status", sa.Integer(), nullable=True),
        sa.Column(
            "response_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        *lifecycle_columns(versioned=False, soft_delete=False),
        sa.CheckConstraint(
            "status IN ('processing', 'succeeded', 'failed')",
            name="ck_idempotency_records_idempotency_record_status",
        ),
        sa.CheckConstraint(
            "response_status IS NULL OR response_status BETWEEN 100 AND 599",
            name="ck_idempotency_records_idempotency_record_response_status",
        ),
        sa.CheckConstraint(
            "status = 'processing' OR completed_at IS NOT NULL",
            name="ck_idempotency_records_idempotency_record_completion",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_idempotency_records_tenant_id_tenants",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user_profiles.id"],
            name="fk_idempotency_records_user_id_user_profiles",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_idempotency_records"),
        sa.UniqueConstraint(
            "user_id",
            "action",
            "idempotency_key",
            name="uq_idempotency_records_user_action_key",
        ),
    )
    op.create_index("ix_idempotency_records_tenant_id", "idempotency_records", ["tenant_id"])
    op.create_index("ix_idempotency_records_user_id", "idempotency_records", ["user_id"])
    op.create_index(
        "ix_idempotency_records_expires_at",
        "idempotency_records",
        ["expires_at"],
    )
    op.create_index(
        "ix_idempotency_records_tenant_action",
        "idempotency_records",
        ["tenant_id", "action"],
    )

    plans_table = sa.table(
        "plans",
        sa.column("id", sa.Uuid),
        sa.column("code", sa.String),
        sa.column("name", sa.String),
        sa.column("status", sa.String),
        sa.column("trial_days", sa.Integer),
        sa.column("price_config_json", postgresql.JSONB),
        sa.column("entitlements_json", postgresql.JSONB),
    )
    op.bulk_insert(
        plans_table,
        [
            {
                "id": TRIAL_PLAN_ID,
                "code": "TRIAL",
                "name": "30 天试用版",
                "status": "active",
                "trial_days": 30,
                "price_config_json": {},
                "entitlements_json": {
                    "building.enabled": True,
                    "members.limit": 10,
                },
            }
        ],
    )


def downgrade() -> None:
    op.drop_table("idempotency_records")
    op.drop_table("subscriptions")
    op.drop_table("plans")
