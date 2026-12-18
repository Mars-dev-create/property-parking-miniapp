from datetime import datetime
from uuid import UUID

from sqlalchemy import (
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

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Notification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint(
            "source_event_id",
            "user_id",
            name="uq_notifications_source_event_user",
        ),
        CheckConstraint(
            "notification_type IN ('system', 'payment', 'team')",
            name="notification_type",
        ),
        CheckConstraint(
            "delivery_status IN ('ready', 'suppressed')",
            name="notification_delivery_status",
        ),
        CheckConstraint(
            "char_length(dedup_key) BETWEEN 1 AND 128",
            name="notification_dedup_key",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_notifications_scope_communities",
        ),
        Index(
            "ix_notifications_user_created",
            "user_id",
            "created_at",
        ),
        Index(
            "ix_notifications_user_delivery_created",
            "user_id",
            "delivery_status",
            text("created_at DESC"),
            text("id DESC"),
        ),
        Index(
            "ix_notifications_user_unread",
            "user_id",
            "read_at",
            postgresql_where=text("read_at IS NULL"),
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_notifications_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    community_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("user_profiles.id", name="fk_notifications_user_id_user_profiles"),
        nullable=False,
        index=True,
    )
    notification_type: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    content_summary: Mapped[str] = mapped_column(Text, nullable=False)
    business_type: Mapped[str] = mapped_column(String(64), nullable=False)
    business_id: Mapped[UUID | None] = mapped_column(Uuid)
    delivery_status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'ready'"),
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dedup_key: Mapped[str] = mapped_column(String(128), nullable=False)
    source_event_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "outbox_events.id",
            name="fk_notifications_source_event_id_outbox_events",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )


class OutboxWorkerHeartbeat(Base):
    __tablename__ = "outbox_worker_heartbeats"
    __table_args__ = (
        CheckConstraint(
            "status IN ('running', 'idle', 'error', 'stopped')",
            name="outbox_worker_heartbeat_status",
        ),
        CheckConstraint(
            "char_length(worker_id) BETWEEN 1 AND 128",
            name="outbox_worker_heartbeat_worker_id",
        ),
    )

    worker_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error_code: Mapped[str | None] = mapped_column(String(64))
