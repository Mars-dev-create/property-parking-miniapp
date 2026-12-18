"""Add governed invitation persistence.

Revision ID: 20260806_0003
Revises: 20260806_0002
Create Date: 2026-08-06
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260806_0003"
down_revision: str | None = "20260806_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def lifecycle_columns() -> list[sa.Column]:
    return [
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
    ]


def upgrade() -> None:
    op.create_table(
        "invitations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("default_role_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("max_uses", sa.Integer(), server_default="20", nullable=False),
        sa.Column("used_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", sa.Uuid(), nullable=True),
        *lifecycle_columns(),
        sa.CheckConstraint(
            "status IN ('active', 'consumed', 'expired', 'revoked')",
            name="ck_invitations_invitation_status",
        ),
        sa.CheckConstraint(
            "char_length(code_hash) = 64 AND code_hash ~ '^[0-9a-f]{64}$'",
            name="ck_invitations_invitation_code_hash",
        ),
        sa.CheckConstraint(
            "max_uses BETWEEN 1 AND 20",
            name="ck_invitations_invitation_max_uses",
        ),
        sa.CheckConstraint(
            "used_count BETWEEN 0 AND max_uses",
            name="ck_invitations_invitation_used_count",
        ),
        sa.CheckConstraint(
            "expires_at > created_at",
            name="ck_invitations_invitation_expiry",
        ),
        sa.CheckConstraint(
            "(status = 'active' AND used_count < max_uses) "
            "OR (status = 'consumed' AND used_count = max_uses) "
            "OR status IN ('expired', 'revoked')",
            name="ck_invitations_invitation_status_usage",
        ),
        sa.CheckConstraint(
            "(status = 'revoked' AND revoked_at IS NOT NULL "
            "AND revoked_by_user_id IS NOT NULL) "
            "OR (status <> 'revoked' AND revoked_at IS NULL "
            "AND revoked_by_user_id IS NULL)",
            name="ck_invitations_invitation_revocation",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["user_profiles.id"],
            name="fk_invitations_created_by_user_id_user_profiles",
        ),
        sa.ForeignKeyConstraint(
            ["default_role_id"],
            ["roles.id"],
            name="fk_invitations_default_role_id_roles",
        ),
        sa.ForeignKeyConstraint(
            ["revoked_by_user_id"],
            ["user_profiles.id"],
            name="fk_invitations_revoked_by_user_id_user_profiles",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "group_id"],
            ["groups.tenant_id", "groups.id"],
            name="fk_invitations_tenant_group_groups",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_invitations"),
        sa.UniqueConstraint("code_hash", name="uq_invitations_code_hash"),
    )
    op.create_index("ix_invitations_tenant_id", "invitations", ["tenant_id"])
    op.create_index("ix_invitations_group_id", "invitations", ["group_id"])
    op.create_index("ix_invitations_default_role_id", "invitations", ["default_role_id"])
    op.create_index(
        "ix_invitations_created_by_user_id",
        "invitations",
        ["created_by_user_id"],
    )
    op.create_index(
        "ix_invitations_tenant_status",
        "invitations",
        ["tenant_id", "status"],
    )
    op.create_index(
        "ix_invitations_group_status",
        "invitations",
        ["group_id", "status"],
    )
    op.create_index("ix_invitations_expires_at", "invitations", ["expires_at"])

    op.execute(
        """
        CREATE FUNCTION enforce_invitation_role_tenant()
        RETURNS trigger AS $$
        DECLARE role_tenant uuid;
        BEGIN
            SELECT tenant_id INTO role_tenant
            FROM roles
            WHERE id = NEW.default_role_id AND deleted_at IS NULL;

            IF NOT FOUND THEN
                RAISE EXCEPTION 'invitation role is missing or deleted';
            END IF;

            IF role_tenant IS NOT NULL AND role_tenant IS DISTINCT FROM NEW.tenant_id THEN
                RAISE EXCEPTION 'invitation role tenant does not match invitation tenant';
            END IF;

            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_invitations_role_tenant
        BEFORE INSERT OR UPDATE OF tenant_id, default_role_id ON invitations
        FOR EACH ROW EXECUTE FUNCTION enforce_invitation_role_tenant()
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_invitations_role_tenant ON invitations")
    op.execute("DROP FUNCTION IF EXISTS enforce_invitation_role_tenant()")
    op.drop_table("invitations")
