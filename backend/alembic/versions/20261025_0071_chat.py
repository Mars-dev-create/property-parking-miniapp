"""Add local group chat messages, read states and reports.

Revision ID: 20261025_0071
Revises: 20261022_0070
Create Date: 2026-10-25
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261025_0071"
down_revision: str | None = "20261022_0070"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


CHAT_PURPOSE_CHECK = (
    "purpose IN "
    "('shop_image', 'payment_proof', 'avatar', 'community_logo', 'asset_document', "
    "'chat_image')"
)
LEGACY_PURPOSE_CHECK = (
    "purpose IN ('shop_image', 'payment_proof', 'avatar', 'community_logo', 'asset_document')"
)


def _is_purpose_check(sqltext: str) -> bool:
    return (
        "purpose IN" in sqltext
        or "purpose)::text = ANY" in sqltext
        or "purpose::text = ANY" in sqltext
    )


def _replace_purpose_check(expression: str) -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    inspector.clear_cache()
    purpose_constraint = next(
        (
            constraint
            for constraint in inspector.get_check_constraints("files")
            if _is_purpose_check(constraint.get("sqltext") or "")
        ),
        None,
    )
    if purpose_constraint is None:
        op.create_check_constraint("ck_files_file_purpose", "files", expression)
        return
    name = purpose_constraint.get("name")
    if not name:
        raise RuntimeError("files purpose check constraint has no name")
    preparer = bind.dialect.identifier_preparer
    quoted_table = preparer.quote("files")
    op.execute(sa.text(f"ALTER TABLE {quoted_table} DROP CONSTRAINT {preparer.quote(name)}"))
    op.execute(
        sa.text(
            f"ALTER TABLE {quoted_table} ADD CONSTRAINT {preparer.quote(name)} CHECK ({expression})"
        )
    )


def upgrade() -> None:
    _replace_purpose_check(CHAT_PURPOSE_CHECK)

    op.create_table(
        "chat_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("sender_user_id", sa.Uuid(), nullable=False),
        sa.Column("client_message_id", sa.Uuid(), nullable=False),
        sa.Column("message_type", sa.String(length=16), nullable=False),
        sa.Column("text_content", sa.Text(), nullable=True),
        sa.Column("image_file_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "message_type IN ('text', 'image')",
            name="ck_chat_messages_chat_message_type",
        ),
        sa.CheckConstraint(
            "(message_type = 'text' AND text_content IS NOT NULL "
            "AND char_length(text_content) BETWEEN 1 AND 2000 AND image_file_id IS NULL) OR "
            "(message_type = 'image' AND text_content IS NULL AND image_file_id IS NOT NULL)",
            name="ck_chat_messages_chat_message_content",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "group_id"],
            ["groups.tenant_id", "groups.id"],
            name="fk_chat_messages_tenant_group_groups",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "image_file_id"],
            ["files.tenant_id", "files.community_id", "files.id"],
            name="fk_chat_messages_image_file_files",
        ),
        sa.ForeignKeyConstraint(
            ["sender_user_id"],
            ["user_profiles.id"],
            name="fk_chat_messages_sender_user_profiles",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_chat_messages"),
        sa.UniqueConstraint(
            "group_id",
            "sender_user_id",
            "client_message_id",
            name="uq_chat_messages_group_sender_client",
        ),
    )
    op.create_index("ix_chat_messages_tenant_id", "chat_messages", ["tenant_id"])
    op.create_index("ix_chat_messages_community_id", "chat_messages", ["community_id"])
    op.create_index("ix_chat_messages_group_id", "chat_messages", ["group_id"])
    op.create_index("ix_chat_messages_sender_user_id", "chat_messages", ["sender_user_id"])
    op.create_index(
        "ix_chat_messages_group_created_id",
        "chat_messages",
        ["group_id", "created_at", "id"],
    )
    op.create_index(
        "ix_chat_messages_community_created",
        "chat_messages",
        ["tenant_id", "community_id", "created_at"],
    )

    op.create_table(
        "chat_read_states",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("last_read_message_id", sa.Uuid(), nullable=True),
        sa.Column("last_read_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["tenant_id", "group_id"],
            ["groups.tenant_id", "groups.id"],
            name="fk_chat_read_states_tenant_group_groups",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["last_read_message_id"],
            ["chat_messages.id"],
            name="fk_chat_read_states_last_read_message_chat_messages",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user_profiles.id"],
            name="fk_chat_read_states_user_profile",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_chat_read_states"),
        sa.UniqueConstraint("group_id", "user_id", name="uq_chat_read_states_group_user"),
    )
    op.create_index("ix_chat_read_states_tenant_id", "chat_read_states", ["tenant_id"])
    op.create_index("ix_chat_read_states_community_id", "chat_read_states", ["community_id"])
    op.create_index("ix_chat_read_states_group_id", "chat_read_states", ["group_id"])
    op.create_index("ix_chat_read_states_user_id", "chat_read_states", ["user_id"])
    op.create_index(
        "ix_chat_read_states_tenant_user",
        "chat_read_states",
        ["tenant_id", "user_id"],
    )

    op.create_table(
        "chat_reports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("message_id", sa.Uuid(), nullable=False),
        sa.Column("reporter_user_id", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column("handled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("handled_by_user_id", sa.Uuid(), nullable=True),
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
            "status IN ('pending', 'handled', 'dismissed')",
            name="ck_chat_reports_chat_report_status",
        ),
        sa.CheckConstraint(
            "char_length(reason) BETWEEN 1 AND 200",
            name="ck_chat_reports_chat_report_reason",
        ),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["chat_messages.id"],
            name="fk_chat_reports_message_chat_messages",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "group_id"],
            ["groups.tenant_id", "groups.id"],
            name="fk_chat_reports_tenant_group_groups",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reporter_user_id"],
            ["user_profiles.id"],
            name="fk_chat_reports_reporter_user_profiles",
        ),
        sa.ForeignKeyConstraint(
            ["handled_by_user_id"],
            ["user_profiles.id"],
            name="fk_chat_reports_handler_user_profiles",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_chat_reports"),
        sa.UniqueConstraint(
            "message_id",
            "reporter_user_id",
            name="uq_chat_reports_message_reporter",
        ),
    )
    op.create_index("ix_chat_reports_tenant_id", "chat_reports", ["tenant_id"])
    op.create_index("ix_chat_reports_community_id", "chat_reports", ["community_id"])
    op.create_index("ix_chat_reports_group_id", "chat_reports", ["group_id"])
    op.create_index("ix_chat_reports_message_id", "chat_reports", ["message_id"])
    op.create_index("ix_chat_reports_reporter_user_id", "chat_reports", ["reporter_user_id"])
    op.create_index(
        "ix_chat_reports_status_created",
        "chat_reports",
        ["status", "created_at"],
    )


def downgrade() -> None:
    op.drop_table("chat_reports")
    op.drop_table("chat_read_states")
    op.drop_table("chat_messages")
    _replace_purpose_check(LEGACY_PURPOSE_CHECK)
