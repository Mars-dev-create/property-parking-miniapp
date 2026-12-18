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


class ParkingMap(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    Base,
):
    __tablename__ = "parking_maps"
    __table_args__ = (
        UniqueConstraint("tenant_id", "community_id", "id", name="uq_parking_maps_scope_id"),
        CheckConstraint(
            "accuracy IN ('visual', 'calibrated', 'cad')",
            name="parking_map_accuracy",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "ledger_id"],
            ["parking_ledgers.tenant_id", "parking_ledgers.community_id", "parking_ledgers.id"],
            name="fk_parking_maps_scope_ledger",
            ondelete="CASCADE",
        ),
        Index(
            "uq_parking_maps_ledger_floor_zone",
            "ledger_id",
            "floor_no",
            "zone_key",
            unique=True,
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_parking_maps_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    ledger_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    floor_no: Mapped[str] = mapped_column(String(32), nullable=False)
    zone_code: Mapped[str | None] = mapped_column(String(32))
    zone_key: Mapped[str] = mapped_column(String(32), nullable=False, server_default=text("''"))
    accuracy: Mapped[str] = mapped_column(String(20), nullable=False)
    current_published_version_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey(
            "parking_map_versions.id",
            name="fk_parking_maps_current_published_version_id_versions",
            use_alter=True,
        ),
    )


class ParkingMapVersion(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    Base,
):
    __tablename__ = "parking_map_versions"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_parking_map_versions_scope_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "map_id"],
            ["parking_maps.tenant_id", "parking_maps.community_id", "parking_maps.id"],
            name="fk_parking_map_versions_scope_map",
            ondelete="CASCADE",
        ),
        UniqueConstraint("map_id", "version_no", name="uq_parking_map_versions_map_version"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_parking_map_versions_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    map_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    document: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    document_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    published_by: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("user_profiles.id", name="fk_parking_map_versions_published_by_user_profiles"),
        nullable=False,
    )
