"""Allow every export type defined by the current export catalog.

Revision ID: 20261019_0058
Revises: 20261019_0057
Create Date: 2026-10-19 13:10:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261019_0058"
down_revision: str | None = "20261019_0057"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EXPORT_TYPES = (
    "statistics_workbook",
    "rooms",
    "room_utilities",
    "owners",
    "residents",
    "property_arrears",
    "property_paid",
    "property_fee_arrears",
    "property_fee_paid",
    "shops",
    "shop_arrears",
    "shop_paid",
    "shop_fee_arrears",
    "shop_fee_paid",
    "parking_spaces",
    "vehicles",
    "annual_parking_fees",
    "shop_utilities",
    "parking_utilities",
)
LEGACY_EXPORT_TYPES = (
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


def upgrade() -> None:
    op.execute("ALTER TABLE export_jobs DROP CONSTRAINT IF EXISTS ck_export_jobs_export_type")
    op.execute(
        "ALTER TABLE export_jobs ADD CONSTRAINT ck_export_jobs_export_type "
        f"CHECK (export_type IN {EXPORT_TYPES!r})"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE export_jobs DROP CONSTRAINT IF EXISTS ck_export_jobs_export_type")
    op.execute(
        "ALTER TABLE export_jobs ADD CONSTRAINT ck_export_jobs_export_type "
        f"CHECK (export_type IN {LEGACY_EXPORT_TYPES!r})"
    )
