from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    SoftDeleteMixin,
    TenantScopedMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    VersionedMixin,
)


class Invitation(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "invitations"
    __table_args__ = (
        UniqueConstraint("code_hash", name="uq_invitations_code_hash"),
        CheckConstraint(
            "char_length(code_hash) = 64 AND code_hash ~ '^[0-9a-f]{64}$'",
            name="invitation_code_hash",
        ),
        CheckConstraint(
            "status IN ('active', 'consumed', 'expired', 'revoked')",
            name="invitation_status",
        ),
        CheckConstraint("max_uses BETWEEN 1 AND 20", name="invitation_max_uses"),
        CheckConstraint(
            "used_count BETWEEN 0 AND max_uses",
            name="invitation_used_count",
        ),
        CheckConstraint("expires_at > created_at", name="invitation_expiry"),
        CheckConstraint(
            "(status = 'active' AND used_count < max_uses) "
            "OR (status = 'consumed' AND used_count = max_uses) "
            "OR status IN ('expired', 'revoked')",
            name="invitation_status_usage",
        ),
        CheckConstraint(
            "(status = 'revoked' AND revoked_at IS NOT NULL "
            "AND revoked_by_user_id IS NOT NULL) "
            "OR (status <> 'revoked' AND revoked_at IS NULL "
            "AND revoked_by_user_id IS NULL)",
            name="invitation_revocation",
        ),
        CheckConstraint(
            "status <> 'active' OR code_ciphertext IS NOT NULL",
            name="active_ciphertext",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "group_id"],
            ["groups.tenant_id", "groups.id"],
            name="fk_invitations_tenant_group_groups",
            ondelete="CASCADE",
        ),
        Index("ix_invitations_tenant_status", "tenant_id", "status"),
        Index("ix_invitations_group_status", "group_id", "status"),
        Index("ix_invitations_expires_at", "expires_at"),
        Index(
            "uq_invitations_active_group",
            "group_id",
            unique=True,
            postgresql_where=text("status = 'active' AND deleted_at IS NULL"),
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    group_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    code_ciphertext: Mapped[str | None] = mapped_column(Text)
    default_role_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("roles.id", name="fk_invitations_default_role_id_roles"),
        nullable=False,
        index=True,
    )
    created_by_user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("user_profiles.id", name="fk_invitations_created_by_user_id_user_profiles"),
        nullable=False,
        index=True,
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    max_uses: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("20"))
    used_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("user_profiles.id", name="fk_invitations_revoked_by_user_id_user_profiles"),
    )
