from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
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
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    TenantScopedMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    VersionedMixin,
)

EXPORT_TYPE_VALUES = (
    "statistics_workbook",
    "rooms",
    "room_utilities",
    "owners",
    "residents",
    "property_arrears",
    "property_paid",
    "property_fee_arrears",
    "property_fee_paid",
    "shops",
    "shop_arrears",
    "shop_paid",
    "shop_fee_arrears",
    "shop_fee_paid",
    "parking_spaces",
    "vehicles",
    "annual_parking_fees",
    "shop_utilities",
    "parking_utilities",
)


class ExportJob(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    Base,
):
    __tablename__ = "export_jobs"
    __table_args__ = (
        CheckConstraint(
            f"export_type IN {EXPORT_TYPE_VALUES!r}",
            name="export_type",
        ),
        CheckConstraint(
            "jsonb_typeof(filters_json) = 'object' "
            "AND jsonb_typeof(scope_snapshot_json) = 'object' "
            "AND jsonb_typeof(field_codes_json) = 'array'",
            name="export_json_shape",
        ),
        CheckConstraint("masking_policy IN ('full', 'masked')", name="export_masking_policy"),
        CheckConstraint("output_format IN ('csv', 'xlsx')", name="export_output_format"),
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled', 'expired')",
            name="export_status",
        ),
        CheckConstraint("progress_percent BETWEEN 0 AND 100", name="export_progress"),
        CheckConstraint("row_count IS NULL OR row_count >= 0", name="export_row_count"),
        CheckConstraint("attempt_count BETWEEN 0 AND 20", name="export_attempt_count"),
        CheckConstraint(
            "(status = 'running' AND locked_at IS NOT NULL AND locked_by IS NOT NULL) "
            "OR (status <> 'running' AND locked_at IS NULL AND locked_by IS NULL)",
            name="export_lock_state",
        ),
        CheckConstraint(
            "(status = 'succeeded' AND row_count IS NOT NULL AND object_key IS NOT NULL "
            "AND file_name IS NOT NULL AND content_sha256 IS NOT NULL "
            "AND size_bytes IS NOT NULL AND completed_at IS NOT NULL) "
            "OR status <> 'succeeded'",
            name="export_success_state",
        ),
        CheckConstraint(
            "content_sha256 IS NULL OR "
            "(char_length(content_sha256) = 64 AND content_sha256 ~ '^[0-9a-f]{64}$')",
            name="export_sha256",
        ),
        CheckConstraint(
            "status <> 'failed' OR (failure_code IS NOT NULL AND failure_summary IS NOT NULL)",
            name="export_failure_state",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_export_jobs_scope_communities",
            ondelete="RESTRICT",
        ),
        UniqueConstraint("object_key", name="uq_export_jobs_object_key"),
        Index("ix_export_jobs_owner_created", "requested_by_user_id", "created_at"),
        Index(
            "ix_export_jobs_dispatchable",
            "status",
            "available_at",
            postgresql_where=text("status IN ('queued', 'failed')"),
        ),
        Index("ix_export_jobs_expiration", "status", "expires_at"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_export_jobs_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    requested_by_user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "user_profiles.id",
            name="fk_export_jobs_requested_by_user_id_user_profiles",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )
    requested_by_member_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "group_members.id",
            name="fk_export_jobs_requested_by_member_id_group_members",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )
    export_type: Mapped[str] = mapped_column(String(40), nullable=False)
    output_format: Mapped[str] = mapped_column(
        String(10), nullable=False, server_default=text("'csv'")
    )
    filters_json: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    scope_snapshot_json: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    field_codes_json: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    masking_policy: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'queued'"))
    progress_percent: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    row_count: Mapped[int | None] = mapped_column(Integer)
    object_key: Mapped[str | None] = mapped_column(String(240))
    file_name: Mapped[str | None] = mapped_column(String(200))
    content_sha256: Mapped[str | None] = mapped_column(String(64))
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_by: Mapped[str | None] = mapped_column(String(128))
    cancel_requested: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    failure_code: Mapped[str | None] = mapped_column(String(64))
    failure_summary: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ExportDownloadGrant(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "export_download_grants"
    __table_args__ = (
        CheckConstraint(
            "char_length(token_hash) = 64 AND token_hash ~ '^[0-9a-f]{64}$'",
            name="export_download_token_hash",
        ),
        UniqueConstraint("token_hash", name="uq_export_download_grants_token_hash"),
        Index("ix_export_download_grants_job_created", "export_job_id", "created_at"),
        Index("ix_export_download_grants_expiration", "expires_at", "used_at"),
    )

    export_job_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "export_jobs.id",
            name="fk_export_download_grants_export_job_id_export_jobs",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )
    user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "user_profiles.id",
            name="fk_export_download_grants_user_id_user_profiles",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
