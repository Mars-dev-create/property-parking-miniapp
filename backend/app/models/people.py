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


class Subject(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "subjects"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_subjects_tenant_id_id"),
        CheckConstraint(
            "subject_type IN ('individual', 'organization')",
            name="subject_type",
        ),
        CheckConstraint(
            "(subject_type = 'individual' "
            "AND char_length(individual_name) BETWEEN 1 AND 80 "
            "AND organization_name IS NULL) "
            "OR (subject_type = 'organization' "
            "AND individual_name IS NULL "
            "AND char_length(organization_name) BETWEEN 1 AND 160)",
            name="subject_name_shape",
        ),
        CheckConstraint(
            "(credit_code_hash IS NULL AND credit_code_ciphertext IS NULL) "
            "OR (subject_type = 'organization' "
            "AND char_length(credit_code_hash) = 64 "
            "AND credit_code_hash ~ '^[0-9a-f]{64}$' "
            "AND credit_code_ciphertext IS NOT NULL)",
            name="subject_credit_code_shape",
        ),
        CheckConstraint("status IN ('active', 'inactive')", name="subject_status"),
        Index("ix_subjects_tenant_individual_name", "tenant_id", "individual_name"),
        Index("ix_subjects_tenant_organization_name", "tenant_id", "organization_name"),
        Index("ix_subjects_tenant_credit_code_hash", "tenant_id", "credit_code_hash"),
        Index(
            "uq_subjects_tenant_credit_code_hash_active",
            "tenant_id",
            "credit_code_hash",
            unique=True,
            postgresql_where=text(
                "subject_type = 'organization' AND credit_code_hash IS NOT NULL "
                "AND status = 'active' AND deleted_at IS NULL"
            ),
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_subjects_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    subject_type: Mapped[str] = mapped_column(String(20), nullable=False)
    individual_name: Mapped[str | None] = mapped_column(String(80))
    organization_name: Mapped[str | None] = mapped_column(String(160))
    credit_code_hash: Mapped[str | None] = mapped_column(String(64))
    credit_code_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    # 个人身份证：hash 用于查重，ciphertext 加密存明文，masked 供列表脱敏展示
    id_card_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    id_card_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    id_card_masked: Mapped[str | None] = mapped_column(String(32))
    note_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )


class SubjectContact(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "subject_contacts"
    __table_args__ = (
        CheckConstraint(
            "contact_type IN ('phone')",
            name="subject_contact_type",
        ),
        CheckConstraint(
            "char_length(value_hash) = 64 AND value_hash ~ '^[0-9a-f]{64}$'",
            name="subject_contact_value_hash",
        ),
        CheckConstraint(
            "contact_label IN ('mobile', 'home', 'work', 'other')",
            name="subject_contact_label",
        ),
        CheckConstraint(
            "status IN ('active', 'inactive')",
            name="subject_contact_status",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "subject_id"],
            ["subjects.tenant_id", "subjects.id"],
            name="fk_subject_contacts_tenant_subject_subjects",
            ondelete="RESTRICT",
        ),
        Index("ix_subject_contacts_subject_status", "subject_id", "status"),
        Index("ix_subject_contacts_tenant_value_hash", "tenant_id", "value_hash"),
        Index(
            "uq_subject_contacts_one_primary_active",
            "subject_id",
            unique=True,
            postgresql_where=text("is_primary AND status = 'active' AND deleted_at IS NULL"),
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    subject_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    contact_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'phone'"),
    )
    value_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    value_ciphertext: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    contact_label: Mapped[str] = mapped_column(String(20), nullable=False)
    is_primary: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )


class RoomSubjectBinding(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "room_subject_bindings"
    __table_args__ = (
        CheckConstraint(
            "relation_type IN "
            "('primary_owner', 'co_owner', 'tenant', 'operator', 'user', 'contact')",
            name="room_subject_binding_relation_type",
        ),
        CheckConstraint(
            "source IN ('manual', 'import', 'invitation', 'self_claim')",
            name="room_subject_binding_source",
        ),
        CheckConstraint(
            "status IN ('active', 'inactive')",
            name="room_subject_binding_status",
        ),
        CheckConstraint(
            "(status = 'active' AND ended_at IS NULL) OR "
            "(status = 'inactive' AND ended_at IS NOT NULL)",
            name="room_subject_binding_end_state",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "room_id"],
            ["rooms.tenant_id", "rooms.community_id", "rooms.id"],
            name="fk_room_subject_bindings_scope_room_rooms",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "subject_id"],
            ["subjects.tenant_id", "subjects.id"],
            name="fk_room_subject_bindings_tenant_subject_subjects",
            ondelete="RESTRICT",
        ),
        Index("ix_room_subject_bindings_room_status", "room_id", "status"),
        Index("ix_room_subject_bindings_subject_status", "subject_id", "status"),
        Index(
            "ix_room_subject_bindings_scope_subject_status",
            "tenant_id",
            "community_id",
            "subject_id",
            "status",
            "deleted_at",
        ),
        Index(
            "uq_room_subject_bindings_active_subject",
            "room_id",
            "subject_id",
            unique=True,
            postgresql_where=text("status = 'active' AND deleted_at IS NULL"),
        ),
        Index(
            "uq_room_subject_bindings_one_primary_owner",
            "room_id",
            unique=True,
            postgresql_where=text(
                "relation_type = 'primary_owner' AND status = 'active' AND deleted_at IS NULL"
            ),
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    room_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    subject_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    relation_type: Mapped[str] = mapped_column(String(24), nullable=False)
    source: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'manual'"),
    )
    reviewed_by_member_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "group_members.id",
            name="fk_room_subject_bindings_reviewed_by_member_id_group_members",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )
