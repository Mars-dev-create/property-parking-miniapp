"""Add an explicit unverified shop operation state.

Revision ID: 20260815_0031
Revises: 20260814_0030
Create Date: 2026-08-15 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260815_0031"
down_revision: str | None = "20260814_0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        op.f("ck_shops_ck_shops_shop_operation_status"),
        "shops",
        type_="check",
    )
    op.create_check_constraint(
        "shop_operation_status",
        "shops",
        "operation_status IN ('unverified', 'self_operated', 'leased', 'vacant', 'renovating')",
    )
    op.execute(
        sa.text(
            """
            UPDATE shops AS shop
            SET operation_status = 'unverified'
            WHERE shop.deleted_at IS NULL
              AND (
                (
                  shop.operation_status = 'self_operated'
                  AND NOT EXISTS (
                    SELECT 1 FROM shop_subject_bindings AS binding
                    WHERE binding.shop_id = shop.id
                      AND binding.relation_type IN ('owner', 'operator')
                      AND binding.status = 'active'
                      AND binding.deleted_at IS NULL
                  )
                )
                OR (
                  shop.operation_status = 'leased'
                  AND NOT EXISTS (
                    SELECT 1 FROM shop_subject_bindings AS binding
                    WHERE binding.shop_id = shop.id
                      AND binding.relation_type = 'tenant'
                      AND binding.status = 'active'
                      AND binding.deleted_at IS NULL
                  )
                )
                OR (
                  shop.operation_status = 'vacant'
                  AND EXISTS (
                    SELECT 1 FROM shop_subject_bindings AS binding
                    WHERE binding.shop_id = shop.id
                      AND binding.relation_type IN ('tenant', 'operator')
                      AND binding.status = 'active'
                      AND binding.deleted_at IS NULL
                  )
                )
              )
            """
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE shops SET operation_status = 'vacant' WHERE operation_status = 'unverified'"
        )
    )
    op.drop_constraint(
        op.f("ck_shops_shop_operation_status"),
        "shops",
        type_="check",
    )
    op.create_check_constraint(
        "shop_operation_status",
        "shops",
        "operation_status IN ('self_operated', 'leased', 'vacant', 'renovating')",
    )
