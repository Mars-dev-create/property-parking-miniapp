"""Update VIP plan catalog: 30-day trial, monthly/quarterly/yearly pricing.

Revision ID: 20261017_0056
Revises: 20261017_0055
Create Date: 2026-10-17 23:45:00.000000
"""

from collections.abc import Sequence
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261017_0056"
down_revision: str | None = "20261017_0055"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TRIAL_PLAN_ID = UUID("1d9e83d6-3b6d-5bc2-b66c-183d83c0a1a7")
BASIC_PLAN_ID = UUID("a5c4bdee-3a71-53ec-962f-6976b86e5a62")
PROFESSIONAL_PLAN_ID = UUID("1e1e5ec7-1c83-5007-92c0-d84acba48870")

VIP_MONTHLY_ID = UUID("2f3a9c1e-1001-4c1a-9b1a-000000000001")
VIP_QUARTERLY_ID = UUID("2f3a9c1e-1001-4c1a-9b1a-000000000002")
VIP_YEARLY_ID = UUID("2f3a9c1e-1001-4c1a-9b1a-000000000003")

VIP_ENTITLEMENTS = {
    "building.enabled": True,
    "shop.enabled": True,
    "parking.enabled": True,
    "export.enabled": True,
    "custom_rbac.enabled": True,
    "members.limit": 50,
    "data.records.limit": 100000,
}


def upgrade() -> None:
    plans = sa.table(
        "plans",
        sa.column("id", sa.Uuid),
        sa.column("code", sa.String),
        sa.column("name", sa.String),
        sa.column("status", sa.String),
        sa.column("trial_days", sa.Integer),
        sa.column("price_config_json", postgresql.JSONB),
        sa.column("entitlements_json", postgresql.JSONB),
    )
    op.execute(
        plans.update()
        .where(plans.c.id == TRIAL_PLAN_ID)
        .values(
            name="新人首月免费",
            status="active",
            trial_days=30,
            price_config_json={
                "currency": "CNY",
                "monthly_cents": 0,
                "quarterly_cents": 0,
                "annual_cents": 0,
                "billing_period_months": 1,
                "purchasable": False,
                "display_order": 10,
            },
            entitlements_json=VIP_ENTITLEMENTS,
        )
    )
    op.execute(
        plans.update()
        .where(plans.c.id.in_([BASIC_PLAN_ID, PROFESSIONAL_PLAN_ID]))
        .values(status="retired")
    )
    op.bulk_insert(
        plans,
        [
            {
                "id": VIP_MONTHLY_ID,
                "code": "VIP_MONTHLY",
                "name": "VIP月卡",
                "status": "active",
                "trial_days": 0,
                "price_config_json": {
                    "currency": "CNY",
                    "monthly_cents": 990,
                    "quarterly_cents": None,
                    "annual_cents": None,
                    "billing_period_months": 1,
                    "purchasable": True,
                    "display_order": 20,
                },
                "entitlements_json": VIP_ENTITLEMENTS,
            },
            {
                "id": VIP_QUARTERLY_ID,
                "code": "VIP_QUARTERLY",
                "name": "VIP季卡",
                "status": "active",
                "trial_days": 0,
                "price_config_json": {
                    "currency": "CNY",
                    "monthly_cents": None,
                    "quarterly_cents": 2490,
                    "annual_cents": None,
                    "billing_period_months": 3,
                    "purchasable": True,
                    "display_order": 30,
                },
                "entitlements_json": VIP_ENTITLEMENTS,
            },
            {
                "id": VIP_YEARLY_ID,
                "code": "VIP_YEARLY",
                "name": "VIP年卡",
                "status": "active",
                "trial_days": 0,
                "price_config_json": {
                    "currency": "CNY",
                    "monthly_cents": None,
                    "quarterly_cents": None,
                    "annual_cents": 8990,
                    "billing_period_months": 12,
                    "purchasable": True,
                    "display_order": 40,
                },
                "entitlements_json": VIP_ENTITLEMENTS,
            },
        ],
    )


def downgrade() -> None:
    plans = sa.table(
        "plans",
        sa.column("id", sa.Uuid),
        sa.column("status", sa.String),
        sa.column("name", sa.String),
        sa.column("trial_days", sa.Integer),
        sa.column("price_config_json", postgresql.JSONB),
    )
    op.execute(
        plans.delete().where(plans.c.id.in_([VIP_MONTHLY_ID, VIP_QUARTERLY_ID, VIP_YEARLY_ID]))
    )
    op.execute(
        plans.update()
        .where(plans.c.id == TRIAL_PLAN_ID)
        .values(
            name="30 天试用版",
            status="active",
            trial_days=30,
            price_config_json={
                "currency": "CNY",
                "monthly_cents": 0,
                "annual_cents": 0,
                "purchasable": False,
                "display_order": 10,
            },
        )
    )
    op.execute(
        plans.update()
        .where(plans.c.id.in_([BASIC_PLAN_ID, PROFESSIONAL_PLAN_ID]))
        .values(status="active")
    )
