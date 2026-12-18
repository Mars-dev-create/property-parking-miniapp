"""Unify group invite codes into time-limited invitations.

Revision ID: 20261020_0059
Revises: 20261019_0058
Create Date: 2026-10-20 11:10:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261020_0059"
down_revision: str | None = "20261019_0058"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "invitations",
        sa.Column("code_ciphertext", sa.Text(), nullable=True),
    )

    # 旧的成员邀请码只保存 hash，明文不可恢复；统一模型后旧码作废。
    op.execute(
        """
        UPDATE invitations
        SET status = 'revoked',
            revoked_at = now(),
            revoked_by_user_id = created_by_user_id,
            version = version + 1,
            updated_at = now()
        WHERE status = 'active'
          AND deleted_at IS NULL
        """
    )

    # 群组卡上正在展示的长期码保留码值，转成一条限时邀请码。
    # 历史撤销记录也一并迁移，避免丢失邀请码来源。
    op.execute(
        """
        INSERT INTO invitations (
            id,
            tenant_id,
            group_id,
            code_hash,
            code_ciphertext,
            default_role_id,
            created_by_user_id,
            expires_at,
            max_uses,
            used_count,
            status,
            last_used_at,
            revoked_at,
            revoked_by_user_id,
            created_at,
            updated_at,
            version,
            deleted_at
        )
        SELECT
            gen_random_uuid(),
            code.tenant_id,
            code.group_id,
            code.code_hash,
            code.code_ciphertext,
            grp.default_role_id,
            code.created_by_user_id,
            now() + (grp.invite_expires_in_hours || ' hours')::interval,
            grp.invite_max_uses,
            0,
            code.status,
            NULL,
            code.revoked_at,
            CASE WHEN code.status = 'revoked' THEN code.created_by_user_id ELSE NULL END,
            code.created_at,
            now(),
            1,
            NULL
        FROM group_invite_codes AS code
        JOIN groups AS grp
          ON grp.id = code.group_id
         AND grp.tenant_id = code.tenant_id
        """
    )

    op.create_check_constraint(
        "ck_invitations_active_ciphertext",
        "invitations",
        "status <> 'active' OR code_ciphertext IS NOT NULL",
    )
    op.create_index(
        "uq_invitations_active_group",
        "invitations",
        ["group_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active' AND deleted_at IS NULL"),
    )
    op.drop_table("group_invite_codes")


def downgrade() -> None:
    op.create_table(
        "group_invite_codes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("code_ciphertext", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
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
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint(
            "char_length(code_hash) = 64 AND code_hash ~ '^[0-9a-f]{64}$'",
            name="ck_group_invite_codes_group_invite_code_hash",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'revoked')",
            name="ck_group_invite_codes_group_invite_code_status",
        ),
        sa.CheckConstraint(
            "(status = 'revoked' AND revoked_at IS NOT NULL) "
            "OR (status = 'active' AND revoked_at IS NULL)",
            name="ck_group_invite_codes_group_invite_code_revocation",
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
    op.create_index(
        "ix_group_invite_codes_tenant_id",
        "group_invite_codes",
        ["tenant_id"],
    )
    op.create_index(
        "ix_group_invite_codes_group_id",
        "group_invite_codes",
        ["group_id"],
    )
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

    op.execute(
        """
        INSERT INTO group_invite_codes (
            id,
            tenant_id,
            group_id,
            code_hash,
            code_ciphertext,
            status,
            created_by_user_id,
            revoked_at,
            created_at,
            updated_at,
            version
        )
        SELECT
            gen_random_uuid(),
            invitation.tenant_id,
            invitation.group_id,
            invitation.code_hash,
            invitation.code_ciphertext,
            invitation.status,
            invitation.created_by_user_id,
            invitation.revoked_at,
            invitation.created_at,
            invitation.updated_at,
            invitation.version
        FROM invitations AS invitation
        WHERE invitation.code_ciphertext IS NOT NULL
          AND invitation.status IN ('active', 'revoked')
          AND invitation.deleted_at IS NULL
          AND NOT EXISTS (
              SELECT 1
              FROM group_invite_codes AS existing
              WHERE existing.group_id = invitation.group_id
                AND existing.status = 'active'
                AND invitation.status = 'active'
          )
        ON CONFLICT (code_hash) DO NOTHING
        """
    )

    op.drop_index("uq_invitations_active_group", table_name="invitations")
    op.drop_constraint(
        "ck_invitations_active_ciphertext",
        "invitations",
        type_="check",
    )
    op.drop_column("invitations", "code_ciphertext")
