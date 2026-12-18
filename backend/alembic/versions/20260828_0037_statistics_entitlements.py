"""Restore the 0813 statistics entitlements in the canonical plan catalog.

Revision ID: 20260828_0037
Revises: 20260827_0036
Create Date: 2026-08-28
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260828_0037"
down_revision: str | None = "20260827_0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Backfill the missing statistics capabilities without changing scope rules."""
    op.execute(
        sa.text(
            """
            UPDATE plans
            SET entitlements_json = entitlements_json || CASE upper(code)
                    WHEN 'BASIC' THEN
                        '{"statistics.structure": true, "statistics.full": false}'::jsonb
                    WHEN 'TRIAL' THEN
                        '{"statistics.structure": true, "statistics.full": true}'::jsonb
                    WHEN 'PROFESSIONAL' THEN
                        '{"statistics.structure": true, "statistics.full": true}'::jsonb
                END,
                updated_at = now(),
                version = version + 1
            WHERE upper(code) IN ('BASIC', 'TRIAL', 'PROFESSIONAL')
            """
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE subscriptions AS subscription
            SET entitlement_snapshot_json = subscription.entitlement_snapshot_json
                || CASE upper(plan.code)
                    WHEN 'BASIC' THEN
                        '{"statistics.structure": true, "statistics.full": false}'::jsonb
                    WHEN 'TRIAL' THEN
                        '{"statistics.structure": true, "statistics.full": true}'::jsonb
                    WHEN 'PROFESSIONAL' THEN
                        '{"statistics.structure": true, "statistics.full": true}'::jsonb
                END,
                updated_at = now(),
                version = subscription.version + 1
            FROM plans AS plan
            WHERE subscription.plan_id = plan.id
              AND upper(plan.code) IN ('BASIC', 'TRIAL', 'PROFESSIONAL')
              AND subscription.deleted_at IS NULL
            """
        )
    )


def downgrade() -> None:
    """Remove only the two statistics keys introduced by this migration."""
    op.execute(
        sa.text(
            """
            UPDATE subscriptions AS subscription
            SET entitlement_snapshot_json = subscription.entitlement_snapshot_json
                - 'statistics.structure'
                - 'statistics.full',
                updated_at = now(),
                version = subscription.version + 1
            FROM plans AS plan
            WHERE subscription.plan_id = plan.id
              AND upper(plan.code) IN ('BASIC', 'TRIAL', 'PROFESSIONAL')
              AND subscription.deleted_at IS NULL
            """
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE plans
            SET entitlements_json = entitlements_json
                - 'statistics.structure'
                - 'statistics.full',
                updated_at = now(),
                version = version + 1
            WHERE upper(code) IN ('BASIC', 'TRIAL', 'PROFESSIONAL')
            """
        )
    )
