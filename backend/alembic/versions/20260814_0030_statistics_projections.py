"""add consumable statistics projections

Revision ID: 20260814_0030
Revises: 20260814_0029
Create Date: 2026-08-14 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260814_0030"
down_revision: str | None = "20260814_0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "statistics_invalidations",
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
    )
    op.add_column(
        "statistics_invalidations",
        sa.Column(
            "available_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column(
        "statistics_invalidations",
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "statistics_invalidations",
        sa.Column("locked_by", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "statistics_invalidations",
        sa.Column(
            "attempt_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )
    op.add_column(
        "statistics_invalidations",
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "statistics_invalidations",
        sa.Column("last_error_code", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "statistics_invalidations",
        sa.Column("last_error_summary", sa.Text(), nullable=True),
    )
    op.create_check_constraint(
        "ck_statistics_invalidations_statistics_invalidation_status",
        "statistics_invalidations",
        "status IN ('pending', 'processing', 'failed', 'processed', 'dead_letter')",
    )
    op.create_check_constraint(
        "ck_statistics_invalidations_statistics_invalidation_attempt_count",
        "statistics_invalidations",
        "attempt_count BETWEEN 0 AND 20",
    )
    op.create_index(
        "ix_statistics_invalidations_dispatch",
        "statistics_invalidations",
        ["status", "available_at", "invalidated_at"],
    )
    op.execute(
        sa.text(
            "UPDATE statistics_invalidations "
            "SET status = 'processed', processed_at = invalidated_at "
            "WHERE community_id IS NULL"
        )
    )

    op.create_table(
        "statistics_asset_projections",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("resource_type", sa.String(length=20), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("building_id", sa.Uuid(), nullable=True),
        sa.Column("parking_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("lifecycle_status", sa.String(length=24), nullable=False),
        sa.Column("usage_status", sa.String(length=24), nullable=False),
        sa.Column(
            "included_in_denominator",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column("source_version", sa.Integer(), nullable=False),
        sa.Column("refreshed_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "resource_type IN ('room', 'shop', 'parking')",
            name="ck_statistics_asset_projections_statistics_asset_projection_resource_type",
        ),
        sa.CheckConstraint(
            "char_length(lifecycle_status) BETWEEN 2 AND 24",
            name="ck_statistics_asset_projections_statistics_asset_projection_lifecycle_status",
        ),
        sa.CheckConstraint(
            "char_length(usage_status) BETWEEN 2 AND 24",
            name="ck_statistics_asset_projections_statistics_asset_projection_usage_status",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_statistics_asset_projections_scope_communities",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_statistics_asset_projections_tenant_id_tenants",
        ),
        sa.PrimaryKeyConstraint(
            "tenant_id",
            "community_id",
            "resource_type",
            "resource_id",
            name="pk_statistics_asset_projections",
        ),
    )
    op.create_index(
        "ix_statistics_asset_projections_building_id",
        "statistics_asset_projections",
        ["building_id"],
    )
    op.create_index(
        "ix_statistics_asset_projections_parking_ledger_id",
        "statistics_asset_projections",
        ["parking_ledger_id"],
    )
    op.create_index(
        "ix_statistics_asset_projections_dashboard",
        "statistics_asset_projections",
        ["tenant_id", "community_id", "resource_type", "building_id"],
    )
    op.create_index(
        "ix_statistics_asset_projections_usage",
        "statistics_asset_projections",
        ["tenant_id", "community_id", "resource_type", "usage_status"],
    )

    op.create_table(
        "statistics_fee_projections",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("source_kind", sa.String(length=32), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("resource_type", sa.String(length=20), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("building_id", sa.Uuid(), nullable=True),
        sa.Column("parking_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("fee_type", sa.String(length=20), nullable=False),
        sa.Column("billing_year", sa.Integer(), nullable=False),
        sa.Column("billing_month", sa.Integer(), nullable=False),
        sa.Column("asset_count", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("bill_count", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("payable_cents", sa.BigInteger(), nullable=False),
        sa.Column("paid_cents", sa.BigInteger(), nullable=False),
        sa.Column("outstanding_cents", sa.BigInteger(), nullable=False),
        sa.Column(
            "overdue_bill_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "overdue_outstanding_cents",
            sa.BigInteger(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("as_of_date", sa.Date(), nullable=False),
        sa.Column("source_version", sa.Integer(), nullable=False),
        sa.Column("refreshed_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "resource_type IN ('room', 'shop', 'parking')",
            name="ck_statistics_fee_projections_statistics_fee_projection_resource_type",
        ),
        sa.CheckConstraint(
            "fee_type IN ('property', 'shop', 'parking', 'utility')",
            name="ck_statistics_fee_projections_statistics_fee_projection_fee_type",
        ),
        sa.CheckConstraint(
            "source_kind IN ('property_fee_bill', 'shop_fee_bill', "
            "'parking_fee_bill', 'utility_record')",
            name="ck_statistics_fee_projections_statistics_fee_projection_source_kind",
        ),
        sa.CheckConstraint(
            "billing_year BETWEEN 2000 AND 2100 AND billing_month BETWEEN 1 AND 12",
            name="ck_statistics_fee_projections_statistics_fee_projection_period",
        ),
        sa.CheckConstraint(
            "asset_count = 1 AND bill_count = 1",
            name="ck_statistics_fee_projections_statistics_fee_projection_row_cardinality",
        ),
        sa.CheckConstraint(
            "payable_cents >= 0 AND paid_cents >= 0 "
            "AND outstanding_cents = payable_cents - paid_cents "
            "AND outstanding_cents >= 0",
            name="ck_statistics_fee_projections_statistics_fee_projection_amounts",
        ),
        sa.CheckConstraint(
            "overdue_bill_count IN (0, 1) "
            "AND overdue_outstanding_cents >= 0 "
            "AND overdue_outstanding_cents <= outstanding_cents",
            name="ck_statistics_fee_projections_statistics_fee_projection_overdue",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_statistics_fee_projections_scope_communities",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_statistics_fee_projections_tenant_id_tenants",
        ),
        sa.PrimaryKeyConstraint(
            "tenant_id",
            "community_id",
            "source_kind",
            "source_id",
            name="pk_statistics_fee_projections",
        ),
    )
    op.create_index(
        "ix_statistics_fee_projections_resource_id",
        "statistics_fee_projections",
        ["resource_id"],
    )
    op.create_index(
        "ix_statistics_fee_projections_building_id",
        "statistics_fee_projections",
        ["building_id"],
    )
    op.create_index(
        "ix_statistics_fee_projections_parking_ledger_id",
        "statistics_fee_projections",
        ["parking_ledger_id"],
    )
    op.create_index(
        "ix_statistics_fee_projections_dashboard",
        "statistics_fee_projections",
        ["tenant_id", "community_id", "billing_year", "fee_type", "building_id"],
    )
    op.create_index(
        "ix_statistics_fee_projections_overdue",
        "statistics_fee_projections",
        ["tenant_id", "community_id", "as_of_date", "fee_type"],
    )

    op.create_table(
        "statistics_projection_states",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("as_of_date", sa.Date(), nullable=False),
        sa.Column("refreshed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_invalidation_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_statistics_projection_states_scope_communities",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_statistics_projection_states_tenant_id_tenants",
        ),
        sa.PrimaryKeyConstraint(
            "tenant_id",
            "community_id",
            name="pk_statistics_projection_states",
        ),
    )
    op.create_index(
        "ix_statistics_projection_states_freshness",
        "statistics_projection_states",
        ["refreshed_at", "as_of_date"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_statistics_projection_states_freshness",
        table_name="statistics_projection_states",
    )
    op.drop_table("statistics_projection_states")
    op.drop_index(
        "ix_statistics_fee_projections_overdue",
        table_name="statistics_fee_projections",
    )
    op.drop_index(
        "ix_statistics_fee_projections_dashboard",
        table_name="statistics_fee_projections",
    )
    op.drop_index(
        "ix_statistics_fee_projections_parking_ledger_id",
        table_name="statistics_fee_projections",
    )
    op.drop_index(
        "ix_statistics_fee_projections_building_id",
        table_name="statistics_fee_projections",
    )
    op.drop_index(
        "ix_statistics_fee_projections_resource_id",
        table_name="statistics_fee_projections",
    )
    op.drop_table("statistics_fee_projections")
    op.drop_index(
        "ix_statistics_asset_projections_usage",
        table_name="statistics_asset_projections",
    )
    op.drop_index(
        "ix_statistics_asset_projections_dashboard",
        table_name="statistics_asset_projections",
    )
    op.drop_index(
        "ix_statistics_asset_projections_parking_ledger_id",
        table_name="statistics_asset_projections",
    )
    op.drop_index(
        "ix_statistics_asset_projections_building_id",
        table_name="statistics_asset_projections",
    )
    op.drop_table("statistics_asset_projections")
    op.drop_index(
        "ix_statistics_invalidations_dispatch",
        table_name="statistics_invalidations",
    )
    op.drop_constraint(
        "ck_statistics_invalidations_statistics_invalidation_attempt_count",
        "statistics_invalidations",
        type_="check",
    )
    op.drop_constraint(
        "ck_statistics_invalidations_statistics_invalidation_status",
        "statistics_invalidations",
        type_="check",
    )
    op.drop_column("statistics_invalidations", "last_error_summary")
    op.drop_column("statistics_invalidations", "last_error_code")
    op.drop_column("statistics_invalidations", "processed_at")
    op.drop_column("statistics_invalidations", "attempt_count")
    op.drop_column("statistics_invalidations", "locked_by")
    op.drop_column("statistics_invalidations", "locked_at")
    op.drop_column("statistics_invalidations", "available_at")
    op.drop_column("statistics_invalidations", "status")
