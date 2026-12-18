from datetime import datetime
from uuid import UUID

from sqlalchemy import (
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
    SoftDeleteMixin,
    TenantScopedMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    VersionedMixin,
)


class ParkingLedger(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "parking_ledgers"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_parking_ledgers_scope_id",
        ),
        CheckConstraint(
            "char_length(name) BETWEEN 1 AND 80",
            name="parking_ledger_name",
        ),
        CheckConstraint(
            "generation_mode IN ('rules', 'explicit')",
            name="parking_ledger_generation_mode",
        ),
        CheckConstraint(
            "status = 'active'",
            name="parking_ledger_status",
        ),
        CheckConstraint(
            "total_spaces BETWEEN 0 AND 1000",
            name="parking_ledger_total_spaces",
        ),
        CheckConstraint(
            "char_length(preview_fingerprint) = 64",
            name="parking_ledger_preview_fingerprint",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_parking_ledgers_scope_communities",
        ),
        Index(
            "uq_parking_ledgers_scope_name_active",
            "tenant_id",
            "community_id",
            "name",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "ix_parking_ledgers_scope_status",
            "tenant_id",
            "community_id",
            "status",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_parking_ledgers_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    generation_mode: Mapped[str] = mapped_column(String(16), nullable=False)
    generation_config_json: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    preview_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    total_spaces: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )


class ParkingSpace(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "parking_spaces"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "community_id",
            "ledger_id",
            "id",
            name="uq_parking_spaces_scope_ledger_id",
        ),
        UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_parking_spaces_scope_id",
        ),
        CheckConstraint(
            "char_length(space_no) BETWEEN 1 AND 32",
            name="parking_space_number",
        ),
        CheckConstraint(
            "char_length(floor_label) BETWEEN 1 AND 16",
            name="parking_space_floor_label",
        ),
        CheckConstraint(
            "char_length(zone_name) BETWEEN 1 AND 32",
            name="parking_space_zone_name",
        ),
        CheckConstraint(
            "position_order BETWEEN 1 AND 1000",
            name="parking_space_position_order",
        ),
        CheckConstraint(
            "space_type IN ('normal', 'tandem', 'accessible', 'mechanical')",
            name="parking_space_type",
        ),
        CheckConstraint(
            "mechanical_level IS NULL OR mechanical_level IN ('upper', 'middle', 'lower')",
            name="parking_space_mechanical_level",
        ),
        CheckConstraint(
            "usage_type IS NULL OR usage_type IN ('owner_use', 'rented', 'self_leased')",
            name="parking_space_usage_type",
        ),
        CheckConstraint(
            "(space_type = 'mechanical' AND mechanical_level IS NOT NULL) OR "
            "(space_type <> 'mechanical' AND mechanical_level IS NULL)",
            name="parking_space_mechanical_state",
        ),
        CheckConstraint(
            "(space_type IN ('tandem', 'mechanical')) OR parent_space_id IS NULL",
            name="parking_space_parent_type",
        ),
        CheckConstraint(
            "status = 'active'",
            name="parking_space_status",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "ledger_id"],
            [
                "parking_ledgers.tenant_id",
                "parking_ledgers.community_id",
                "parking_ledgers.id",
            ],
            name="fk_parking_spaces_scope_ledger",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "ledger_id", "parent_space_id"],
            [
                "parking_spaces.tenant_id",
                "parking_spaces.community_id",
                "parking_spaces.ledger_id",
                "parking_spaces.id",
            ],
            name="fk_parking_spaces_scope_parent",
            ondelete="RESTRICT",
        ),
        Index(
            "uq_parking_spaces_ledger_number_active",
            "ledger_id",
            "space_no",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "ix_parking_spaces_ledger_layout",
            "ledger_id",
            "floor_label",
            "zone_name",
            "position_order",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    ledger_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    space_no: Mapped[str] = mapped_column(String(32), nullable=False)
    floor_label: Mapped[str] = mapped_column(String(16), nullable=False)
    zone_name: Mapped[str] = mapped_column(String(32), nullable=False)
    position_order: Mapped[int] = mapped_column(Integer, nullable=False)
    space_type: Mapped[str] = mapped_column(String(20), nullable=False)
    charging_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    mechanical_level: Mapped[str | None] = mapped_column(String(12))
    usage_type: Mapped[str | None] = mapped_column(String(16))
    parent_space_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    manually_adjusted: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )


class ParkingSubjectBinding(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "parking_subject_bindings"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_parking_subject_bindings_scope_id",
        ),
        CheckConstraint(
            "relation_type IN ('owner', 'tenant', 'user', 'contact')",
            name="parking_subject_binding_relation_type",
        ),
        CheckConstraint(
            "source IN ('manual', 'import')",
            name="parking_subject_binding_source",
        ),
        CheckConstraint(
            "status IN ('active', 'inactive')",
            name="parking_subject_binding_status",
        ),
        CheckConstraint(
            "(status = 'active' AND ended_at IS NULL AND ended_reason IS NULL) OR "
            "(status = 'inactive' AND ended_at IS NOT NULL AND ended_at > started_at "
            "AND (ended_reason IS NULL OR char_length(ended_reason) <= 500))",
            name="parking_subject_binding_end_state",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "ledger_id", "space_id"],
            [
                "parking_spaces.tenant_id",
                "parking_spaces.community_id",
                "parking_spaces.ledger_id",
                "parking_spaces.id",
            ],
            name="fk_parking_subject_bindings_scope_space_parking_spaces",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "subject_id"],
            ["subjects.tenant_id", "subjects.id"],
            name="fk_parking_subject_bindings_tenant_subject_subjects",
            ondelete="RESTRICT",
        ),
        Index("ix_parking_subject_bindings_space_status", "space_id", "status"),
        Index("ix_parking_subject_bindings_subject_status", "subject_id", "status"),
        Index(
            "uq_parking_subject_bindings_active_subject",
            "space_id",
            "subject_id",
            unique=True,
            postgresql_where=text("status = 'active' AND deleted_at IS NULL"),
        ),
        Index(
            "uq_parking_subject_bindings_active_primary",
            "space_id",
            unique=True,
            postgresql_where=text("is_primary AND status = 'active' AND deleted_at IS NULL"),
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    ledger_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    space_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    subject_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    relation_type: Mapped[str] = mapped_column(String(24), nullable=False)
    is_primary: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    source: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'manual'"),
    )
    reviewed_by_member_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "group_members.id",
            name="fk_parking_subject_bindings_reviewed_by_member_id_group_members",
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
    ended_reason: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )


class ParkingVehicleBinding(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "parking_vehicle_bindings"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_parking_vehicle_bindings_scope_id",
        ),
        CheckConstraint(
            "relation_type IN ('resident', 'tenant', 'visitor', 'other')",
            name="parking_vehicle_binding_relation_type",
        ),
        CheckConstraint(
            "source IN ('manual', 'import')",
            name="parking_vehicle_binding_source",
        ),
        CheckConstraint(
            "status IN ('active', 'inactive')",
            name="parking_vehicle_binding_status",
        ),
        CheckConstraint(
            "(status = 'active' AND ended_at IS NULL AND ended_reason IS NULL) OR "
            "(status = 'inactive' AND ended_at IS NOT NULL AND ended_at > started_at "
            "AND (ended_reason IS NULL OR char_length(ended_reason) <= 500))",
            name="parking_vehicle_binding_end_state",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "ledger_id", "space_id"],
            [
                "parking_spaces.tenant_id",
                "parking_spaces.community_id",
                "parking_spaces.ledger_id",
                "parking_spaces.id",
            ],
            name="fk_parking_vehicle_bindings_scope_space_parking_spaces",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "vehicle_id"],
            ["vehicles.tenant_id", "vehicles.id"],
            name="fk_parking_vehicle_bindings_tenant_vehicle_vehicles",
            ondelete="RESTRICT",
        ),
        Index("ix_parking_vehicle_bindings_space_status", "space_id", "status"),
        Index("ix_parking_vehicle_bindings_vehicle_status", "vehicle_id", "status"),
        Index(
            "uq_parking_vehicle_bindings_active_vehicle",
            "space_id",
            "vehicle_id",
            unique=True,
            postgresql_where=text("status = 'active' AND deleted_at IS NULL"),
        ),
        Index(
            "uq_parking_vehicle_bindings_active_primary_vehicle",
            "vehicle_id",
            unique=True,
            postgresql_where=text("is_primary AND status = 'active' AND deleted_at IS NULL"),
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    ledger_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    space_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    vehicle_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    relation_type: Mapped[str] = mapped_column(String(20), nullable=False)
    is_primary: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    source: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'manual'"),
    )
    reviewed_by_member_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "group_members.id",
            name="fk_parking_vehicle_bindings_reviewed_by_member_id_group_members",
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
    ended_reason: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )


class ParkingReservation(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    """可审计的车位预留记录，保留当前拆分后的停车共享模型。"""

    __tablename__ = "parking_reservations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'cancelled', 'completed', 'expired')",
            name="parking_reservation_status",
        ),
        CheckConstraint("ends_at > starts_at", name="parking_reservation_period"),
        ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_parking_reservations_scope_communities",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "parking_space_id"],
            ["parking_spaces.tenant_id", "parking_spaces.community_id", "parking_spaces.id"],
            name="fk_parking_reservations_scope_space",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["created_by"],
            ["user_profiles.id"],
            name="fk_parking_reservations_created_by_user_profiles",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["cancelled_by"],
            ["user_profiles.id"],
            name="fk_parking_reservations_cancelled_by_user_profiles",
            ondelete="RESTRICT",
        ),
        Index(
            "uq_parking_reservations_space_active",
            "parking_space_id",
            unique=True,
            postgresql_where=text("status = 'active' AND deleted_at IS NULL"),
        ),
        Index(
            "ix_parking_reservations_scope_space_status",
            "tenant_id",
            "community_id",
            "parking_space_id",
            "status",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_parking_reservations_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    parking_space_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    reserved_for: Mapped[str] = mapped_column(String(100), nullable=False)
    contact: Mapped[str | None] = mapped_column(String(100))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'active'"))
    reason: Mapped[str | None] = mapped_column(String(240))
    created_by: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    cancelled_by: Mapped[UUID | None] = mapped_column(Uuid)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
