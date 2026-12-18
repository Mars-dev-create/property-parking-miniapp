from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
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


class UtilityMeter(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, VersionedMixin, Base):
    __tablename__ = "utility_meters"
    __table_args__ = (
        UniqueConstraint("tenant_id", "community_id", "id", name="uq_utility_meters_scope_id"),
        CheckConstraint("utility_type IN ('water', 'electricity')", name="utility_meter_type"),
        CheckConstraint(
            "meter_kind IN ('fixed', 'manual', 'property')",
            name="utility_meter_kind",
        ),
        CheckConstraint(
            "meter_kind = 'property' OR meter_number IS NOT NULL",
            name="utility_meter_number_required",
        ),
        CheckConstraint("initial_reading >= 0", name="utility_meter_initial_reading"),
        CheckConstraint("status IN ('active', 'inactive')", name="utility_meter_status"),
        CheckConstraint(
            "(status = 'active' AND deactivated_at IS NULL) OR "
            "(status = 'inactive' AND deactivated_at IS NOT NULL)",
            name="utility_meter_lifecycle",
        ),
        CheckConstraint(
            "num_nonnulls(room_id, shop_id, parking_space_id) = 1",
            name="utility_meter_exactly_one_asset",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "room_id"],
            ["rooms.tenant_id", "rooms.community_id", "rooms.id"],
            name="fk_utility_meters_scope_room_rooms",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "shop_id"],
            ["shops.tenant_id", "shops.community_id", "shops.id"],
            name="fk_utility_meters_scope_shop_shops",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "parking_space_id"],
            ["parking_spaces.tenant_id", "parking_spaces.community_id", "parking_spaces.id"],
            name="fk_utility_meters_scope_parking_space_parking_spaces",
            ondelete="CASCADE",
        ),
        Index(
            "uq_utility_meters_room_type_active",
            "room_id",
            "utility_type",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
        Index("ix_utility_meters_room_type", "room_id", "utility_type", "installed_on"),
        Index(
            "uq_utility_meters_shop_type_active",
            "shop_id",
            "utility_type",
            unique=True,
            postgresql_where=text("status = 'active' AND shop_id IS NOT NULL"),
        ),
        Index("ix_utility_meters_shop_type", "shop_id", "utility_type", "installed_on"),
        Index(
            "uq_utility_meters_parking_type_active",
            "parking_space_id",
            "utility_type",
            unique=True,
            postgresql_where=text("status = 'active' AND parking_space_id IS NOT NULL"),
        ),
        Index(
            "ix_utility_meters_parking_type",
            "parking_space_id",
            "utility_type",
            "installed_on",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_utility_meters_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    room_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    shop_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    parking_space_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    utility_type: Mapped[str] = mapped_column(String(20), nullable=False)
    meter_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    meter_number: Mapped[str | None] = mapped_column(String(64))
    installed_on: Mapped[date | None] = mapped_column(Date)
    initial_reading: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'active'"))
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UtilityMeterReplacement(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, Base):
    __tablename__ = "utility_meter_replacements"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "community_id", "id", name="uq_utility_meter_replacements_scope_id"
        ),
        CheckConstraint(
            "utility_type IN ('water', 'electricity')", name="utility_replacement_type"
        ),
        CheckConstraint("old_meter_id <> new_meter_id", name="utility_replacement_distinct_meters"),
        CheckConstraint(
            "old_final_reading >= 0 AND new_initial_reading >= 0",
            name="utility_replacement_readings",
        ),
        CheckConstraint("char_length(reason) BETWEEN 2 AND 500", name="utility_replacement_reason"),
        CheckConstraint(
            "num_nonnulls(room_id, shop_id, parking_space_id) = 1",
            name="utility_replacement_exactly_one_asset",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "room_id"],
            ["rooms.tenant_id", "rooms.community_id", "rooms.id"],
            name="fk_utility_replacements_scope_room_rooms",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "shop_id"],
            ["shops.tenant_id", "shops.community_id", "shops.id"],
            name="fk_utility_replacements_scope_shop_shops",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "parking_space_id"],
            ["parking_spaces.tenant_id", "parking_spaces.community_id", "parking_spaces.id"],
            name="fk_utility_replacements_scope_parking_space_parking_spaces",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "old_meter_id"],
            ["utility_meters.tenant_id", "utility_meters.community_id", "utility_meters.id"],
            name="fk_utility_replacements_scope_old_meter",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "new_meter_id"],
            ["utility_meters.tenant_id", "utility_meters.community_id", "utility_meters.id"],
            name="fk_utility_replacements_scope_new_meter",
            ondelete="CASCADE",
        ),
        Index("ix_utility_replacements_room_replaced", "room_id", "replaced_at"),
        Index("ix_utility_replacements_shop_replaced", "shop_id", "replaced_at"),
        Index(
            "ix_utility_replacements_parking_replaced",
            "parking_space_id",
            "replaced_at",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_utility_meter_replacements_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    room_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    shop_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    parking_space_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    utility_type: Mapped[str] = mapped_column(String(20), nullable=False)
    old_meter_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    new_meter_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    old_final_reading: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    new_initial_reading: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    replaced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    operator_member_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "group_members.id",
            name="fk_utility_replacements_operator_member_id_group_members",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )


class UtilityRecord(UUIDPrimaryKeyMixin, TenantScopedMixin, TimestampMixin, VersionedMixin, Base):
    __tablename__ = "utility_records"
    __table_args__ = (
        UniqueConstraint("tenant_id", "community_id", "id", name="uq_utility_records_scope_id"),
        CheckConstraint("utility_type IN ('water', 'electricity')", name="utility_record_type"),
        CheckConstraint("billing_year BETWEEN 2000 AND 2100", name="utility_record_year"),
        CheckConstraint("billing_month BETWEEN 1 AND 12", name="utility_record_month"),
        CheckConstraint(
            "previous_reading >= 0 AND current_reading >= previous_reading "
            "AND usage_amount = current_reading - previous_reading",
            name="utility_record_readings",
        ),
        CheckConstraint(
            "unit_price > 0 AND amount_payable_cents >= 0", name="utility_record_amounts"
        ),
        CheckConstraint(
            "reading_status IN ('issued', 'corrected', 'void')",
            name="utility_record_status",
        ),
        CheckConstraint(
            "amount_paid_cents >= 0 AND amount_paid_cents <= amount_payable_cents",
            name="utility_record_paid_amount",
        ),
        CheckConstraint(
            "num_nonnulls(room_id, shop_id, parking_space_id) = 1",
            name="utility_record_exactly_one_asset",
        ),
        CheckConstraint(
            "jsonb_typeof(pricing_snapshot) = 'object'", name="utility_record_snapshot"
        ),
        CheckConstraint(
            "(reading_status = 'issued' AND issued_at IS NOT NULL "
            "AND corrected_at IS NULL AND voided_at IS NULL) OR "
            "(reading_status = 'corrected' AND issued_at IS NOT NULL "
            "AND corrected_at IS NOT NULL AND voided_at IS NULL) OR "
            "(reading_status = 'void' AND voided_at IS NOT NULL)",
            name="utility_record_lifecycle",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "room_id"],
            ["rooms.tenant_id", "rooms.community_id", "rooms.id"],
            name="fk_utility_records_scope_room_rooms",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "shop_id"],
            ["shops.tenant_id", "shops.community_id", "shops.id"],
            name="fk_utility_records_scope_shop_shops",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "parking_space_id"],
            ["parking_spaces.tenant_id", "parking_spaces.community_id", "parking_spaces.id"],
            name="fk_utility_records_scope_parking_space_parking_spaces",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "meter_id"],
            ["utility_meters.tenant_id", "utility_meters.community_id", "utility_meters.id"],
            name="fk_utility_records_scope_meter",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "supersedes_id"],
            ["utility_records.tenant_id", "utility_records.community_id", "utility_records.id"],
            name="fk_utility_records_scope_supersedes",
            ondelete="CASCADE",
        ),
        Index(
            "uq_utility_records_room_type_period_current",
            "room_id",
            "utility_type",
            "billing_year",
            "billing_month",
            unique=True,
            postgresql_where=text("reading_status NOT IN ('corrected', 'void')"),
        ),
        Index(
            "ix_utility_records_room_period",
            "room_id",
            "utility_type",
            "billing_year",
            "billing_month",
        ),
        Index(
            "ix_utility_records_scope_year_room_status",
            "tenant_id",
            "community_id",
            "billing_year",
            "reading_status",
            "room_id",
        ),
        Index(
            "uq_utility_records_shop_type_period_current",
            "shop_id",
            "utility_type",
            "billing_year",
            "billing_month",
            unique=True,
            postgresql_where=text(
                "reading_status NOT IN ('corrected', 'void') AND shop_id IS NOT NULL"
            ),
        ),
        Index(
            "ix_utility_records_shop_period",
            "shop_id",
            "utility_type",
            "billing_year",
            "billing_month",
        ),
        Index(
            "ix_utility_records_scope_year_shop_status",
            "tenant_id",
            "community_id",
            "billing_year",
            "reading_status",
            "shop_id",
        ),
        Index(
            "uq_utility_records_parking_type_period_current",
            "parking_space_id",
            "utility_type",
            "billing_year",
            "billing_month",
            unique=True,
            postgresql_where=text(
                "reading_status NOT IN ('corrected', 'void') AND parking_space_id IS NOT NULL"
            ),
        ),
        Index(
            "ix_utility_records_parking_period",
            "parking_space_id",
            "utility_type",
            "billing_year",
            "billing_month",
        ),
        Index(
            "ix_utility_records_scope_year_parking_status",
            "tenant_id",
            "community_id",
            "billing_year",
            "reading_status",
            "parking_space_id",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_utility_records_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    room_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    shop_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    parking_space_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    meter_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    utility_type: Mapped[str] = mapped_column(String(20), nullable=False)
    billing_year: Mapped[int] = mapped_column(Integer, nullable=False)
    billing_month: Mapped[int] = mapped_column(Integer, nullable=False)
    previous_reading: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    current_reading: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    usage_amount: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    amount_payable_cents: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("0")
    )
    amount_paid_cents: Mapped[int] = mapped_column(
        BigInteger, nullable=False, server_default=text("0")
    )
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    reading_status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'issued'")
    )
    pricing_snapshot: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    supersedes_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    corrected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
