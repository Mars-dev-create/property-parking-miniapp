from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, validates

from app.core.business_clock import validate_business_timezone
from app.models.base import (
    Base,
    SoftDeleteMixin,
    TenantScopedMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    VersionedMixin,
)


class UserProfile(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "user_profiles"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'disabled', 'deleted')",
            name="user_profile_status",
        ),
        CheckConstraint(
            "default_community_id IS NULL OR default_tenant_id IS NOT NULL",
            name="user_profile_default_scope",
        ),
        ForeignKeyConstraint(
            ["default_tenant_id", "default_community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_user_profiles_default_scope_communities",
            use_alter=True,
        ),
    )

    wechat_openid_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    wechat_openid_ciphertext: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    wechat_unionid_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    wechat_unionid_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    nickname: Mapped[str | None] = mapped_column(String(80))
    avatar_file_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey(
            "files.id",
            name="fk_user_profiles_avatar_file_id_files",
            ondelete="SET NULL",
            use_alter=True,
        ),
    )
    city_code: Mapped[str | None] = mapped_column(String(20))
    default_tenant_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey(
            "tenants.id",
            name="fk_user_profiles_default_tenant_id_tenants",
            use_alter=True,
        ),
    )
    default_community_id: Mapped[UUID | None] = mapped_column(Uuid)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )


class Tenant(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "tenants"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'suspended', 'closed')",
            name="tenant_status",
        ),
    )

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    owner_user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("user_profiles.id", name="fk_tenants_owner_user_id_user_profiles"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )
    settings_json: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )


class Community(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "communities"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_communities_tenant_id_id"),
        CheckConstraint(
            "status IN ('active', 'inactive', 'archived')",
            name="community_status",
        ),
        Index(
            "uq_communities_tenant_name_active",
            "tenant_id",
            "name",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_communities_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    city_code: Mapped[str | None] = mapped_column(String(20))
    address_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )
    timezone: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        server_default=text("'Asia/Shanghai'"),
    )

    @validates("timezone")
    def validate_timezone(self, _key: str, value: str) -> str:
        return validate_business_timezone(value)


class Role(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "roles"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_roles_tenant_id_id"),
        CheckConstraint(
            "(is_system AND tenant_id IS NULL) OR (NOT is_system AND tenant_id IS NOT NULL)",
            name="role_system_scope",
        ),
        Index(
            "uq_roles_system_code_active",
            "code",
            unique=True,
            postgresql_where=text("tenant_id IS NULL AND deleted_at IS NULL"),
        ),
        Index(
            "uq_roles_tenant_code_active",
            "tenant_id",
            "code",
            unique=True,
            postgresql_where=text("tenant_id IS NOT NULL AND deleted_at IS NULL"),
        ),
        Index(
            "uq_roles_tenant_name_active",
            "tenant_id",
            "name",
            unique=True,
            postgresql_where=text("tenant_id IS NOT NULL AND deleted_at IS NULL"),
        ),
    )

    tenant_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_roles_tenant_id_tenants"),
        index=True,
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    is_system: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )


class Permission(TimestampMixin, Base):
    __tablename__ = "permissions"
    __table_args__ = (
        CheckConstraint(
            "risk_level IN ('low', 'medium', 'high')",
            name="permission_risk_level",
        ),
    )

    code: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(20), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)


class RolePermission(TimestampMixin, Base):
    __tablename__ = "role_permissions"

    role_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("roles.id", name="fk_role_permissions_role_id_roles", ondelete="CASCADE"),
        primary_key=True,
    )
    permission_code: Mapped[str] = mapped_column(
        String(64),
        ForeignKey(
            "permissions.code",
            name="fk_role_permissions_permission_code_permissions",
            ondelete="CASCADE",
        ),
        primary_key=True,
    )
    allowed: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )


class Group(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "groups"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_groups_tenant_id_id"),
        CheckConstraint(
            "status IN ('active', 'inactive', 'archived')",
            name="group_status",
        ),
        CheckConstraint(
            "invite_expires_in_hours BETWEEN 1 AND 168",
            name="group_invite_expiry",
        ),
        CheckConstraint(
            "invite_max_uses BETWEEN 1 AND 20",
            name="group_invite_max_uses",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "primary_community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_groups_primary_scope_communities",
        ),
        Index(
            "uq_groups_tenant_name_active",
            "tenant_id",
            "name",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_groups_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    primary_community_id: Mapped[UUID | None] = mapped_column(Uuid)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey(
            "user_profiles.id",
            name="fk_groups_created_by_user_id_user_profiles",
            ondelete="SET NULL",
        ),
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )
    settings_json: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    default_role_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("roles.id", name="fk_groups_default_role_id_roles"),
        nullable=False,
        server_default=text("'ef439689-460c-5374-afe9-9e1fecba8ba2'::uuid"),
        index=True,
    )
    invite_expires_in_hours: Mapped[int] = mapped_column(
        nullable=False,
        server_default=text("24"),
    )
    invite_max_uses: Mapped[int] = mapped_column(
        nullable=False,
        server_default=text("20"),
    )


class GroupResourceScope(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    Base,
):
    __tablename__ = "group_resource_scopes"
    __table_args__ = (
        CheckConstraint(
            "resource_type IN ('community', 'building', 'shop', 'parking_ledger')",
            name="group_resource_scope_type",
        ),
        CheckConstraint(
            "(resource_type = 'community' AND building_id IS NULL AND shop_id IS NULL "
            "AND parking_ledger_id IS NULL) OR "
            "(resource_type = 'building' AND building_id IS NOT NULL AND shop_id IS NULL "
            "AND parking_ledger_id IS NULL) OR "
            "(resource_type = 'shop' AND building_id IS NULL AND shop_id IS NOT NULL "
            "AND parking_ledger_id IS NULL) OR "
            "(resource_type = 'parking_ledger' AND building_id IS NULL AND shop_id IS NULL "
            "AND parking_ledger_id IS NOT NULL)",
            name="group_resource_scope_target",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "group_id"],
            ["groups.tenant_id", "groups.id"],
            name="fk_group_resource_scopes_tenant_group_groups",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_group_resource_scopes_scope_communities",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "building_id"],
            ["buildings.tenant_id", "buildings.community_id", "buildings.id"],
            name="fk_group_resource_scopes_scope_buildings",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "shop_id"],
            ["shops.tenant_id", "shops.community_id", "shops.id"],
            name="fk_group_resource_scopes_scope_shops",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "parking_ledger_id"],
            [
                "parking_ledgers.tenant_id",
                "parking_ledgers.community_id",
                "parking_ledgers.id",
            ],
            name="fk_group_resource_scopes_scope_parking_ledgers",
            ondelete="CASCADE",
        ),
        Index(
            "uq_group_resource_scopes_community",
            "group_id",
            "community_id",
            unique=True,
            postgresql_where=text("resource_type = 'community'"),
        ),
        Index(
            "uq_group_resource_scopes_building",
            "group_id",
            "building_id",
            unique=True,
            postgresql_where=text("resource_type = 'building'"),
        ),
        Index(
            "uq_group_resource_scopes_shop",
            "group_id",
            "shop_id",
            unique=True,
            postgresql_where=text("resource_type = 'shop'"),
        ),
        Index(
            "uq_group_resource_scopes_parking_ledger",
            "group_id",
            "parking_ledger_id",
            unique=True,
            postgresql_where=text("resource_type = 'parking_ledger'"),
        ),
        Index(
            "ix_group_resource_scopes_group_community",
            "group_id",
            "community_id",
        ),
        Index(
            "ix_group_resource_scopes_scope_group_community",
            "tenant_id",
            "community_id",
            "group_id",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    group_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(24), nullable=False)
    building_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    shop_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    parking_ledger_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)


class GroupMember(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "group_members"
    __table_args__ = (
        CheckConstraint(
            "data_scope_type IN "
            "('TENANT_ALL', 'COMMUNITY_SET', 'BUILDING_SET', 'TEAM_SET', 'SELF')",
            name="group_member_data_scope_type",
        ),
        CheckConstraint(
            "status IN ('active', 'suspended', 'removed')",
            name="group_member_status",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "group_id"],
            ["groups.tenant_id", "groups.id"],
            name="fk_group_members_tenant_group_groups",
            ondelete="CASCADE",
        ),
        Index(
            "uq_group_members_group_user_active",
            "group_id",
            "user_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL AND status <> 'removed'"),
        ),
        Index(
            "ix_group_members_scope_user_status",
            "tenant_id",
            "user_id",
            "status",
            "deleted_at",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    group_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("user_profiles.id", name="fk_group_members_user_id_user_profiles"),
        nullable=False,
        index=True,
    )
    role_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("roles.id", name="fk_group_members_role_id_roles"),
        nullable=False,
        index=True,
    )
    data_scope_type: Mapped[str] = mapped_column(String(32), nullable=False)
    data_scope_json: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # 群内昵称只在当前群生效；备注是本人对这个群的私有标记，仅自己可见。
    nickname: Mapped[str | None] = mapped_column(String(40))
    remark: Mapped[str | None] = mapped_column(String(40))


class GroupMemberPermissionOverride(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    Base,
):
    """成员级权限覆盖：allowed=false 表示在角色权限基础上显式拒绝。"""

    __tablename__ = "group_member_permission_overrides"
    __table_args__ = (
        UniqueConstraint(
            "membership_id",
            "permission_code",
            name="uq_group_member_permission_overrides_membership_permission",
        ),
        ForeignKeyConstraint(
            ["membership_id"],
            ["group_members.id"],
            name="fk_group_member_permission_overrides_membership_group_members",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["permission_code"],
            ["permissions.code"],
            name="fk_group_member_permission_overrides_permission_permissions",
            ondelete="CASCADE",
        ),
        Index(
            "ix_group_member_permission_overrides_membership",
            "membership_id",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    membership_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    permission_code: Mapped[str] = mapped_column(String(64), nullable=False)
    allowed: Mapped[bool] = mapped_column(Boolean, nullable=False)


class UserSubjectBinding(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "user_subject_bindings"
    __table_args__ = (
        CheckConstraint(
            "source IN ('invitation', 'self_claim', 'admin')",
            name="user_subject_binding_source",
        ),
        CheckConstraint(
            "status IN ('active', 'inactive')",
            name="user_subject_binding_status",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "subject_id"],
            ["subjects.tenant_id", "subjects.id"],
            name="fk_user_subject_bindings_tenant_subject_subjects",
            ondelete="RESTRICT",
        ),
        Index(
            "uq_user_subject_bindings_tenant_user_active",
            "tenant_id",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'active' AND deleted_at IS NULL"),
        ),
        Index(
            "uq_user_subject_bindings_tenant_subject_active",
            "tenant_id",
            "subject_id",
            unique=True,
            postgresql_where=text("status = 'active' AND deleted_at IS NULL"),
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "user_profiles.id",
            name="fk_user_subject_bindings_user_id_user_profiles",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )
    subject_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    reviewed_by_member_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "group_members.id",
            name="fk_user_subject_bindings_reviewed_by_member_id_group_members",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )


class Session(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    VersionedMixin,
    Base,
):
    __tablename__ = "sessions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'revoked', 'expired')",
            name="session_status",
        ),
        CheckConstraint(
            "community_id IS NULL OR tenant_id IS NOT NULL",
            name="session_scope",
        ),
        CheckConstraint("expires_at > issued_at", name="session_access_expiry"),
        CheckConstraint(
            "refresh_expires_at > expires_at",
            name="session_refresh_expiry",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_sessions_scope_communities",
        ),
        Index("ix_sessions_user_status", "user_id", "status"),
        Index("ix_sessions_refresh_expires_at", "refresh_expires_at"),
    )

    user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("user_profiles.id", name="fk_sessions_user_id_user_profiles"),
        nullable=False,
        index=True,
    )
    tenant_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_sessions_tenant_id_tenants"),
        index=True,
    )
    community_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    access_token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    refresh_token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    refresh_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user_agent_hash: Mapped[str | None] = mapped_column(String(64))
    ip_address_hash: Mapped[str | None] = mapped_column(String(64))


class PrivacyConsent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "privacy_consents"
    __table_args__ = (
        CheckConstraint("agreed", name="privacy_consent_agreed"),
        Index(
            "uq_privacy_consents_user_versions_active",
            "user_id",
            "privacy_policy_version",
            "service_terms_version",
            unique=True,
            postgresql_where=text("withdrawn_at IS NULL"),
        ),
    )

    user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("user_profiles.id", name="fk_privacy_consents_user_id_user_profiles"),
        nullable=False,
        index=True,
    )
    privacy_policy_version: Mapped[str] = mapped_column(String(32), nullable=False)
    service_terms_version: Mapped[str] = mapped_column(String(32), nullable=False)
    agreed: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("true"),
    )
    consented_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        server_default=text("'wechat_miniapp'"),
    )
    request_id: Mapped[str] = mapped_column(String(128), nullable=False)
    document_digest: Mapped[str | None] = mapped_column(String(64))
