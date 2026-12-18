from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    Numeric,
    String,
    Text,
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


class Shop(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "shops"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_shops_tenant_community_id",
        ),
        CheckConstraint(
            "char_length(shop_no) BETWEEN 1 AND 32",
            name="shop_number",
        ),
        CheckConstraint(
            "floor_no BETWEEN -20 AND 200 AND floor_no <> 0",
            name="shop_floor_number",
        ),
        CheckConstraint("area_sqm > 0", name="shop_area_sqm"),
        CheckConstraint(
            "business_type IN ('retail', 'catering', 'service', 'office', 'warehouse', 'other')",
            name="shop_business_type",
        ),
        CheckConstraint(
            "operation_status IN ('unverified', 'self_operated', 'leased', 'vacant', 'renovating')",
            name="shop_operation_status",
        ),
        CheckConstraint(
            "status = 'active'",
            name="shop_status",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_shops_scope_communities",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "building_id"],
            ["buildings.tenant_id", "buildings.community_id", "buildings.id"],
            name="fk_shops_scope_building_buildings",
            ondelete="CASCADE",
        ),
        Index(
            "uq_shops_scope_number_active",
            "tenant_id",
            "community_id",
            "shop_no",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "ix_shops_scope_filters",
            "tenant_id",
            "community_id",
            "status",
            "operation_status",
            "business_type",
        ),
        Index("ix_shops_building_floor", "building_id", "floor_no", "shop_no"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_shops_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    building_id: Mapped[UUID | None] = mapped_column(Uuid, nullable=True, index=True)
    shop_no: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    floor_no: Mapped[int] = mapped_column(nullable=False)
    area_sqm: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    business_type: Mapped[str] = mapped_column(String(24), nullable=False)
    operation_status: Mapped[str] = mapped_column(String(24), nullable=False)
    contact_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    contact_phone_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    business_hours: Mapped[str | None] = mapped_column(String(64), nullable=True)
    address: Mapped[str | None] = mapped_column(String(200), nullable=True)
    remark_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )


class ShopSubjectBinding(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "shop_subject_bindings"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_shop_subject_bindings_scope_id",
        ),
        CheckConstraint(
            "relation_type IN ('owner', 'tenant', 'operator', 'contact')",
            name="shop_subject_binding_relation_type",
        ),
        CheckConstraint(
            "source IN ('manual', 'import', 'self_claim')",
            name="shop_subject_binding_source",
        ),
        CheckConstraint(
            "status IN ('active', 'inactive')",
            name="shop_subject_binding_status",
        ),
        CheckConstraint(
            "(status = 'active' AND ended_at IS NULL AND ended_reason IS NULL) OR "
            "(status = 'inactive' AND ended_at IS NOT NULL "
            "AND char_length(ended_reason) BETWEEN 2 AND 500)",
            name="shop_subject_binding_end_state",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "shop_id"],
            ["shops.tenant_id", "shops.community_id", "shops.id"],
            name="fk_shop_subject_bindings_scope_shop_shops",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "subject_id"],
            ["subjects.tenant_id", "subjects.id"],
            name="fk_shop_subject_bindings_tenant_subject_subjects",
            ondelete="RESTRICT",
        ),
        Index("ix_shop_subject_bindings_shop_status", "shop_id", "status"),
        Index("ix_shop_subject_bindings_subject_status", "subject_id", "status"),
        Index(
            "uq_shop_subject_bindings_active_subject",
            "shop_id",
            "subject_id",
            unique=True,
            postgresql_where=text("status = 'active' AND deleted_at IS NULL"),
        ),
        Index(
            "uq_shop_subject_bindings_primary_relation",
            "shop_id",
            "relation_type",
            unique=True,
            postgresql_where=text("is_primary AND status = 'active' AND deleted_at IS NULL"),
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    shop_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    subject_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    relation_type: Mapped[str] = mapped_column(String(24), nullable=False)
    is_primary: Mapped[bool] = mapped_column(nullable=False, server_default=text("false"))
    source: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'manual'"),
    )
    reviewed_by_member_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey(
            "group_members.id",
            name="fk_shop_subject_bindings_reviewed_by_member_id_group_members",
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
