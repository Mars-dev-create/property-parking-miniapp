from datetime import datetime
from uuid import UUID

from sqlalchemy import (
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


class Vehicle(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "vehicles"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_vehicles_tenant_id_id"),
        CheckConstraint(
            "char_length(plate_number_hash) = 64 AND plate_number_hash ~ '^[0-9a-f]{64}$'",
            name="vehicle_plate_number_hash",
        ),
        CheckConstraint(
            "plate_color IN ('blue', 'yellow', 'green', 'white', 'black', 'other')",
            name="vehicle_plate_color",
        ),
        CheckConstraint(
            "vehicle_type IN ('small_car', 'large_car', 'motorcycle', 'other')",
            name="vehicle_type",
        ),
        CheckConstraint("status IN ('active', 'inactive')", name="vehicle_status"),
        Index(
            "uq_vehicles_tenant_plate_hash_active",
            "tenant_id",
            "plate_number_hash",
            unique=True,
            postgresql_where=text("status = 'active' AND deleted_at IS NULL"),
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_vehicles_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    plate_number_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    plate_number_ciphertext: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    plate_color: Mapped[str] = mapped_column(String(16), nullable=False)
    vehicle_type: Mapped[str] = mapped_column(String(20), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )


class RoomVehicleBinding(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "room_vehicle_bindings"
    __table_args__ = (
        CheckConstraint(
            "relation_type IN ('resident', 'tenant', 'visitor', 'other')",
            name="room_vehicle_binding_relation_type",
        ),
        CheckConstraint(
            "status IN ('active', 'inactive')",
            name="room_vehicle_binding_status",
        ),
        CheckConstraint(
            "source IN ('manual', 'import')",
            name="room_vehicle_binding_source",
        ),
        CheckConstraint(
            "(status = 'active' AND ended_at IS NULL) OR "
            "(status = 'inactive' AND ended_at IS NOT NULL)",
            name="room_vehicle_binding_end_state",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "room_id"],
            ["rooms.tenant_id", "rooms.community_id", "rooms.id"],
            name="fk_room_vehicle_bindings_scope_room_rooms",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "vehicle_id"],
            ["vehicles.tenant_id", "vehicles.id"],
            name="fk_room_vehicle_bindings_tenant_vehicle_vehicles",
            ondelete="RESTRICT",
        ),
        Index("ix_room_vehicle_bindings_room_status", "room_id", "status"),
        Index("ix_room_vehicle_bindings_vehicle_status", "vehicle_id", "status"),
        Index(
            "uq_room_vehicle_bindings_active_vehicle",
            "room_id",
            "vehicle_id",
            unique=True,
            postgresql_where=text("status = 'active' AND deleted_at IS NULL"),
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    room_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    vehicle_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    relation_type: Mapped[str] = mapped_column(String(20), nullable=False)
    source: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'manual'"),
    )
    reviewed_by_member_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "group_members.id",
            name="fk_room_vehicle_bindings_reviewed_by_member_id_group_members",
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
