from __future__ import annotations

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
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ChatMessage(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        CheckConstraint(
            "message_type IN ('text', 'image')",
            name="chat_message_type",
        ),
        CheckConstraint(
            "moderation_status IN ('approved', 'pending', 'rejected')",
            name="chat_message_moderation_status",
        ),
        CheckConstraint(
            "(message_type = 'text' AND text_content IS NOT NULL "
            "AND char_length(text_content) BETWEEN 1 AND 2000 AND image_file_id IS NULL) OR "
            "(message_type = 'image' AND text_content IS NULL AND image_file_id IS NOT NULL)",
            name="chat_message_content",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "group_id"],
            ["groups.tenant_id", "groups.id"],
            name="fk_chat_messages_tenant_group_groups",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "image_file_id"],
            ["files.tenant_id", "files.community_id", "files.id"],
            name="fk_chat_messages_image_file_files",
        ),
        ForeignKeyConstraint(
            ["sender_user_id"],
            ["user_profiles.id"],
            name="fk_chat_messages_sender_user_profiles",
        ),
        UniqueConstraint(
            "group_id",
            "sender_user_id",
            "client_message_id",
            name="uq_chat_messages_group_sender_client",
        ),
        Index(
            "ix_chat_messages_group_created_id",
            "group_id",
            "created_at",
            "id",
        ),
        Index("ix_chat_messages_community_created", "tenant_id", "community_id", "created_at"),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    group_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    sender_user_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    client_message_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    message_type: Mapped[str] = mapped_column(String(16), nullable=False)
    text_content: Mapped[str | None] = mapped_column(Text)
    image_file_id: Mapped[UUID | None] = mapped_column(Uuid)
    moderation_status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        server_default=text("'approved'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ChatReadState(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "chat_read_states"
    __table_args__ = (
        UniqueConstraint("group_id", "user_id", name="uq_chat_read_states_group_user"),
        ForeignKeyConstraint(
            ["tenant_id", "group_id"],
            ["groups.tenant_id", "groups.id"],
            name="fk_chat_read_states_tenant_group_groups",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["last_read_message_id"],
            ["chat_messages.id"],
            name="fk_chat_read_states_last_read_message_chat_messages",
            ondelete="SET NULL",
        ),
        Index("ix_chat_read_states_tenant_user", "tenant_id", "user_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    group_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("user_profiles.id", name="fk_chat_read_states_user_profile"),
        nullable=False,
        index=True,
    )
    last_read_message_id: Mapped[UUID | None] = mapped_column(Uuid)
    last_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ChatReport(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "chat_reports"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'handled', 'dismissed')", name="chat_report_status"),
        CheckConstraint(
            "char_length(reason) BETWEEN 1 AND 200",
            name="chat_report_reason",
        ),
        UniqueConstraint(
            "message_id",
            "reporter_user_id",
            name="uq_chat_reports_message_reporter",
        ),
        ForeignKeyConstraint(
            ["message_id"],
            ["chat_messages.id"],
            name="fk_chat_reports_message_chat_messages",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "group_id"],
            ["groups.tenant_id", "groups.id"],
            name="fk_chat_reports_tenant_group_groups",
            ondelete="CASCADE",
        ),
        Index("ix_chat_reports_status_created", "status", "created_at"),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    group_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    message_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    reporter_user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("user_profiles.id", name="fk_chat_reports_reporter_user_profiles"),
        nullable=False,
        index=True,
    )
    reason: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'pending'"),
    )
    handled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    handled_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("user_profiles.id", name="fk_chat_reports_handler_user_profiles"),
    )


class ChatMediaCheck(UUIDPrimaryKeyMixin, Base):
    """Asynchronous WeChat mediaCheckAsync submission and its callback verdict."""

    __tablename__ = "chat_media_checks"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="chat_media_check_status",
        ),
        UniqueConstraint("trace_id", name="uq_chat_media_checks_trace_id"),
        ForeignKeyConstraint(
            ["tenant_id", "group_id"],
            ["groups.tenant_id", "groups.id"],
            name="fk_chat_media_checks_tenant_group_groups",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "file_id"],
            ["files.tenant_id", "files.community_id", "files.id"],
            name="fk_chat_media_checks_file_files",
        ),
        ForeignKeyConstraint(
            ["user_id"],
            ["user_profiles.id"],
            name="fk_chat_media_checks_user_profiles",
        ),
        ForeignKeyConstraint(
            ["message_id"],
            ["chat_messages.id"],
            name="fk_chat_media_checks_message_chat_messages",
            ondelete="SET NULL",
        ),
        Index("ix_chat_media_checks_file_id", "file_id"),
        Index("ix_chat_media_checks_group_created", "tenant_id", "group_id", "created_at"),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    group_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    user_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    file_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    trace_id: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        server_default=text("'pending'"),
    )
    suggest: Mapped[str | None] = mapped_column(String(16))
    label: Mapped[int | None] = mapped_column(Integer)
    message_id: Mapped[UUID | None] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ChatModerationRecord(UUIDPrimaryKeyMixin, Base):
    """Rejected or unavailable content security decisions; never stores message bodies."""

    __tablename__ = "chat_moderation_records"
    __table_args__ = (
        CheckConstraint(
            "target_type IN ('message', 'image')",
            name="chat_moderation_target_type",
        ),
        CheckConstraint(
            "verdict IN ('risky', 'review', 'unavailable')",
            name="chat_moderation_verdict",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "group_id"],
            ["groups.tenant_id", "groups.id"],
            name="fk_chat_moderation_records_tenant_group_groups",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "file_id"],
            ["files.tenant_id", "files.community_id", "files.id"],
            name="fk_chat_moderation_records_file_files",
        ),
        ForeignKeyConstraint(
            ["user_id"],
            ["user_profiles.id"],
            name="fk_chat_moderation_records_user_profiles",
        ),
        Index(
            "ix_chat_moderation_records_scope_created",
            "tenant_id",
            "community_id",
            "created_at",
        ),
        Index(
            "ix_chat_moderation_records_user_created",
            "user_id",
            "created_at",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    group_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    user_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    target_type: Mapped[str] = mapped_column(String(16), nullable=False)
    client_message_id: Mapped[UUID | None] = mapped_column(Uuid)
    file_id: Mapped[UUID | None] = mapped_column(Uuid)
    verdict: Mapped[str] = mapped_column(String(16), nullable=False)
    label: Mapped[int | None] = mapped_column(Integer)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
