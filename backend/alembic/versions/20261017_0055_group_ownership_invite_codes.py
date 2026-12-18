"""Add group ownership, long-lived invite codes and member permission overrides.

Revision ID: 20261017_0055
Revises: 20260920_0054
Create Date: 2026-10-17 18:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261017_0055"
down_revision: str | None = "20260920_0054"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "groups",
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_groups_created_by_user_id_user_profiles",
        "groups",
        "user_profiles",
        ["created_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_groups_created_by_user_id",
        "groups",
        ["created_by_user_id"],
    )

    # 历史负责人组：群主回填为租户负责人
    op.execute(
        """
        UPDATE groups AS g
        SET created_by_user_id = t.owner_user_id
        FROM tenants AS t
        WHERE g.tenant_id = t.id
          AND g.created_by_user_id IS NULL
          AND EXISTS (
              SELECT 1
              FROM group_members AS gm
              JOIN roles AS r ON r.id = gm.role_id
              WHERE gm.group_id = g.id
                AND gm.status = 'active'
                AND gm.deleted_at IS NULL
                AND r.code = 'OWNER'
          )
        """
    )
    # 其余历史群组：群主回填为最早加入的成员
    op.execute(
        """
        UPDATE groups AS g
        SET created_by_user_id = earliest.user_id
        FROM (
            SELECT DISTINCT ON (gm.group_id) gm.group_id, gm.user_id
            FROM group_members AS gm
            WHERE gm.status = 'active'
              AND gm.deleted_at IS NULL
            ORDER BY gm.group_id, gm.joined_at, gm.id
        ) AS earliest
        WHERE g.id = earliest.group_id
          AND g.created_by_user_id IS NULL
        """
    )

    op.create_table(
        "group_invite_codes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("code_ciphertext", sa.Text(), nullable=False),
        sa.Column(
            "status", sa.String(length=20), server_default=sa.text("'active'"), nullable=False
        ),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.CheckConstraint(
            "char_length(code_hash) = 64 AND code_hash ~ '^[0-9a-f]{64}$'",
            name="group_invite_code_hash",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'revoked')",
            name="group_invite_code_status",
        ),
        sa.CheckConstraint(
            "(status = 'revoked' AND revoked_at IS NOT NULL) "
            "OR (status = 'active' AND revoked_at IS NULL)",
            name="group_invite_code_revocation",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["user_profiles.id"],
            name="fk_group_invite_codes_created_by_user_id_user_profiles",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "group_id"],
            ["groups.tenant_id", "groups.id"],
            name="fk_group_invite_codes_tenant_group_groups",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code_hash", name="uq_group_invite_codes_code_hash"),
    )
    op.create_index("ix_group_invite_codes_tenant_id", "group_invite_codes", ["tenant_id"])
    op.create_index("ix_group_invite_codes_group_id", "group_invite_codes", ["group_id"])
    op.create_index(
        "ix_group_invite_codes_created_by_user_id",
        "group_invite_codes",
        ["created_by_user_id"],
    )
    op.create_index(
        "ix_group_invite_codes_tenant_status",
        "group_invite_codes",
        ["tenant_id", "status"],
    )
    op.create_index(
        "uq_group_invite_codes_active_group",
        "group_invite_codes",
        ["group_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )

    op.create_table(
        "group_member_permission_overrides",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("membership_id", sa.Uuid(), nullable=False),
        sa.Column("permission_code", sa.String(length=64), nullable=False),
        sa.Column("allowed", sa.Boolean(), nullable=False),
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
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.ForeignKeyConstraint(
            ["membership_id"],
            ["group_members.id"],
            name="fk_group_member_permission_overrides_membership_group_members",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["permission_code"],
            ["permissions.code"],
            name="fk_group_member_permission_overrides_permission_permissions",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "membership_id",
            "permission_code",
            name="uq_group_member_permission_overrides_membership_permission",
        ),
    )
    op.create_index(
        "ix_group_member_permission_overrides_tenant_id",
        "group_member_permission_overrides",
        ["tenant_id"],
    )
    op.create_index(
        "ix_group_member_permission_overrides_membership",
        "group_member_permission_overrides",
        ["membership_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_group_member_permission_overrides_membership",
        table_name="group_member_permission_overrides",
    )
    op.drop_index(
        "ix_group_member_permission_overrides_tenant_id",
        table_name="group_member_permission_overrides",
    )
    op.drop_table("group_member_permission_overrides")

    op.drop_index("uq_group_invite_codes_active_group", table_name="group_invite_codes")
    op.drop_index("ix_group_invite_codes_tenant_status", table_name="group_invite_codes")
    op.drop_index("ix_group_invite_codes_created_by_user_id", table_name="group_invite_codes")
    op.drop_index("ix_group_invite_codes_group_id", table_name="group_invite_codes")
    op.drop_index("ix_group_invite_codes_tenant_id", table_name="group_invite_codes")
    op.drop_table("group_invite_codes")

    op.drop_index("ix_groups_created_by_user_id", table_name="groups")
    op.drop_constraint(
        "fk_groups_created_by_user_id_user_profiles",
        "groups",
        type_="foreignkey",
    )
    op.drop_column("groups", "created_by_user_id")
