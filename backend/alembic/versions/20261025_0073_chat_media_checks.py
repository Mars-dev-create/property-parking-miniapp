"""Add chat message moderation status and asynchronous media checks.

Revision ID: 20261025_0073
Revises: 20261025_0072
Create Date: 2026-10-25
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261025_0073"
down_revision: str | None = "20261025_0072"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "chat_messages",
        sa.Column(
            "moderation_status",
            sa.String(length=16),
            server_default=sa.text("'approved'"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_chat_messages_chat_message_moderation_status",
        "chat_messages",
        "moderation_status IN ('approved', 'pending', 'rejected')",
    )

    op.create_table(
        "chat_media_checks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("file_id", sa.Uuid(), nullable=False),
        sa.Column("trace_id", sa.String(length=128), nullable=False),
        sa.Column(
            "status",
            sa.String(length=16),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column("suggest", sa.String(length=16), nullable=True),
        sa.Column("label", sa.Integer(), nullable=True),
        sa.Column("message_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="ck_chat_media_checks_chat_media_check_status",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "group_id"],
            ["groups.tenant_id", "groups.id"],
            name="fk_chat_media_checks_tenant_group_groups",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "file_id"],
            ["files.tenant_id", "files.community_id", "files.id"],
            name="fk_chat_media_checks_file_files",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user_profiles.id"],
            name="fk_chat_media_checks_user_profiles",
        ),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["chat_messages.id"],
            name="fk_chat_media_checks_message_chat_messages",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_chat_media_checks"),
        sa.UniqueConstraint("trace_id", name="uq_chat_media_checks_trace_id"),
    )
    op.create_index("ix_chat_media_checks_tenant_id", "chat_media_checks", ["tenant_id"])
    op.create_index("ix_chat_media_checks_community_id", "chat_media_checks", ["community_id"])
    op.create_index("ix_chat_media_checks_group_id", "chat_media_checks", ["group_id"])
    op.create_index("ix_chat_media_checks_user_id", "chat_media_checks", ["user_id"])
    op.create_index("ix_chat_media_checks_file_id", "chat_media_checks", ["file_id"])
    op.create_index(
        "ix_chat_media_checks_group_created",
        "chat_media_checks",
        ["tenant_id", "group_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_table("chat_media_checks")
    op.drop_constraint(
        "ck_chat_messages_chat_message_moderation_status",
        "chat_messages",
        type_="check",
    )
    op.drop_column("chat_messages", "moderation_status")
