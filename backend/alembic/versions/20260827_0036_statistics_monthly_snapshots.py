"""Replace projection tables with archived monthly statistics snapshots.

Revision ID: 20260827_0036
Revises: 20260817_0035
Create Date: 2026-08-27 20:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260827_0036"
down_revision: str | None = "20260817_0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Keep legacy export names readable while accepting the 0813 statistics
    # contract names for newly queued jobs.
    # Older revisions created the constraint through an Alembic ``op`` table
    # definition while also supplying the already-prefixed name
    # ``ck_export_jobs_export_type``.  With the project's naming convention,
    # PostgreSQL therefore stores it as
    # ``ck_export_jobs_ck_export_jobs_export_type``.  The ORM-generated name
    # and some hand-created demo databases use ``ck_export_jobs_export_type``
    # (or the unqualified ``export_type``), so remove all known variants
    # conditionally before creating the canonical constraint below.
    for constraint_name in (
        "ck_export_jobs_ck_export_jobs_export_type",
        "ck_export_jobs_export_type",
        "export_type",
    ):
        op.execute(
            sa.text(f'ALTER TABLE export_jobs DROP CONSTRAINT IF EXISTS "{constraint_name}"')
        )
    op.create_check_constraint(
        "export_type",
        "export_jobs",
        "export_type IN ('rooms', 'room_utilities', 'owners', 'residents', "
        "'property_arrears', 'property_paid', 'property_fee_arrears', "
        "'property_fee_paid', 'shops', 'shop_arrears', 'shop_paid', "
        "'shop_fee_arrears', 'shop_fee_paid', 'parking_spaces', 'vehicles', "
        "'annual_parking_fees', 'shop_utilities', 'parking_utilities')",
    )
    # The projection chain is intentionally retired. CASCADE also removes any
    # stale foreign keys from local demo databases created from earlier heads.
    for table_name in (
        "statistics_room_feature_projections",
        "statistics_projection_states",
        "statistics_fee_projections",
        "statistics_asset_projections",
        "statistics_asset_monthly_facts",
        "statistics_invalidations",
    ):
        op.execute(sa.text(f"DROP TABLE IF EXISTS {table_name} CASCADE"))

    op.create_table(
        "statistics_monthly_snapshots",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("asset_type", sa.String(length=20), nullable=False),
        sa.Column("scope_id", sa.Uuid(), nullable=True),
        sa.Column("snapshot_month", sa.Date(), nullable=False),
        sa.Column("as_of_date", sa.Date(), nullable=False),
        sa.Column("total_count", sa.Integer(), nullable=False),
        sa.Column("primary_count", sa.Integer(), nullable=False),
        sa.Column("secondary_count", sa.Integer(), nullable=False),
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
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.CheckConstraint(
            "asset_type IN ('structure', 'shop', 'parking')",
            name=op.f("ck_statistics_monthly_snapshots_statistics_monthly_snapshot_asset_type"),
        ),
        sa.CheckConstraint(
            "snapshot_month = date_trunc('month', snapshot_month)::date",
            name=op.f("ck_statistics_monthly_snapshots_statistics_monthly_snapshot_month"),
        ),
        sa.CheckConstraint(
            "as_of_date = (date_trunc('month', snapshot_month) + interval '1 month - 1 day')::date",
            name=op.f("ck_statistics_monthly_snapshots_statistics_monthly_snapshot_as_of_date"),
        ),
        sa.CheckConstraint(
            "total_count >= 0 AND primary_count >= 0 AND secondary_count >= 0 "
            "AND ((asset_type IN ('structure', 'shop') "
            "AND primary_count + secondary_count = total_count) "
            "OR (asset_type = 'parking' "
            "AND secondary_count <= primary_count AND primary_count <= total_count))",
            name=op.f("ck_statistics_monthly_snapshots_statistics_monthly_snapshot_counts"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_statistics_monthly_snapshots_tenant_id_tenants",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_statistics_monthly_snapshots_scope_communities",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_statistics_monthly_snapshots"),
        sa.UniqueConstraint(
            "tenant_id",
            "community_id",
            "asset_type",
            "scope_id",
            "snapshot_month",
            name="uq_statistics_monthly_snapshot",
        ),
    )
    op.create_index(
        "ix_statistics_monthly_snapshots_tenant_id",
        "statistics_monthly_snapshots",
        ["tenant_id"],
    )
    op.create_index(
        "ix_statistics_monthly_snapshots_community_id",
        "statistics_monthly_snapshots",
        ["community_id"],
    )
    op.create_index(
        "ix_statistics_monthly_snapshots_scope_id",
        "statistics_monthly_snapshots",
        ["scope_id"],
    )
    op.create_index(
        "ix_statistics_monthly_snapshot_scope_month",
        "statistics_monthly_snapshots",
        ["tenant_id", "community_id", "asset_type", "snapshot_month"],
    )
    op.create_index(
        "uq_statistics_monthly_snapshot_unscoped",
        "statistics_monthly_snapshots",
        ["tenant_id", "community_id", "asset_type", "snapshot_month"],
        unique=True,
        postgresql_where=sa.text("scope_id IS NULL"),
    )


def downgrade() -> None:
    # The retired projection tables are deliberately not recreated. Restoring
    # them would reintroduce a data pipeline the current application no longer
    # owns; use a database backup when a full historical rollback is required.
    op.drop_index(
        "uq_statistics_monthly_snapshot_unscoped",
        table_name="statistics_monthly_snapshots",
    )
    op.drop_index(
        "ix_statistics_monthly_snapshot_scope_month",
        table_name="statistics_monthly_snapshots",
    )
    op.drop_index(
        "ix_statistics_monthly_snapshots_scope_id",
        table_name="statistics_monthly_snapshots",
    )
    op.drop_index(
        "ix_statistics_monthly_snapshots_community_id",
        table_name="statistics_monthly_snapshots",
    )
    op.drop_index(
        "ix_statistics_monthly_snapshots_tenant_id",
        table_name="statistics_monthly_snapshots",
    )
    op.drop_table("statistics_monthly_snapshots")
