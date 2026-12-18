from datetime import date
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    TenantScopedMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    VersionedMixin,
)


class StatisticsMonthlySnapshot(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    Base,
):
    __tablename__ = "statistics_monthly_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "community_id",
            "asset_type",
            "scope_id",
            "snapshot_month",
            name="uq_statistics_monthly_snapshot",
        ),
        Index(
            "uq_statistics_monthly_snapshot_unscoped",
            "tenant_id",
            "community_id",
            "asset_type",
            "snapshot_month",
            unique=True,
            postgresql_where=text("scope_id IS NULL"),
        ),
        CheckConstraint(
            "asset_type IN ('structure', 'shop', 'parking')",
            name="statistics_monthly_snapshot_asset_type",
        ),
        CheckConstraint(
            "snapshot_month = date_trunc('month', snapshot_month)::date",
            name="statistics_monthly_snapshot_month",
        ),
        CheckConstraint(
            "as_of_date = (date_trunc('month', snapshot_month) + interval '1 month - 1 day')::date",
            name="statistics_monthly_snapshot_as_of_date",
        ),
        CheckConstraint(
            "total_count >= 0 AND primary_count >= 0 AND secondary_count >= 0 "
            "AND ((asset_type IN ('structure', 'shop') "
            "AND primary_count + secondary_count = total_count) "
            "OR (asset_type = 'parking' "
            "AND secondary_count <= primary_count AND primary_count <= total_count))",
            name="statistics_monthly_snapshot_counts",
        ),
        Index(
            "ix_statistics_monthly_snapshot_scope_month",
            "tenant_id",
            "community_id",
            "asset_type",
            "snapshot_month",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_statistics_monthly_snapshots_scope_communities",
            ondelete="CASCADE",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_statistics_monthly_snapshots_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    asset_type: Mapped[str] = mapped_column(String(20), nullable=False)
    scope_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    snapshot_month: Mapped[date] = mapped_column(Date, nullable=False)
    as_of_date: Mapped[date] = mapped_column(Date, nullable=False)
    total_count: Mapped[int] = mapped_column(Integer, nullable=False)
    primary_count: Mapped[int] = mapped_column(Integer, nullable=False)
    secondary_count: Mapped[int] = mapped_column(Integer, nullable=False)
