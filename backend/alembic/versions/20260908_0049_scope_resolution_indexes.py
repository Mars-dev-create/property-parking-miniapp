"""Add indexes for authenticated scope resolution queries."""

from collections.abc import Sequence

from alembic import op

revision: str = "20260908_0049"
down_revision: str | None = "20260908_0048"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_group_resource_scopes_scope_group_community",
        "group_resource_scopes",
        ["tenant_id", "community_id", "group_id"],
    )
    op.create_index(
        "ix_group_members_scope_user_status",
        "group_members",
        ["tenant_id", "user_id", "status", "deleted_at"],
    )
    op.create_index(
        "ix_room_subject_bindings_scope_subject_status",
        "room_subject_bindings",
        ["tenant_id", "community_id", "subject_id", "status", "deleted_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_room_subject_bindings_scope_subject_status",
        table_name="room_subject_bindings",
    )
    op.drop_index("ix_group_members_scope_user_status", table_name="group_members")
    op.drop_index(
        "ix_group_resource_scopes_scope_group_community",
        table_name="group_resource_scopes",
    )
