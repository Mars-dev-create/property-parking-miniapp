"""Seed the server-owned plan catalog and normalized entitlement contracts.

Revision ID: 20260813_0016
Revises: 20260813_0015
Create Date: 2026-08-13
"""

from collections.abc import Sequence
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260813_0016"
down_revision: str | None = "20260813_0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TRIAL_PLAN_ID = UUID("1d9e83d6-3b6d-5bc2-b66c-183d83c0a1a7")
BASIC_PLAN_ID = UUID("a5c4bdee-3a71-53ec-962f-6976b86e5a62")
PROFESSIONAL_PLAN_ID = UUID("1e1e5ec7-1c83-5007-92c0-d84acba48870")

TRIAL_ENTITLEMENTS = {
    "building.enabled": True,
    "shop.enabled": True,
    "parking.enabled": True,
    "export.enabled": True,
    "custom_rbac.enabled": True,
    "members.limit": 10,
    "data.records.limit": 2000,
}
BASIC_ENTITLEMENTS = {
    "building.enabled": True,
    "shop.enabled": False,
    "parking.enabled": False,
    "export.enabled": False,
    "custom_rbac.enabled": False,
    "members.limit": 5,
    "data.records.limit": 5000,
}
PROFESSIONAL_ENTITLEMENTS = {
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
            entitlements_json=TRIAL_ENTITLEMENTS,
        )
    )
    op.bulk_insert(
        plans,
        [
            {
                "id": BASIC_PLAN_ID,
                "code": "BASIC",
                "name": "基础版",
                "status": "active",
                "trial_days": 0,
                "price_config_json": {
                    "currency": "CNY",
                    "monthly_cents": 9900,
                    "annual_cents": 99000,
                    "purchasable": True,
                    "display_order": 20,
                },
                "entitlements_json": BASIC_ENTITLEMENTS,
            },
            {
                "id": PROFESSIONAL_PLAN_ID,
                "code": "PROFESSIONAL",
                "name": "专业版",
                "status": "active",
                "trial_days": 0,
                "price_config_json": {
                    "currency": "CNY",
                    "monthly_cents": 29900,
                    "annual_cents": 299000,
                    "purchasable": True,
                    "display_order": 30,
                },
                "entitlements_json": PROFESSIONAL_ENTITLEMENTS,
            },
        ],
    )
    for legacy_code, plan_id, entitlements in (
        ("BASIC_DEMO", BASIC_PLAN_ID, BASIC_ENTITLEMENTS),
        ("PRO_DEMO", PROFESSIONAL_PLAN_ID, PROFESSIONAL_ENTITLEMENTS),
    ):
        op.execute(
            sa.text(
                """
                UPDATE subscriptions
                SET plan_id = :plan_id,
                    entitlement_snapshot_json = CAST(:entitlements AS jsonb),
                    updated_at = now(),
                    version = version + 1
                WHERE plan_id IN (SELECT id FROM plans WHERE code = :legacy_code)
                """
            ).bindparams(
                sa.bindparam(
                    "entitlements",
                    value=entitlements,
                    type_=postgresql.JSONB,
                ),
                plan_id=plan_id,
                legacy_code=legacy_code,
            )
        )
    op.execute(sa.text("DELETE FROM plans WHERE code IN ('BASIC_DEMO', 'PRO_DEMO')"))
    op.execute(
        sa.text(
            """
            UPDATE subscriptions
            SET entitlement_snapshot_json = CAST(:entitlements AS jsonb),
                updated_at = now(),
                version = version + 1
            WHERE plan_id = :plan_id
              AND status = 'trial'
              AND deleted_at IS NULL
            """
        ).bindparams(
            sa.bindparam(
                "entitlements",
                value=TRIAL_ENTITLEMENTS,
                type_=postgresql.JSONB,
            ),
            plan_id=TRIAL_PLAN_ID,
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE subscriptions
            SET plan_id = :trial_id,
                updated_at = now(),
                version = version + 1
            WHERE plan_id IN (:basic_id, :professional_id)
            """
        ).bindparams(
            trial_id=TRIAL_PLAN_ID,
            basic_id=BASIC_PLAN_ID,
            professional_id=PROFESSIONAL_PLAN_ID,
        )
    )
    op.execute(
        sa.text("DELETE FROM plans WHERE id IN (:basic_id, :professional_id)").bindparams(
            basic_id=BASIC_PLAN_ID,
            professional_id=PROFESSIONAL_PLAN_ID,
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE plans
            SET price_config_json = '{}'::jsonb,
                entitlements_json = '{"building.enabled": true, "members.limit": 10}'::jsonb
            WHERE id = :trial_id
            """
        ).bindparams(trial_id=TRIAL_PLAN_ID)
    )
