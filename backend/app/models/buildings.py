from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    SoftDeleteMixin,
    TenantScopedMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    VersionedMixin,
)


class Building(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "buildings"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_buildings_tenant_community_id",
        ),
        CheckConstraint(
            "status = 'active'",
            name="building_status",
        ),
        CheckConstraint("unit_count BETWEEN 1 AND 99", name="building_unit_count"),
        CheckConstraint(
            "start_floor BETWEEN -20 AND 200 AND start_floor <> 0 "
            "AND highest_floor BETWEEN -20 AND 200 AND highest_floor <> 0 "
            "AND highest_floor >= start_floor",
            name="building_floor_range",
        ),
        CheckConstraint(
            "rooms_per_floor BETWEEN 1 AND 50",
            name="building_rooms_per_floor",
        ),
        Index(
            "uq_buildings_scope_name_active",
            "tenant_id",
            "community_id",
            "name",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_buildings_scope_communities",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_buildings_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    unit_count: Mapped[int] = mapped_column(Integer, nullable=False)
    highest_floor: Mapped[int] = mapped_column(Integer, nullable=False)
    start_floor: Mapped[int] = mapped_column(Integer, nullable=False)
    rooms_per_floor: Mapped[int] = mapped_column(Integer, nullable=False)
    generation_config: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )


class BuildingUnit(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "building_units"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "community_id",
            "building_id",
            "id",
            name="uq_building_units_scope_building_id",
        ),
        CheckConstraint(
            "status = 'active'",
            name="building_unit_status",
        ),
        CheckConstraint("unit_no BETWEEN 1 AND 99", name="building_unit_number"),
        CheckConstraint("sort_order >= 1", name="building_unit_sort_order"),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "building_id"],
            ["buildings.tenant_id", "buildings.community_id", "buildings.id"],
            name="fk_building_units_scope_building_buildings",
            ondelete="CASCADE",
        ),
        Index(
            "uq_building_units_building_number_active",
            "building_id",
            "unit_no",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("ix_building_units_building_sort", "building_id", "sort_order"),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    building_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    unit_no: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )


class BuildingFloor(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "building_floors"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "community_id",
            "building_id",
            "unit_id",
            "id",
            name="uq_building_floors_scope_unit_id",
        ),
        CheckConstraint(
            "char_length(floor_no) BETWEEN 1 AND 16 "
            "AND (floor_no !~ '^-?[0-9]+$' "
            "OR (floor_no::int BETWEEN -20 AND 200 AND floor_no::int <> 0))",
            name="building_floors_floor_number_range",
        ),
        CheckConstraint(
            "usage IN ('residential', 'commercial', 'refuge', 'equipment', 'lobby', 'other')",
            name="building_floor_usage",
        ),
        CheckConstraint(
            "status = 'active'",
            name="building_floor_status",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "building_id", "unit_id"],
            [
                "building_units.tenant_id",
                "building_units.community_id",
                "building_units.building_id",
                "building_units.id",
            ],
            name="fk_building_floors_scope_unit_building_units",
            ondelete="CASCADE",
        ),
        Index(
            "uq_building_floors_unit_number_active",
            "unit_id",
            "floor_no",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "ix_building_floors_building_unit_sort",
            "building_id",
            "unit_id",
            "floor_no",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    building_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    unit_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    floor_no: Mapped[str] = mapped_column(String(16), nullable=False)
    floor_label: Mapped[str] = mapped_column(String(16), nullable=False)
    usage: Mapped[str] = mapped_column(String(24), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )


class Room(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "rooms"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_rooms_tenant_community_id",
        ),
        CheckConstraint(
            "status = 'active'",
            name="room_status",
        ),
        CheckConstraint(
            "char_length(floor_no) BETWEEN 1 AND 16 "
            "AND (floor_no !~ '^-?[0-9]+$' "
            "OR (floor_no::int BETWEEN -20 AND 200 AND floor_no::int <> 0))",
            name="rooms_floor_number_range",
        ),
        CheckConstraint("position_order BETWEEN 1 AND 50", name="room_position_order"),
        CheckConstraint("char_length(room_no) BETWEEN 1 AND 16", name="room_number"),
        CheckConstraint(
            "area_sqm IS NULL OR area_sqm > 0",
            name="room_area_sqm",
        ),
        CheckConstraint(
            "living_status IN ("
            "'unknown', 'long_stay', 'vacation', 'rented', 'awaiting_rental', "
            "'vacant', 'delivered', 'undelivered', 'renovating'"
            ")",
            name="room_living_status",
        ),
        CheckConstraint(
            "usage_purpose IN ('unknown', 'self_use', 'investment', 'tenant_use')",
            name="room_usage_purpose",
        ),
        CheckConstraint(
            "customer_nature_score IS NULL OR customer_nature_score BETWEEN 1 AND 5",
            name="room_customer_nature_score",
        ),
        CheckConstraint(
            "customer_type IS NULL OR customer_type IN ('A', 'B', 'C', 'D')",
            name="room_customer_type",
        ),
        CheckConstraint(
            "property_fee_mode IN ('prepay', 'arrears')",
            name="room_property_fee_mode",
        ),
        CheckConstraint(
            "property_fee_months BETWEEN 0 AND 120",
            name="room_property_fee_months",
        ),
        CheckConstraint(
            "property_fee_monthly_fee_cents >= 0",
            name="room_property_fee_monthly_fee_cents",
        ),
        CheckConstraint(
            "(property_fee_period_start IS NULL AND property_fee_period_end IS NULL) OR "
            "(property_fee_period_start IS NOT NULL AND property_fee_period_end IS NOT NULL "
            "AND property_fee_period_end >= property_fee_period_start)",
            name="room_property_fee_period",
        ),
        CheckConstraint(
            "cardinality(room_tags) <= 10",
            name="room_tags_count",
        ),
        CheckConstraint(
            "char_length(owner_voice) <= 500",
            name="room_owner_voice",
        ),
        CheckConstraint(
            "resident_count IS NULL OR resident_count BETWEEN 0 AND 99",
            name="resident_count",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "building_id", "unit_id"],
            [
                "building_units.tenant_id",
                "building_units.community_id",
                "building_units.building_id",
                "building_units.id",
            ],
            name="fk_rooms_scope_unit_building_units",
            ondelete="CASCADE",
        ),
        Index(
            "uq_rooms_unit_floor_number_active",
            "unit_id",
            "floor_no",
            "room_no",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "ix_rooms_building_unit_floor_position",
            "building_id",
            "unit_id",
            "floor_no",
            "position_order",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    building_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    unit_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    floor_no: Mapped[str] = mapped_column(String(16), nullable=False)
    room_no: Mapped[str] = mapped_column(String(16), nullable=False)
    display_name: Mapped[str] = mapped_column(String(50), nullable=False)
    position_order: Mapped[int] = mapped_column(Integer, nullable=False)
    area_sqm: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    living_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        server_default=text("'unknown'"),
    )
    room_tags: Mapped[list[str]] = mapped_column(
        ARRAY(String(30)),
        nullable=False,
        default=list,
        server_default=text("'{}'::varchar[]"),
    )
    usage_purpose: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        server_default=text("'unknown'"),
    )
    customer_nature_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    customer_type: Mapped[str | None] = mapped_column(String(1), nullable=True)
    property_fee_mode: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'prepay'")
    )
    property_fee_months: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    property_fee_monthly_fee_cents: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("0")
    )
    property_fee_period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    property_fee_period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    move_in_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    resident_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    owner_voice: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        default="",
        server_default=text("''"),
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )


class RoomPropertyFeeYear(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "room_property_fee_years"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_room_property_fee_years_tenant_community_id",
        ),
        CheckConstraint(
            "billing_year BETWEEN 2000 AND 2100",
            name="room_property_fee_year_billing_year",
        ),
        CheckConstraint(
            "amount_cents >= 0",
            name="room_property_fee_year_amount_cents",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "room_id"],
            ["rooms.tenant_id", "rooms.community_id", "rooms.id"],
            name="fk_room_property_fee_years_scope_room_rooms",
            ondelete="CASCADE",
        ),
        Index(
            "uq_room_property_fee_years_room_year_active",
            "room_id",
            "billing_year",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "ix_room_property_fee_years_scope_year",
            "tenant_id",
            "community_id",
            "billing_year",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_room_property_fee_years_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    room_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    billing_year: Mapped[int] = mapped_column(Integer, nullable=False)
    amount_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)


class RoomCommunicationLog(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    SoftDeleteMixin,
    Base,
):
    """户号沟通记录：每条独立成行，不再拼进 rooms.owner_voice 的 500 字字段。

    rooms.owner_voice 是「业主原声」的单段摘要，容量和语义都不适合承载长期累积的
    沟通历史；这里按条落库，支持单独新增与软删，不覆盖户号主数据。
    """

    __tablename__ = "room_communication_logs"
    __table_args__ = (
        CheckConstraint(
            "char_length(content) BETWEEN 1 AND 500",
            name="room_communication_log_content",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "room_id"],
            ["rooms.tenant_id", "rooms.community_id", "rooms.id"],
            name="fk_room_communication_logs_scope_room_rooms",
            ondelete="CASCADE",
        ),
        Index(
            "ix_room_communication_logs_room_occurred",
            "room_id",
            "occurred_at",
        ),
    )

    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    room_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    content: Mapped[str] = mapped_column(String(500), nullable=False)
    operator_member_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    operator_name: Mapped[str] = mapped_column(String(80), nullable=False)
    occurred_at: Mapped[date] = mapped_column(Date, nullable=False)
