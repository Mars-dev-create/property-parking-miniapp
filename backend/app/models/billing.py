from datetime import date, datetime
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
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    CommunityScopedMixin,
    TenantScopedMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    VersionedMixin,
)


class PropertyFeeBill(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    Base,
):
    __tablename__ = "property_fee_bills"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_property_fee_bills_scope_id",
        ),
        CheckConstraint(
            "billing_year BETWEEN 2000 AND 2100",
            name="property_fee_bill_year",
        ),
        CheckConstraint(
            "billing_period_end >= billing_period_start",
            name="property_fee_bill_period",
        ),
        CheckConstraint(
            "amount_due_cents > 0 AND discount_amount_cents >= 0 "
            "AND amount_payable_cents = amount_due_cents - discount_amount_cents "
            "AND amount_payable_cents >= 0 AND amount_paid_cents >= 0 "
            "AND amount_paid_cents <= amount_payable_cents",
            name="property_fee_bill_amounts",
        ),
        CheckConstraint(
            "status IN ('issued', 'partially_paid', 'paid', 'overdue', 'void')",
            name="property_fee_bill_status",
        ),
        CheckConstraint(
            "jsonb_typeof(pricing_snapshot) = 'object'",
            name="property_fee_bill_pricing_snapshot",
        ),
        CheckConstraint(
            "(status IN ('issued', 'partially_paid', 'paid', 'overdue') "
            "AND issued_at IS NOT NULL AND voided_at IS NULL) OR "
            "(status = 'void' AND voided_at IS NOT NULL)",
            name="property_fee_bill_lifecycle",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "room_id"],
            ["rooms.tenant_id", "rooms.community_id", "rooms.id"],
            name="fk_property_fee_bills_scope_room_rooms",
            ondelete="CASCADE",
        ),
        Index(
            "uq_property_fee_bills_room_period_active",
            "room_id",
            "billing_period_start",
            unique=True,
            postgresql_where=text("status <> 'void'"),
        ),
        Index(
            "ix_property_fee_bills_scope_status_due",
            "tenant_id",
            "community_id",
            "status",
            "due_date",
        ),
        Index(
            "ix_property_fee_bills_scope_year_room_status",
            "tenant_id",
            "community_id",
            "billing_year",
            "room_id",
            "status",
        ),
        Index(
            "ix_property_fee_bills_room_year",
            "room_id",
            "billing_year",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_property_fee_bills_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    room_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    billing_period_start: Mapped[date] = mapped_column(Date, nullable=False)
    billing_period_end: Mapped[date] = mapped_column(Date, nullable=False)
    billing_year: Mapped[int] = mapped_column(Integer, nullable=False)
    amount_due_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)
    discount_amount_cents: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        server_default=text("0"),
    )
    amount_payable_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)
    amount_paid_cents: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        server_default=text("0"),
    )
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        server_default=text("'issued'"),
    )
    pricing_snapshot: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        nullable=False,
    )
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ShopFeeBill(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    Base,
):
    __tablename__ = "shop_fee_bills"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_shop_fee_bills_scope_id",
        ),
        CheckConstraint("billing_year BETWEEN 2000 AND 2100", name="shop_fee_bill_year"),
        CheckConstraint(
            "billing_period_end >= billing_period_start",
            name="shop_fee_bill_period",
        ),
        CheckConstraint(
            "amount_due_cents > 0 AND discount_amount_cents >= 0 "
            "AND amount_payable_cents = amount_due_cents - discount_amount_cents "
            "AND amount_payable_cents >= 0 AND amount_paid_cents >= 0 "
            "AND amount_paid_cents <= amount_payable_cents",
            name="shop_fee_bill_amounts",
        ),
        CheckConstraint(
            "status IN ('issued', 'partially_paid', 'paid', 'overdue', 'void')",
            name="shop_fee_bill_status",
        ),
        CheckConstraint(
            "jsonb_typeof(pricing_snapshot) = 'object'",
            name="shop_fee_bill_pricing_snapshot",
        ),
        CheckConstraint(
            "(status IN ('issued', 'partially_paid', 'paid', 'overdue') "
            "AND issued_at IS NOT NULL AND voided_at IS NULL) OR "
            "(status = 'void' AND voided_at IS NOT NULL)",
            name="shop_fee_bill_lifecycle",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "shop_id"],
            ["shops.tenant_id", "shops.community_id", "shops.id"],
            name="fk_shop_fee_bills_scope_shop_shops",
            ondelete="CASCADE",
        ),
        ExcludeConstraint(
            ("shop_id", "="),
            (text("daterange(billing_period_start, billing_period_end, '[]')"), "&&"),
            using="gist",
            where=text("status <> 'void'"),
            name="ex_shop_fee_bills_shop_period_active",
        ),
        Index(
            "ix_shop_fee_bills_scope_status_due",
            "tenant_id",
            "community_id",
            "status",
            "due_date",
        ),
        Index(
            "ix_shop_fee_bills_scope_year_shop_status",
            "tenant_id",
            "community_id",
            "billing_year",
            "shop_id",
            "status",
        ),
        Index("ix_shop_fee_bills_shop_year", "shop_id", "billing_year"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_shop_fee_bills_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    shop_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    billing_period_start: Mapped[date] = mapped_column(Date, nullable=False)
    billing_period_end: Mapped[date] = mapped_column(Date, nullable=False)
    billing_year: Mapped[int] = mapped_column(Integer, nullable=False)
    amount_due_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)
    discount_amount_cents: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        server_default=text("0"),
    )
    amount_payable_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)
    amount_paid_cents: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        server_default=text("0"),
    )
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        server_default=text("'issued'"),
    )
    pricing_snapshot: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ParkingFeeBill(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    Base,
):
    __tablename__ = "parking_fee_bills"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_parking_fee_bills_scope_id",
        ),
        CheckConstraint(
            "billing_year BETWEEN 2000 AND 2100",
            name="parking_fee_bill_year",
        ),
        CheckConstraint(
            "billing_period_end >= billing_period_start",
            name="parking_fee_bill_period",
        ),
        CheckConstraint(
            "amount_due_cents > 0 AND discount_amount_cents >= 0 "
            "AND amount_payable_cents = amount_due_cents - discount_amount_cents "
            "AND amount_payable_cents >= 0 AND amount_paid_cents >= 0 "
            "AND amount_paid_cents <= amount_payable_cents",
            name="parking_fee_bill_amounts",
        ),
        CheckConstraint(
            "status IN ('issued', 'partially_paid', 'paid', 'overdue', 'void')",
            name="parking_fee_bill_status",
        ),
        CheckConstraint(
            "bill_type IN ('management_fee', 'rent')",
            name="parking_fee_bill_type",
        ),
        CheckConstraint(
            "jsonb_typeof(pricing_snapshot) = 'object'",
            name="parking_fee_bill_pricing_snapshot",
        ),
        CheckConstraint(
            "(status IN ('issued', 'partially_paid', 'paid', 'overdue') "
            "AND issued_at IS NOT NULL AND voided_at IS NULL) OR "
            "(status = 'void' AND voided_at IS NOT NULL)",
            name="parking_fee_bill_lifecycle",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "ledger_id", "space_id"],
            [
                "parking_spaces.tenant_id",
                "parking_spaces.community_id",
                "parking_spaces.ledger_id",
                "parking_spaces.id",
            ],
            name="fk_parking_fee_bills_scope_space_parking_spaces",
            ondelete="CASCADE",
        ),
        ExcludeConstraint(
            ("space_id", "="),
            (text("daterange(billing_period_start, billing_period_end, '[]')"), "&&"),
            using="gist",
            where=text("status <> 'void'"),
            name="ex_parking_fee_bills_space_period_active",
        ),
        Index(
            "ix_parking_fee_bills_scope_status_due",
            "tenant_id",
            "community_id",
            "status",
            "due_date",
        ),
        Index(
            "ix_parking_fee_bills_scope_year_space_status",
            "tenant_id",
            "community_id",
            "billing_year",
            "space_id",
            "status",
        ),
        Index(
            "ix_parking_fee_bills_space_period",
            "space_id",
            "billing_period_start",
            "billing_period_end",
        ),
        Index("ix_parking_fee_bills_ledger_year", "ledger_id", "billing_year"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_parking_fee_bills_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    ledger_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    space_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    billing_period_start: Mapped[date] = mapped_column(Date, nullable=False)
    billing_period_end: Mapped[date] = mapped_column(Date, nullable=False)
    billing_year: Mapped[int] = mapped_column(Integer, nullable=False)
    amount_due_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)
    discount_amount_cents: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        server_default=text("0"),
    )
    amount_payable_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)
    amount_paid_cents: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        server_default=text("0"),
    )
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    bill_type: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        server_default=text("'management_fee'"),
    )
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        server_default=text("'issued'"),
    )
    pricing_snapshot: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Payment(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    Base,
):
    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_payments_scope_id",
        ),
        CheckConstraint("amount_cents <> 0", name="payment_amount_nonzero"),
        CheckConstraint(
            "method IN ('cash', 'bank_transfer', 'wechat', 'other')",
            name="payment_method",
        ),
        CheckConstraint(
            "source IN ('manual', 'reversal')",
            name="payment_source",
        ),
        CheckConstraint(
            "status IN ('succeeded', 'reversed')",
            name="payment_status",
        ),
        CheckConstraint(
            "(source = 'manual' AND amount_cents > 0 AND reverses_payment_id IS NULL) OR "
            "(source = 'reversal' AND amount_cents < 0 AND reverses_payment_id IS NOT NULL)",
            name="payment_source_amount",
        ),
        CheckConstraint(
            "source <> 'reversal' OR char_length(reason) BETWEEN 2 AND 500",
            name="payment_reversal_reason",
        ),
        CheckConstraint(
            "num_nonnulls(property_fee_bill_id, shop_fee_bill_id, "
            "parking_fee_bill_id, utility_record_id) = 1",
            name="payment_exactly_one_bill",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "property_fee_bill_id"],
            [
                "property_fee_bills.tenant_id",
                "property_fee_bills.community_id",
                "property_fee_bills.id",
            ],
            name="fk_payments_scope_property_bill_property_fee_bills",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "shop_fee_bill_id"],
            [
                "shop_fee_bills.tenant_id",
                "shop_fee_bills.community_id",
                "shop_fee_bills.id",
            ],
            name="fk_payments_scope_shop_bill_shop_fee_bills",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "parking_fee_bill_id"],
            [
                "parking_fee_bills.tenant_id",
                "parking_fee_bills.community_id",
                "parking_fee_bills.id",
            ],
            name="fk_payments_scope_parking_bill_parking_fee_bills",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "utility_record_id"],
            [
                "utility_records.tenant_id",
                "utility_records.community_id",
                "utility_records.id",
            ],
            name="fk_payments_scope_utility_record_utility_records",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "proof_file_id"],
            ["files.tenant_id", "files.community_id", "files.id"],
            name="fk_payments_scope_proof_files",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "reverses_payment_id"],
            ["payments.tenant_id", "payments.community_id", "payments.id"],
            name="fk_payments_scope_reversed_payment_payments",
            ondelete="CASCADE",
        ),
        Index(
            "uq_payments_reverses_payment",
            "reverses_payment_id",
            unique=True,
            postgresql_where=text("reverses_payment_id IS NOT NULL"),
        ),
        Index("ix_payments_property_bill_paid_at", "property_fee_bill_id", "paid_at"),
        Index("ix_payments_shop_bill_paid_at", "shop_fee_bill_id", "paid_at"),
        Index("ix_payments_parking_bill_paid_at", "parking_fee_bill_id", "paid_at"),
        Index("ix_payments_utility_record_paid_at", "utility_record_id", "paid_at"),
        Index(
            "uq_payments_proof_file_id",
            "proof_file_id",
            unique=True,
            postgresql_where=text("proof_file_id IS NOT NULL"),
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_payments_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    property_fee_bill_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    shop_fee_bill_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    parking_fee_bill_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    utility_record_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    amount_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)
    method: Mapped[str] = mapped_column(String(24), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'succeeded'"),
    )
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    operator_member_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "group_members.id",
            name="fk_payments_operator_member_id_group_members",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )
    reason: Mapped[str | None] = mapped_column(Text)
    proof_file_id: Mapped[UUID | None] = mapped_column(Uuid)
    reverses_payment_id: Mapped[UUID | None] = mapped_column(Uuid)
    # 收款批次归属：跨年合并缴纳时同批次的多条流水共享该 ID，各自仍绑定一张账单。
    batch_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)


class PaymentBatch(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    CommunityScopedMixin,
    TimestampMixin,
    VersionedMixin,
    Base,
):
    """按户号一次性结清全部欠费的收款批次。

    payments 表的硬约束要求一笔流水只对应一张账单，因此合并缴纳不能压成一条流水：
    批次记录本次实收总额，每张账单仍各自产生一条 payments 行（各自绑定凭证），
    通过 batch_id 归到同一批次，便于对账与整体冲正。
    """

    __tablename__ = "payment_batches"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_payment_batches_scope_id",
        ),
        CheckConstraint("total_amount_cents > 0", name="payment_batch_amount_positive"),
        CheckConstraint(
            "method IN ('cash', 'bank_transfer', 'wechat', 'other')",
            name="payment_batch_method",
        ),
        CheckConstraint(
            "status IN ('succeeded', 'reversed')",
            name="payment_batch_status",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "room_id"],
            ["rooms.tenant_id", "rooms.community_id", "rooms.id"],
            name="fk_payment_batches_scope_room_rooms",
            ondelete="CASCADE",
        ),
        Index("ix_payment_batches_room_paid", "room_id", "paid_at"),
    )

    room_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    total_amount_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)
    method: Mapped[str] = mapped_column(String(20), nullable=False)
    paid_at: Mapped[date] = mapped_column(Date, nullable=False)
    operator_member_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'succeeded'"),
    )
    note: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
        server_default=text("''"),
    )


class PropertyFeeRule(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    CommunityScopedMixin,
    TimestampMixin,
    VersionedMixin,
    Base,
):
    """小区/楼栋/户号三级物业费公式规则。"""

    __tablename__ = "property_fee_rules"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_property_fee_rules_scope_id",
        ),
        CheckConstraint(
            "scope_type IN ('community', 'building', 'room')",
            name="property_fee_rule_scope_type",
        ),
        CheckConstraint(
            "status IN ('active', 'inactive')",
            name="property_fee_rule_status",
        ),
        CheckConstraint(
            "(scope_type = 'community' AND building_id IS NULL AND room_id IS NULL) OR "
            "(scope_type = 'building' AND building_id IS NOT NULL AND room_id IS NULL) OR "
            "(scope_type = 'room' AND building_id IS NULL AND room_id IS NOT NULL)",
            name="property_fee_rule_scope_shape",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "building_id"],
            ["buildings.tenant_id", "buildings.community_id", "buildings.id"],
            name="fk_property_fee_rules_scope_building",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "room_id"],
            ["rooms.tenant_id", "rooms.community_id", "rooms.id"],
            name="fk_property_fee_rules_scope_room",
            ondelete="CASCADE",
        ),
        Index(
            "ix_property_fee_rules_lookup",
            "tenant_id",
            "community_id",
            "scope_type",
            "status",
        ),
    )

    scope_type: Mapped[str] = mapped_column(String(16), nullable=False)
    building_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True, index=True)
    room_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    expression: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default=text("'active'"))
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
