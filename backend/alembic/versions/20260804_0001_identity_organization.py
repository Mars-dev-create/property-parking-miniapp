"""Create identity and organization schema.

Revision ID: 20260804_0001
Revises:
Create Date: 2026-08-04
"""

from collections.abc import Sequence
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op
from app.domains.authorization_matrix import (
    PERMISSION_DEFINITIONS,
    SYSTEM_ROLE_ALLOWED_PERMISSIONS,
    SYSTEM_ROLE_NAMES,
)

revision: str = "20260804_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SYSTEM_ROLE_IDS = {
    "OWNER": UUID("e25d4021-8299-54ca-840a-1d65f1394be6"),
    "GENERAL_MANAGER": UUID("3722d79d-2b93-5ebb-aacc-b4f4f02b8f03"),
    "MANAGER": UUID("23e39254-a9cc-5c6a-85a5-ec8cb3f28839"),
    "CLERK": UUID("30382a11-d4f3-5527-bded-43f615a3cd29"),
    "ACCOUNTANT": UUID("64d99d3c-5011-5225-bee5-13c87a29ac09"),
    "SECURITY_CLEANER": UUID("ef439689-460c-5374-afe9-9e1fecba8ba2"),
    "UTILITY_WORKER": UUID("cb269979-a3e9-5d05-99ff-4a8fd709c8ee"),
    "RESIDENT": UUID("21329be3-d3ba-5197-8ac9-59ba6d8062b5"),
}

PERMISSIONS = [(item.code, item.name, item.risk_level) for item in PERMISSION_DEFINITIONS]
SYSTEM_ROLES = list(SYSTEM_ROLE_NAMES.items())
ALLOWED_PERMISSIONS = SYSTEM_ROLE_ALLOWED_PERMISSIONS


def lifecycle_columns(*, versioned: bool = True, soft_delete: bool = True) -> list[sa.Column]:
    columns = [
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
    ]
    if versioned:
        columns.append(sa.Column("version", sa.Integer(), server_default="1", nullable=False))
    if soft_delete:
        columns.append(sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    return columns


def upgrade() -> None:
    op.create_table(
        "user_profiles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("wechat_openid_hash", sa.String(length=64), nullable=False),
        sa.Column("wechat_openid_ciphertext", sa.LargeBinary(), nullable=False),
        sa.Column("wechat_unionid_hash", sa.String(length=64), nullable=True),
        sa.Column("wechat_unionid_ciphertext", sa.LargeBinary(), nullable=True),
        sa.Column("nickname", sa.String(length=80), nullable=True),
        sa.Column("avatar_file_id", sa.Uuid(), nullable=True),
        sa.Column("city_code", sa.String(length=20), nullable=True),
        sa.Column("default_tenant_id", sa.Uuid(), nullable=True),
        sa.Column("default_community_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        *lifecycle_columns(),
        sa.CheckConstraint(
            "status IN ('active', 'disabled', 'deleted')",
            name="ck_user_profiles_user_profile_status",
        ),
        sa.CheckConstraint(
            "default_community_id IS NULL OR default_tenant_id IS NOT NULL",
            name="ck_user_profiles_user_profile_default_scope",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_user_profiles"),
        sa.UniqueConstraint(
            "wechat_openid_hash",
            name="uq_user_profiles_wechat_openid_hash",
        ),
        sa.UniqueConstraint(
            "wechat_unionid_hash",
            name="uq_user_profiles_wechat_unionid_hash",
        ),
    )

    op.create_table(
        "tenants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        sa.Column(
            "settings_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        *lifecycle_columns(),
        sa.CheckConstraint(
            "status IN ('active', 'suspended', 'closed')",
            name="ck_tenants_tenant_status",
        ),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["user_profiles.id"],
            name="fk_tenants_owner_user_id_user_profiles",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_tenants"),
    )
    op.create_index("ix_tenants_owner_user_id", "tenants", ["owner_user_id"])

    op.create_table(
        "communities",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("city_code", sa.String(length=20), nullable=True),
        sa.Column("address_ciphertext", sa.LargeBinary(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        sa.Column(
            "timezone",
            sa.String(length=64),
            server_default="Asia/Shanghai",
            nullable=False,
        ),
        *lifecycle_columns(),
        sa.CheckConstraint(
            "status IN ('active', 'inactive', 'archived')",
            name="ck_communities_community_status",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_communities_tenant_id_tenants",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_communities"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_communities_tenant_id_id"),
    )
    op.create_index("ix_communities_tenant_id", "communities", ["tenant_id"])
    op.create_index(
        "uq_communities_tenant_name_active",
        "communities",
        ["tenant_id", "name"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "roles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=True),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("is_system", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        *lifecycle_columns(),
        sa.CheckConstraint(
            "(is_system AND tenant_id IS NULL) OR (NOT is_system AND tenant_id IS NOT NULL)",
            name="ck_roles_role_system_scope",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_roles_tenant_id_tenants",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_roles"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_roles_tenant_id_id"),
    )
    op.create_index("ix_roles_tenant_id", "roles", ["tenant_id"])
    op.create_index(
        "uq_roles_system_code_active",
        "roles",
        ["code"],
        unique=True,
        postgresql_where=sa.text("tenant_id IS NULL AND deleted_at IS NULL"),
    )
    op.create_index(
        "uq_roles_tenant_code_active",
        "roles",
        ["tenant_id", "code"],
        unique=True,
        postgresql_where=sa.text("tenant_id IS NOT NULL AND deleted_at IS NULL"),
    )

    op.create_table(
        "permissions",
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("risk_level", sa.String(length=20), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        *lifecycle_columns(versioned=False, soft_delete=False),
        sa.CheckConstraint(
            "risk_level IN ('low', 'medium', 'high')",
            name="ck_permissions_permission_risk_level",
        ),
        sa.PrimaryKeyConstraint("code", name="pk_permissions"),
    )

    op.create_table(
        "role_permissions",
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("permission_code", sa.String(length=64), nullable=False),
        sa.Column("allowed", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        *lifecycle_columns(versioned=False, soft_delete=False),
        sa.ForeignKeyConstraint(
            ["permission_code"],
            ["permissions.code"],
            name="fk_role_permissions_permission_code_permissions",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["roles.id"],
            name="fk_role_permissions_role_id_roles",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "role_id",
            "permission_code",
            name="pk_role_permissions",
        ),
    )

    op.create_table(
        "groups",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("primary_community_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        sa.Column(
            "settings_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        *lifecycle_columns(),
        sa.CheckConstraint(
            "status IN ('active', 'inactive', 'archived')",
            name="ck_groups_group_status",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_groups_tenant_id_tenants",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "primary_community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_groups_primary_scope_communities",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_groups"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_groups_tenant_id_id"),
    )
    op.create_index("ix_groups_tenant_id", "groups", ["tenant_id"])
    op.create_index(
        "uq_groups_tenant_name_active",
        "groups",
        ["tenant_id", "name"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "group_members",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role_id", sa.Uuid(), nullable=False),
        sa.Column("data_scope_type", sa.String(length=32), nullable=False),
        sa.Column(
            "data_scope_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        sa.Column(
            "joined_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("left_at", sa.DateTime(timezone=True), nullable=True),
        *lifecycle_columns(),
        sa.CheckConstraint(
            "data_scope_type IN "
            "('TENANT_ALL', 'COMMUNITY_SET', 'BUILDING_SET', 'TEAM_SET', 'SELF')",
            name="ck_group_members_group_member_data_scope_type",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'suspended', 'removed')",
            name="ck_group_members_group_member_status",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "group_id"],
            ["groups.tenant_id", "groups.id"],
            name="fk_group_members_tenant_group_groups",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["roles.id"],
            name="fk_group_members_role_id_roles",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user_profiles.id"],
            name="fk_group_members_user_id_user_profiles",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_group_members"),
    )
    op.create_index("ix_group_members_tenant_id", "group_members", ["tenant_id"])
    op.create_index("ix_group_members_group_id", "group_members", ["group_id"])
    op.create_index("ix_group_members_user_id", "group_members", ["user_id"])
    op.create_index("ix_group_members_role_id", "group_members", ["role_id"])
    op.create_index(
        "uq_group_members_group_user_active",
        "group_members",
        ["group_id", "user_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL AND status <> 'removed'"),
    )

    op.create_table(
        "sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=True),
        sa.Column("community_id", sa.Uuid(), nullable=True),
        sa.Column("access_token_hash", sa.String(length=64), nullable=False),
        sa.Column("refresh_token_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        sa.Column(
            "issued_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("refresh_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("user_agent_hash", sa.String(length=64), nullable=True),
        sa.Column("ip_address_hash", sa.String(length=64), nullable=True),
        *lifecycle_columns(soft_delete=False),
        sa.CheckConstraint(
            "status IN ('active', 'revoked', 'expired')",
            name="ck_sessions_session_status",
        ),
        sa.CheckConstraint(
            "community_id IS NULL OR tenant_id IS NOT NULL",
            name="ck_sessions_session_scope",
        ),
        sa.CheckConstraint("expires_at > issued_at", name="ck_sessions_session_access_expiry"),
        sa.CheckConstraint(
            "refresh_expires_at > expires_at",
            name="ck_sessions_session_refresh_expiry",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_sessions_tenant_id_tenants",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_sessions_scope_communities",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user_profiles.id"],
            name="fk_sessions_user_id_user_profiles",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_sessions"),
        sa.UniqueConstraint("access_token_hash", name="uq_sessions_access_token_hash"),
        sa.UniqueConstraint("refresh_token_hash", name="uq_sessions_refresh_token_hash"),
    )
    op.create_index("ix_sessions_user_id", "sessions", ["user_id"])
    op.create_index("ix_sessions_tenant_id", "sessions", ["tenant_id"])
    op.create_index("ix_sessions_community_id", "sessions", ["community_id"])
    op.create_index("ix_sessions_user_status", "sessions", ["user_id", "status"])
    op.create_index("ix_sessions_refresh_expires_at", "sessions", ["refresh_expires_at"])

    op.create_table(
        "privacy_consents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("privacy_policy_version", sa.String(length=32), nullable=False),
        sa.Column("service_terms_version", sa.String(length=32), nullable=False),
        sa.Column("agreed", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("consented_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "source",
            sa.String(length=32),
            server_default="wechat_miniapp",
            nullable=False,
        ),
        sa.Column("request_id", sa.String(length=128), nullable=False),
        sa.Column("document_digest", sa.String(length=64), nullable=True),
        *lifecycle_columns(versioned=False, soft_delete=False),
        sa.CheckConstraint("agreed", name="ck_privacy_consents_privacy_consent_agreed"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user_profiles.id"],
            name="fk_privacy_consents_user_id_user_profiles",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_privacy_consents"),
    )
    op.create_index("ix_privacy_consents_user_id", "privacy_consents", ["user_id"])
    op.create_index(
        "uq_privacy_consents_user_versions_active",
        "privacy_consents",
        ["user_id", "privacy_policy_version", "service_terms_version"],
        unique=True,
        postgresql_where=sa.text("withdrawn_at IS NULL"),
    )

    op.create_foreign_key(
        "fk_user_profiles_default_tenant_id_tenants",
        "user_profiles",
        "tenants",
        ["default_tenant_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_user_profiles_default_scope_communities",
        "user_profiles",
        "communities",
        ["default_tenant_id", "default_community_id"],
        ["tenant_id", "id"],
    )

    op.execute(
        """
        CREATE FUNCTION enforce_group_member_role_tenant()
        RETURNS trigger AS $$
        DECLARE role_tenant uuid;
        BEGIN
            SELECT tenant_id INTO role_tenant
            FROM roles
            WHERE id = NEW.role_id AND deleted_at IS NULL;

            IF NOT FOUND THEN
                RAISE EXCEPTION 'role is missing or deleted';
            END IF;

            IF role_tenant IS NOT NULL AND role_tenant IS DISTINCT FROM NEW.tenant_id THEN
                RAISE EXCEPTION 'role tenant does not match group member tenant';
            END IF;

            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_group_members_role_tenant
        BEFORE INSERT OR UPDATE OF tenant_id, role_id ON group_members
        FOR EACH ROW EXECUTE FUNCTION enforce_group_member_role_tenant()
        """
    )
    op.execute(
        """
        CREATE FUNCTION prevent_role_tenant_change()
        RETURNS trigger AS $$
        BEGIN
            IF NEW.tenant_id IS DISTINCT FROM OLD.tenant_id THEN
                RAISE EXCEPTION 'role tenant is immutable';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_roles_tenant_immutable
        BEFORE UPDATE OF tenant_id ON roles
        FOR EACH ROW EXECUTE FUNCTION prevent_role_tenant_change()
        """
    )

    permissions_table = sa.table(
        "permissions",
        sa.column("code", sa.String),
        sa.column("name", sa.String),
        sa.column("risk_level", sa.String),
    )
    op.bulk_insert(
        permissions_table,
        [
            {"code": code, "name": name, "risk_level": risk_level}
            for code, name, risk_level in PERMISSIONS
        ],
    )

    roles_table = sa.table(
        "roles",
        sa.column("id", sa.Uuid),
        sa.column("tenant_id", sa.Uuid),
        sa.column("code", sa.String),
        sa.column("name", sa.String),
        sa.column("is_system", sa.Boolean),
    )
    op.bulk_insert(
        roles_table,
        [
            {
                "id": SYSTEM_ROLE_IDS[code],
                "tenant_id": None,
                "code": code,
                "name": name,
                "is_system": True,
            }
            for code, name in SYSTEM_ROLES
        ],
    )

    role_permissions_table = sa.table(
        "role_permissions",
        sa.column("role_id", sa.Uuid),
        sa.column("permission_code", sa.String),
        sa.column("allowed", sa.Boolean),
    )
    op.bulk_insert(
        role_permissions_table,
        [
            {
                "role_id": SYSTEM_ROLE_IDS[role_code],
                "permission_code": permission_code,
                "allowed": permission_code in ALLOWED_PERMISSIONS[role_code],
            }
            for role_code, _ in SYSTEM_ROLES
            for permission_code, _, _ in PERMISSIONS
        ],
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_roles_tenant_immutable ON roles")
    op.execute("DROP FUNCTION IF EXISTS prevent_role_tenant_change()")
    op.execute("DROP TRIGGER IF EXISTS trg_group_members_role_tenant ON group_members")
    op.execute("DROP FUNCTION IF EXISTS enforce_group_member_role_tenant()")
    op.drop_constraint(
        "fk_user_profiles_default_scope_communities",
        "user_profiles",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_user_profiles_default_tenant_id_tenants",
        "user_profiles",
        type_="foreignkey",
    )
    op.drop_table("privacy_consents")
    op.drop_table("sessions")
    op.drop_table("group_members")
    op.drop_table("groups")
    op.drop_table("role_permissions")
    op.drop_table("permissions")
    op.drop_table("roles")
    op.drop_table("communities")
    op.drop_table("tenants")
    op.drop_table("user_profiles")
