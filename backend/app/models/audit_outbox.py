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
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.observability import current_trace_id
from app.models.base import (
    Base,
    TenantScopedMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    VersionedMixin,
)


class AuditLog(UUIDPrimaryKeyMixin, TenantScopedMixin, Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        CheckConstraint(
            "request_id ~ '^[A-Za-z0-9._:-]{1,128}$'",
            name="audit_log_request_id",
        ),
        CheckConstraint(
            "trace_id IS NULL OR trace_id ~ '^[A-Za-z0-9._:-]{1,128}$'",
            name="audit_log_trace_id",
        ),
        CheckConstraint(
            "action ~ '^[a-z][a-z0-9_.-]{2,127}$'",
            name="audit_log_action",
        ),
        CheckConstraint(
            "resource_type ~ '^[a-z][a-z0-9_.-]{1,63}$'",
            name="audit_log_resource_type",
        ),
        CheckConstraint(
            "jsonb_typeof(before_json) = 'object' AND jsonb_typeof(after_json) = 'object'",
            name="audit_log_snapshots",
        ),
        CheckConstraint(
            "reason IS NULL OR char_length(reason) BETWEEN 1 AND 500",
            name="audit_log_reason",
        ),
        CheckConstraint(
            "ip_hash IS NULL OR (char_length(ip_hash) = 64 AND ip_hash ~ '^[0-9a-f]{64}$')",
            name="audit_log_ip_hash",
        ),
        CheckConstraint(
            "device_hash IS NULL OR "
            "(char_length(device_hash) = 64 AND device_hash ~ '^[0-9a-f]{64}$')",
            name="audit_log_device_hash",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_audit_logs_scope_communities",
        ),
        Index(
            "ix_audit_logs_tenant_resource_created",
            "tenant_id",
            "resource_type",
            "resource_id",
            "created_at",
        ),
        Index(
            "ix_audit_logs_tenant_actor_created",
            "tenant_id",
            "actor_user_id",
            "created_at",
        ),
        Index("ix_audit_logs_request_id", "request_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_audit_logs_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    community_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    request_id: Mapped[str] = mapped_column(String(128), nullable=False)
    trace_id: Mapped[str | None] = mapped_column(String(128), default=current_trace_id)
    actor_user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("user_profiles.id", name="fk_audit_logs_actor_user_id_user_profiles"),
        nullable=False,
        index=True,
    )
    actor_member_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("group_members.id", name="fk_audit_logs_actor_member_id_group_members"),
        index=True,
    )
    action: Mapped[str] = mapped_column(String(128), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    before_json: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    after_json: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    reason: Mapped[str | None] = mapped_column(Text)
    ip_hash: Mapped[str | None] = mapped_column(String(64))
    device_hash: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )


class OutboxEvent(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    Base,
):
    __tablename__ = "outbox_events"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "event_type",
            "dedup_key",
            name="uq_outbox_events_tenant_type_dedup",
        ),
        CheckConstraint(
            "aggregate_type ~ '^[a-z][a-z0-9_.-]{1,63}$'",
            name="outbox_event_aggregate_type",
        ),
        CheckConstraint(
            "event_type ~ '^[a-z][a-z0-9_.-]{2,127}$'",
            name="outbox_event_type",
        ),
        CheckConstraint(
            "char_length(dedup_key) BETWEEN 1 AND 128",
            name="outbox_event_dedup_key",
        ),
        CheckConstraint(
            "schema_version BETWEEN 1 AND 100",
            name="outbox_event_schema_version",
        ),
        CheckConstraint(
            "jsonb_typeof(payload_json) = 'object' AND jsonb_typeof(headers_json) = 'object'",
            name="outbox_event_payloads",
        ),
        CheckConstraint(
            "status IN ('pending', 'processing', 'published', 'failed', 'dead_letter')",
            name="outbox_event_status",
        ),
        CheckConstraint(
            "attempt_count BETWEEN 0 AND 20",
            name="outbox_event_attempt_count",
        ),
        CheckConstraint(
            "(status = 'processing' AND locked_at IS NOT NULL AND locked_by IS NOT NULL) "
            "OR (status <> 'processing' AND locked_at IS NULL AND locked_by IS NULL)",
            name="outbox_event_lock",
        ),
        CheckConstraint(
            "(status = 'published' AND published_at IS NOT NULL) "
            "OR (status <> 'published' AND published_at IS NULL)",
            name="outbox_event_publication",
        ),
        CheckConstraint(
            "status NOT IN ('failed', 'dead_letter') OR last_error_code IS NOT NULL",
            name="outbox_event_failure",
        ),
        CheckConstraint(
            "(status IN ('failed', 'dead_letter') AND last_error_summary IS NOT NULL) "
            "OR (status NOT IN ('failed', 'dead_letter') AND last_error_code IS NULL "
            "AND last_error_summary IS NULL)",
            name="outbox_event_error_detail",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_outbox_events_scope_communities",
        ),
        Index(
            "ix_outbox_events_dispatchable",
            "status",
            "available_at",
            postgresql_where=text("status IN ('pending', 'failed')"),
        ),
        Index(
            "ix_outbox_events_tenant_aggregate",
            "tenant_id",
            "aggregate_type",
            "aggregate_id",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_outbox_events_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    community_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    aggregate_type: Mapped[str] = mapped_column(String(64), nullable=False)
    aggregate_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    event_type: Mapped[str] = mapped_column(String(128), nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    payload_json: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    headers_json: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    dedup_key: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'pending'"),
    )
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_by: Mapped[str | None] = mapped_column(String(128))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error_code: Mapped[str | None] = mapped_column(String(64))
    last_error_summary: Mapped[str | None] = mapped_column(Text)
