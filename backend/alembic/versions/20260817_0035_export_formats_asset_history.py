"""Add XLSX exports, room exports and monthly asset history.

Revision ID: 20260817_0035
Revises: 20260816_0034
Create Date: 2026-08-17 18:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260817_0035"
down_revision: str | None = "20260816_0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_EXPORT_TYPES = (
    "owners",
    "residents",
    "property_arrears",
    "property_paid",
    "shops",
    "shop_arrears",
    "shop_paid",
    "parking_spaces",
    "vehicles",
    "annual_parking_fees",
    "shop_utilities",
    "parking_utilities",
)
EXPORT_TYPES = ("statistics_workbook", "rooms", "room_utilities", *OLD_EXPORT_TYPES)


def upgrade() -> None:
    op.drop_constraint("ck_export_jobs_export_type", "export_jobs", type_="check")
    op.create_check_constraint(
        "ck_export_jobs_export_type",
        "export_jobs",
        f"export_type IN {EXPORT_TYPES!r}",
    )
    op.add_column(
        "export_jobs",
        sa.Column(
            "output_format",
            sa.String(length=10),
            server_default=sa.text("'csv'"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_export_jobs_export_output_format",
        "export_jobs",
        "output_format IN ('csv', 'xlsx')",
    )

    op.create_table(
        "statistics_asset_monthly_facts",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("resource_type", sa.String(length=20), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("snapshot_month", sa.Date(), nullable=False),
        sa.Column("building_id", sa.Uuid(), nullable=True),
        sa.Column("parking_ledger_id", sa.Uuid(), nullable=True),
        sa.Column("as_of_date", sa.Date(), nullable=False),
        sa.Column("denominator_count", sa.Integer(), nullable=False),
        sa.Column("primary_count", sa.Integer(), nullable=False),
        sa.Column("secondary_count", sa.Integer(), nullable=False),
        sa.Column("source_version", sa.Integer(), nullable=False),
        sa.Column("source_refreshed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "resource_type IN ('room', 'shop', 'parking')",
            name=("ck_statistics_asset_monthly_facts_statistics_asset_monthly_fact_resource_type"),
        ),
        sa.CheckConstraint(
            "snapshot_month = date_trunc('month', snapshot_month)::date",
            name=("ck_statistics_asset_monthly_facts_statistics_asset_monthly_fact_month_start"),
        ),
        sa.CheckConstraint(
            "denominator_count IN (0, 1) AND primary_count IN (0, 1) "
            "AND secondary_count IN (0, 1) "
            "AND secondary_count <= primary_count "
            "AND primary_count <= denominator_count",
            name="ck_statistics_asset_monthly_facts_statistics_asset_monthly_fact_counts",
        ),
        sa.CheckConstraint(
            "(resource_type IN ('room', 'shop') AND secondary_count = 0) "
            "OR resource_type = 'parking'",
            name=(
                "ck_statistics_asset_monthly_facts_"
                "statistics_asset_monthly_fact_secondary_semantics"
            ),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_statistics_asset_monthly_facts_tenant_id_tenants",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_statistics_asset_monthly_facts_scope_communities",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "tenant_id",
            "community_id",
            "resource_type",
            "resource_id",
            "snapshot_month",
            name="pk_statistics_asset_monthly_facts",
        ),
    )
    op.create_index(
        "ix_statistics_asset_monthly_facts_building_id",
        "statistics_asset_monthly_facts",
        ["building_id"],
    )
    op.create_index(
        "ix_statistics_asset_monthly_facts_parking_ledger_id",
        "statistics_asset_monthly_facts",
        ["parking_ledger_id"],
    )
    op.create_index(
        "ix_statistics_asset_monthly_facts_dashboard",
        "statistics_asset_monthly_facts",
        ["tenant_id", "community_id", "snapshot_month", "resource_type", "building_id"],
    )
    op.create_index(
        "ix_statistics_asset_monthly_facts_parking_scope",
        "statistics_asset_monthly_facts",
        ["tenant_id", "community_id", "snapshot_month", "parking_ledger_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_statistics_asset_monthly_facts_parking_scope",
        table_name="statistics_asset_monthly_facts",
    )
    op.drop_index(
        "ix_statistics_asset_monthly_facts_dashboard",
        table_name="statistics_asset_monthly_facts",
    )
    op.drop_index(
        "ix_statistics_asset_monthly_facts_parking_ledger_id",
        table_name="statistics_asset_monthly_facts",
    )
    op.drop_index(
        "ix_statistics_asset_monthly_facts_building_id",
        table_name="statistics_asset_monthly_facts",
    )
    op.drop_table("statistics_asset_monthly_facts")

    op.drop_constraint(
        "ck_export_jobs_export_output_format",
        "export_jobs",
        type_="check",
    )
    op.drop_column("export_jobs", "output_format")
    op.drop_constraint("ck_export_jobs_export_type", "export_jobs", type_="check")
    op.create_check_constraint(
        "ck_export_jobs_export_type",
        "export_jobs",
        f"export_type IN {OLD_EXPORT_TYPES!r}",
    )
