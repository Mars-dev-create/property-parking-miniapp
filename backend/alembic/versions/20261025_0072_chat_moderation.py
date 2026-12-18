"""Add chat content moderation records.

Revision ID: 20261025_0072
Revises: 20261025_0071
Create Date: 2026-10-25
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261025_0072"
down_revision: str | None = "20261025_0071"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "chat_moderation_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("target_type", sa.String(length=16), nullable=False),
        sa.Column("client_message_id", sa.Uuid(), nullable=True),
        sa.Column("file_id", sa.Uuid(), nullable=True),
        sa.Column("verdict", sa.String(length=16), nullable=False),
        sa.Column("label", sa.Integer(), nullable=True),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "target_type IN ('message', 'image')",
            name="ck_chat_moderation_records_chat_moderation_target_type",
        ),
        sa.CheckConstraint(
            "verdict IN ('risky', 'review', 'unavailable')",
            name="ck_chat_moderation_records_chat_moderation_verdict",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "group_id"],
            ["groups.tenant_id", "groups.id"],
            name="fk_chat_moderation_records_tenant_group_groups",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "file_id"],
            ["files.tenant_id", "files.community_id", "files.id"],
            name="fk_chat_moderation_records_file_files",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user_profiles.id"],
            name="fk_chat_moderation_records_user_profiles",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_chat_moderation_records"),
    )
    op.create_index(
        "ix_chat_moderation_records_tenant_id",
        "chat_moderation_records",
        ["tenant_id"],
    )
    op.create_index(
        "ix_chat_moderation_records_community_id",
        "chat_moderation_records",
        ["community_id"],
    )
    op.create_index(
        "ix_chat_moderation_records_group_id",
        "chat_moderation_records",
        ["group_id"],
    )
    op.create_index(
        "ix_chat_moderation_records_user_id",
        "chat_moderation_records",
        ["user_id"],
    )
    op.create_index(
        "ix_chat_moderation_records_scope_created",
        "chat_moderation_records",
        ["tenant_id", "community_id", "created_at"],
    )
    op.create_index(
        "ix_chat_moderation_records_user_created",
        "chat_moderation_records",
        ["user_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_table("chat_moderation_records")
