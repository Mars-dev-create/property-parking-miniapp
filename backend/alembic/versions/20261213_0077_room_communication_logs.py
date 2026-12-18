"""Add room communication logs.

沟通记录独立成表：原先多条记录拼进 rooms.owner_voice（上限 500 字），
容量和语义都不适合承载长期累积的沟通历史。这里按条落库并支持软删。

Revision ID: 20261213_0077
Revises: 20261205_0076
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261213_0077"
down_revision: str | None = "20261205_0076"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "room_communication_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("room_id", sa.Uuid(), nullable=False),
        sa.Column("content", sa.String(length=500), nullable=False),
        sa.Column("operator_member_id", sa.Uuid(), nullable=False),
        sa.Column("operator_name", sa.String(length=80), nullable=False),
        sa.Column("occurred_at", sa.Date(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "char_length(content) BETWEEN 1 AND 500",
            name="room_communication_log_content",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_room_communication_logs_tenant_id_tenants",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "room_id"],
            ["rooms.tenant_id", "rooms.community_id", "rooms.id"],
            name="fk_room_communication_logs_scope_room_rooms",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_room_communication_logs_tenant_id",
        "room_communication_logs",
        ["tenant_id"],
    )
    op.create_index(
        "ix_room_communication_logs_community_id",
        "room_communication_logs",
        ["community_id"],
    )
    op.create_index(
        "ix_room_communication_logs_room_id",
        "room_communication_logs",
        ["room_id"],
    )
    op.create_index(
        "ix_room_communication_logs_room_occurred",
        "room_communication_logs",
        ["room_id", "occurred_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_room_communication_logs_room_occurred",
        table_name="room_communication_logs",
    )
    op.drop_index("ix_room_communication_logs_room_id", table_name="room_communication_logs")
    op.drop_index(
        "ix_room_communication_logs_community_id", table_name="room_communication_logs"
    )
    op.drop_index("ix_room_communication_logs_tenant_id", table_name="room_communication_logs")
    op.drop_table("room_communication_logs")
