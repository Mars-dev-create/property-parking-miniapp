from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    TenantScopedMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    VersionedMixin,
)


class StoredFile(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    Base,
):
    __tablename__ = "files"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_files_scope_id",
        ),
        UniqueConstraint("object_key", name="uq_files_object_key"),
        CheckConstraint(
            "purpose IN "
            "('shop_image', 'payment_proof', 'avatar', 'community_logo', 'asset_document', "
            "'chat_image')",
            name="file_purpose",
        ),
        CheckConstraint(
            "content_type IN ('image/jpeg', 'image/png', 'application/pdf')",
            name="file_content_type",
        ),
        CheckConstraint("size_bytes BETWEEN 1 AND 10485760", name="file_size"),
        CheckConstraint(
            "char_length(sha256) = 64 AND sha256 ~ '^[0-9a-f]{64}$'",
            name="file_sha256",
        ),
        CheckConstraint(
            "scan_status IN ('clean', 'rejected')",
            name="file_scan_status",
        ),
        CheckConstraint("status IN ('active', 'deleted')", name="file_status"),
        ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_files_scope_communities",
            ondelete="RESTRICT",
        ),
        Index("ix_files_scope_created", "tenant_id", "community_id", "created_at"),
        Index("ix_files_expiration", "status", "expires_at"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_files_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    object_key: Mapped[str] = mapped_column(String(240), nullable=False)
    original_name: Mapped[str] = mapped_column(String(200), nullable=False)
    purpose: Mapped[str] = mapped_column(String(32), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    scan_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'clean'"),
    )
    uploaded_by_member_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "group_members.id",
            name="fk_files_uploaded_by_member_id_group_members",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )


class FileBinding(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    Base,
):
    __tablename__ = "file_bindings"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_file_bindings_scope_id",
        ),
        CheckConstraint(
            "resource_type IN "
            "('shop', 'payment', 'utility_record', 'profile', 'community', 'vehicle', 'parking')",
            name="file_binding_resource_type",
        ),
        CheckConstraint(
            "binding_type IN "
            "('shop_image', 'payment_proof', 'avatar', 'community_logo', 'asset_document')",
            name="file_binding_type",
        ),
        CheckConstraint("sort_order BETWEEN 0 AND 999", name="file_binding_sort_order"),
        CheckConstraint(
            "status IN ('active', 'inactive')",
            name="file_binding_status",
        ),
        CheckConstraint(
            "(status = 'active' AND ended_at IS NULL AND ended_reason IS NULL) OR "
            "(status = 'inactive' AND ended_at IS NOT NULL "
            "AND char_length(ended_reason) BETWEEN 2 AND 500)",
            name="file_binding_end_state",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "file_id"],
            ["files.tenant_id", "files.community_id", "files.id"],
            name="fk_file_bindings_scope_file_files",
            ondelete="RESTRICT",
        ),
        Index("ix_file_bindings_resource", "resource_type", "resource_id", "status"),
        Index("ix_file_bindings_file_status", "file_id", "status"),
        Index(
            "uq_file_bindings_one_active_binding",
            "file_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    file_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(24), nullable=False)
    resource_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    binding_type: Mapped[str] = mapped_column(String(32), nullable=False)
    sort_order: Mapped[int] = mapped_column(nullable=False, server_default=text("0"))
    bound_by_member_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "group_members.id",
            name="fk_file_bindings_bound_by_member_id_group_members",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_reason: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )
