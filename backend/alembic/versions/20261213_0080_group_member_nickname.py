"""Add group member nickname and remark.

群内昵称 nickname 在群里代替全局昵称展示；remark 是成员对这个群的私有备注，
只有本人可见。两列都可空，存量成员保持「无昵称、无备注」，显示时回落到
全局 UserProfile.nickname。

Revision ID: 20261213_0080
Revises: 20261213_0079
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261213_0080"
down_revision: str | None = "20261213_0079"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "group_members",
        sa.Column("nickname", sa.String(length=40), nullable=True),
    )
    op.add_column(
        "group_members",
        sa.Column("remark", sa.String(length=40), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("group_members", "remark")
    op.drop_column("group_members", "nickname")
