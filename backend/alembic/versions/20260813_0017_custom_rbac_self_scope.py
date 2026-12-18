"""Add custom-role name uniqueness and server-owned SELF identity bindings.

Revision ID: 20260813_0017
Revises: 20260813_0016
Create Date: 2026-08-13
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260813_0017"
down_revision: str | None = "20260813_0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "uq_roles_tenant_name_active",
        "roles",
        ["tenant_id", "name"],
        unique=True,
        postgresql_where=sa.text("tenant_id IS NOT NULL AND deleted_at IS NULL"),
    )
    op.create_table(
        "user_subject_bindings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("reviewed_by_member_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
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
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "source IN ('invitation', 'self_claim', 'admin')",
            name="ck_user_subject_bindings_user_subject_binding_source",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'inactive')",
            name="ck_user_subject_bindings_user_subject_binding_status",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "subject_id"],
            ["subjects.tenant_id", "subjects.id"],
            name="fk_user_subject_bindings_tenant_subject_subjects",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user_profiles.id"],
            name="fk_user_subject_bindings_user_id_user_profiles",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_member_id"],
            ["group_members.id"],
            name="fk_user_subject_bindings_reviewed_by_member_id_group_members",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_user_subject_bindings"),
    )
    op.create_index(
        "ix_user_subject_bindings_tenant_id",
        "user_subject_bindings",
        ["tenant_id"],
    )
    op.create_index(
        "ix_user_subject_bindings_user_id",
        "user_subject_bindings",
        ["user_id"],
    )
    op.create_index(
        "ix_user_subject_bindings_subject_id",
        "user_subject_bindings",
        ["subject_id"],
    )
    op.create_index(
        "ix_user_subject_bindings_reviewed_by_member_id",
        "user_subject_bindings",
        ["reviewed_by_member_id"],
    )
    op.create_index(
        "uq_user_subject_bindings_tenant_user_active",
        "user_subject_bindings",
        ["tenant_id", "user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active' AND deleted_at IS NULL"),
    )
    op.create_index(
        "uq_user_subject_bindings_tenant_subject_active",
        "user_subject_bindings",
        ["tenant_id", "subject_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active' AND deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_user_subject_bindings_tenant_subject_active",
        table_name="user_subject_bindings",
    )
    op.drop_index(
        "uq_user_subject_bindings_tenant_user_active",
        table_name="user_subject_bindings",
    )
    op.drop_index(
        "ix_user_subject_bindings_reviewed_by_member_id",
        table_name="user_subject_bindings",
    )
    op.drop_index(
        "ix_user_subject_bindings_subject_id",
        table_name="user_subject_bindings",
    )
    op.drop_index(
        "ix_user_subject_bindings_user_id",
        table_name="user_subject_bindings",
    )
    op.drop_index(
        "ix_user_subject_bindings_tenant_id",
        table_name="user_subject_bindings",
    )
    op.drop_table("user_subject_bindings")
    op.drop_index("uq_roles_tenant_name_active", table_name="roles")
