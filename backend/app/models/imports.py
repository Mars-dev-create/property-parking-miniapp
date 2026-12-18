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
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    TenantScopedMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    VersionedMixin,
)


class DataImportJob(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    Base,
):
    __tablename__ = "data_import_jobs"
    __table_args__ = (
        UniqueConstraint("object_key", name="uq_data_import_jobs_object_key"),
        CheckConstraint(
            "status IN ('preflight_ready', 'invalid', 'completed', 'expired')",
            name="data_import_job_status",
        ),
        CheckConstraint(
            "size_bytes BETWEEN 1 AND 5242880",
            name="data_import_job_size",
        ),
        CheckConstraint(
            "char_length(sha256) = 64 AND sha256 ~ '^[0-9a-f]{64}$'",
            name="data_import_job_sha256",
        ),
        CheckConstraint(
            "jsonb_typeof(summary_json) = 'object' AND jsonb_typeof(errors_json) = 'array'",
            name="data_import_job_json",
        ),
        CheckConstraint("expires_at > created_at", name="data_import_job_expiry"),
        CheckConstraint(
            "(status = 'completed' AND imported_at IS NOT NULL) "
            "OR (status <> 'completed' AND imported_at IS NULL)",
            name="data_import_job_completion",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_data_import_jobs_scope_communities",
        ),
        Index(
            "ix_data_import_jobs_scope_created",
            "tenant_id",
            "community_id",
            "created_at",
        ),
        Index("ix_data_import_jobs_expires_at", "expires_at"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_data_import_jobs_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    created_by_member_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "group_members.id",
            name="fk_data_import_jobs_created_by_member_id_group_members",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )
    object_key: Mapped[str] = mapped_column(String(500), nullable=False)
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    summary_json: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    errors_json: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'[]'::jsonb"),
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    imported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
