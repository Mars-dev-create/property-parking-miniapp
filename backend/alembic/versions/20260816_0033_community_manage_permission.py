"""Add the stable community management permission.

Revision ID: 20260816_0033
Revises: 20260815_0032
Create Date: 2026-08-16 22:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260816_0033"
down_revision: str | None = "20260815_0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    connection = op.get_bind()
    connection.execute(
        sa.text(
            """
            INSERT INTO permissions (code, name, description, risk_level)
            VALUES (
                'community.manage',
                '小区管理',
                '新增、编辑、启停和受控删除当前物业下的小区。',
                'high'
            )
            ON CONFLICT (code) DO UPDATE SET
                name = EXCLUDED.name,
                description = EXCLUDED.description,
                risk_level = EXCLUDED.risk_level
            """
        )
    )
    connection.execute(
        sa.text(
            """
            INSERT INTO role_permissions (role_id, permission_code, allowed)
            SELECT id, 'community.manage', code IN ('OWNER', 'GENERAL_MANAGER')
            FROM roles
            WHERE is_system IS TRUE AND deleted_at IS NULL
            ON CONFLICT (role_id, permission_code) DO UPDATE SET
                allowed = EXCLUDED.allowed
            """
        )
    )


def downgrade() -> None:
    connection = op.get_bind()
    connection.execute(
        sa.text("DELETE FROM role_permissions WHERE permission_code = 'community.manage'")
    )
    connection.execute(sa.text("DELETE FROM permissions WHERE code = 'community.manage'"))
