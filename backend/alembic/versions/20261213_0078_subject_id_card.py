"""Add subject id card fields.

个人身份证复用 SUBJECT_DATA_KEY 的加密模式：hash 用于查重，
ciphertext 用 Fernet 加密保存明文，masked 供列表脱敏展示。

Revision ID: 20261213_0078
Revises: 20261213_0077
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261213_0078"
down_revision: str | None = "20261213_0077"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "subjects",
        sa.Column("id_card_hash", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "subjects",
        sa.Column("id_card_ciphertext", sa.LargeBinary(), nullable=True),
    )
    op.add_column(
        "subjects",
        sa.Column("id_card_masked", sa.String(length=32), nullable=True),
    )
    op.create_index(
        "ix_subjects_id_card_hash",
        "subjects",
        ["id_card_hash"],
    )


def downgrade() -> None:
    op.drop_index("ix_subjects_id_card_hash", table_name="subjects")
    op.drop_column("subjects", "id_card_masked")
    op.drop_column("subjects", "id_card_ciphertext")
    op.drop_column("subjects", "id_card_hash")
