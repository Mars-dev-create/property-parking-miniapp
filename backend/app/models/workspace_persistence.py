from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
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


class Plan(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "plans"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'inactive', 'retired')", name="plan_status"),
        CheckConstraint("trial_days >= 0", name="plan_trial_days_nonnegative"),
    )

    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )
    trial_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    price_config_json: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    entitlements_json: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )


class Subscription(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "subscriptions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('trial', 'active', 'grace', 'expired', 'cancelled')",
            name="subscription_status",
        ),
        CheckConstraint(
            "source IN ('trial', 'admin', 'purchase')",
            name="subscription_source",
        ),
        CheckConstraint("ends_at > starts_at", name="subscription_period"),
        CheckConstraint(
            "grace_ends_at IS NULL OR grace_ends_at >= ends_at",
            name="subscription_grace_period",
        ),
        Index(
            "uq_subscriptions_tenant_current",
            "tenant_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL AND status IN ('trial', 'active', 'grace')"),
        ),
        Index("ix_subscriptions_tenant_period", "tenant_id", "starts_at", "ends_at"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_subscriptions_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    plan_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("plans.id", name="fk_subscriptions_plan_id_plans"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    grace_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_order_id: Mapped[UUID | None] = mapped_column(Uuid)
    entitlement_snapshot_json: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )


class SubscriptionOrder(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "subscription_orders"
    __table_args__ = (
        CheckConstraint(
            "billing_cycle IN ('monthly', 'quarterly', 'annual')",
            name="subscription_order_billing_cycle",
        ),
        CheckConstraint(
            "status IN ('pending', 'paid', 'failed', 'expired', 'cancelled', "
            "'refund_pending', 'refunded')",
            name="subscription_order_status",
        ),
        CheckConstraint("amount_cents > 0", name="subscription_order_amount_positive"),
        UniqueConstraint(
            "provider",
            "req_seq_id",
            name="uq_subscription_orders_provider_req_seq",
        ),
        UniqueConstraint(
            "created_by_user_id",
            "idempotency_key",
            name="uq_subscription_orders_creator_idempotency",
        ),
        Index("ix_subscription_orders_tenant_status", "tenant_id", "status"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_subscription_orders_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    plan_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("plans.id", name="fk_subscription_orders_plan_id_plans"),
        nullable=False,
        index=True,
    )
    created_by_user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("user_profiles.id", name="fk_subscription_orders_creator_user_profiles"),
        nullable=False,
        index=True,
    )
    billing_cycle: Mapped[str] = mapped_column(String(16), nullable=False)
    amount_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default=text("'CNY'"))
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'pending'")
    )
    provider: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'huifu'")
    )
    provider_order_id: Mapped[str | None] = mapped_column(String(128))
    provider_transaction_id: Mapped[str | None] = mapped_column(String(128))
    req_seq_id: Mapped[str] = mapped_column(String(64), nullable=False)
    request_date: Mapped[str] = mapped_column(String(8), nullable=False)
    idempotency_key: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    plan_snapshot_json: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    pay_params_json: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure_code: Mapped[str | None] = mapped_column(String(64))
    failure_message: Mapped[str | None] = mapped_column(String(500))


class SubscriptionPaymentEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "subscription_payment_events"
    __table_args__ = (
        UniqueConstraint(
            "provider",
            "event_key",
            name="uq_subscription_payment_events_provider_event",
        ),
        CheckConstraint(
            "trans_stat IN ('S', 'F', 'P', 'I', '')",
            name="subscription_payment_event_trans_stat",
        ),
        Index("ix_subscription_payment_events_order_id", "order_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_subscription_payment_events_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    order_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("subscription_orders.id", name="fk_subscription_payment_events_order_id"),
        nullable=False,
        index=True,
    )
    provider: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'huifu'")
    )
    event_key: Mapped[str] = mapped_column(String(128), nullable=False)
    req_seq_id: Mapped[str] = mapped_column(String(64), nullable=False)
    sign_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    payload_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    trans_stat: Mapped[str] = mapped_column(String(1), nullable=False, server_default=text("''"))
    processed: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    error_code: Mapped[str | None] = mapped_column(String(64))
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SubscriptionRefund(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    Base,
):
    __tablename__ = "subscription_refunds"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'succeeded', 'failed')",
            name="subscription_refund_status",
        ),
        CheckConstraint("amount_cents > 0", name="subscription_refund_amount_positive"),
        UniqueConstraint(
            "provider",
            "req_seq_id",
            name="uq_subscription_refunds_provider_req_seq",
        ),
        UniqueConstraint(
            "created_by_user_id",
            "idempotency_key",
            name="uq_subscription_refunds_creator_idempotency",
        ),
        Index("ix_subscription_refunds_order_id", "order_id"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_subscription_refunds_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    order_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("subscription_orders.id", name="fk_subscription_refunds_order_id"),
        nullable=False,
        index=True,
    )
    created_by_user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("user_profiles.id", name="fk_subscription_refunds_creator_user_profiles"),
        nullable=False,
    )
    provider: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'huifu'")
    )
    req_seq_id: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    provider_refund_id: Mapped[str | None] = mapped_column(String(128))
    amount_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'pending'")
    )
    reason: Mapped[str] = mapped_column(String(200), nullable=False)
    failure_message: Mapped[str | None] = mapped_column(String(500))


class IdempotencyRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "idempotency_records"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "action",
            "idempotency_key",
            name="uq_idempotency_records_user_action_key",
        ),
        CheckConstraint(
            "status IN ('processing', 'succeeded', 'failed')",
            name="idempotency_record_status",
        ),
        CheckConstraint(
            "response_status IS NULL OR response_status BETWEEN 100 AND 599",
            name="idempotency_record_response_status",
        ),
        CheckConstraint(
            "status = 'processing' OR completed_at IS NOT NULL",
            name="idempotency_record_completion",
        ),
        CheckConstraint(
            "char_length(request_fingerprint) = 64 AND request_fingerprint ~ '^[0-9a-f]{64}$'",
            name="idempotency_record_request_fingerprint",
        ),
        CheckConstraint(
            "expires_at > created_at",
            name="idempotency_record_expiry",
        ),
        CheckConstraint(
            "(resource_type IS NULL AND resource_id IS NULL) "
            "OR (resource_type IS NOT NULL AND resource_id IS NOT NULL)",
            name="idempotency_record_resource_reference",
        ),
        Index("ix_idempotency_records_expires_at", "expires_at"),
        Index("ix_idempotency_records_tenant_action", "tenant_id", "action"),
    )

    tenant_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_idempotency_records_tenant_id_tenants"),
        index=True,
    )
    user_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("user_profiles.id", name="fk_idempotency_records_user_id_user_profiles"),
        nullable=False,
        index=True,
    )
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'processing'"),
    )
    resource_type: Mapped[str | None] = mapped_column(String(64))
    resource_id: Mapped[UUID | None] = mapped_column(Uuid)
    response_status: Mapped[int | None] = mapped_column(Integer)
    response_json: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
