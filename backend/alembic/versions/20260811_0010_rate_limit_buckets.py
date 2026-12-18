"""Add PostgreSQL-backed abuse rate limit buckets.

Revision ID: 20260811_0010
Revises: 20260811_0009
Create Date: 2026-08-11
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260811_0010"
down_revision: str | None = "20260811_0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "rate_limit_buckets",
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False),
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
        sa.CheckConstraint(
            "char_length(key_hash) = 64 AND key_hash ~ '^[0-9a-f]{64}$'",
            name="ck_rate_limit_buckets_rate_limit_bucket_key_hash",
        ),
        sa.CheckConstraint(
            "request_count > 0",
            name="ck_rate_limit_buckets_rate_limit_bucket_request_count",
        ),
        sa.PrimaryKeyConstraint(
            "action",
            "key_hash",
            name="pk_rate_limit_buckets",
        ),
    )
    op.create_index(
        "ix_rate_limit_buckets_updated_at",
        "rate_limit_buckets",
        ["updated_at"],
    )


def downgrade() -> None:
    op.drop_table("rate_limit_buckets")
