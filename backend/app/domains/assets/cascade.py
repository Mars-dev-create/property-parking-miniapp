"""资产删除入口。

资产结构由 PostgreSQL 外键 ``ON DELETE CASCADE`` 清理。文件绑定使用多态
``resource_id``，数据库无法级联，因此删除资产前由应用层删除对应绑定；文件本体
保留用于审计和追溯。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import delete as sa_delete
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.billing import ParkingFeeBill, Payment, PropertyFeeBill, ShopFeeBill
from app.models.buildings import Building, Room
from app.models.files import FileBinding
from app.models.parking import ParkingLedger, ParkingSpace
from app.models.shops import Shop
from app.models.utilities import UtilityRecord


class AssetCascadeBlockedError(RuntimeError):
    """删除资产会牵连必须显式处理的依赖数据时抛出。"""


@dataclass
class CascadeResult:
    deleted_counts: dict[str, int] = field(default_factory=dict)
    shared_subject_ids: list[UUID] = field(default_factory=list)
    shared_vehicle_ids: list[UUID] = field(default_factory=list)

    @property
    def total(self) -> int:
        return sum(self.deleted_counts.values())


async def _ids(session: AsyncSession, statement) -> list[UUID]:
    return list(await session.scalars(statement))


async def _purge_file_bindings(
    session: AsyncSession,
    *,
    tenant_id: UUID,
    community_id: UUID,
    resource_type: str,
    resource_ids: Sequence[UUID],
) -> None:
    unique_ids = list(dict.fromkeys(resource_ids))
    if not unique_ids:
        return
    await session.execute(
        sa_delete(FileBinding).where(
            FileBinding.tenant_id == tenant_id,
            FileBinding.community_id == community_id,
            FileBinding.resource_type == resource_type,
            FileBinding.resource_id.in_(unique_ids),
        )
    )


async def _purge_payment_bindings(
    session: AsyncSession,
    *,
    tenant_id: UUID,
    community_id: UUID,
    payment_ids: Sequence[UUID],
) -> None:
    await _purge_file_bindings(
        session,
        tenant_id=tenant_id,
        community_id=community_id,
        resource_type="payment",
        resource_ids=payment_ids,
    )


async def _purge_building_bindings(session: AsyncSession, building: Building) -> None:
    room_ids = await _ids(
        session,
        select(Room.id).where(
            Room.building_id == building.id,
            Room.tenant_id == building.tenant_id,
            Room.community_id == building.community_id,
        ),
    )
    if not room_ids:
        return
    property_bill_ids = await _ids(
        session,
        select(PropertyFeeBill.id).where(
            PropertyFeeBill.room_id.in_(room_ids),
            PropertyFeeBill.tenant_id == building.tenant_id,
            PropertyFeeBill.community_id == building.community_id,
        ),
    )
    utility_record_ids = await _ids(
        session,
        select(UtilityRecord.id).where(
            UtilityRecord.room_id.in_(room_ids),
            UtilityRecord.tenant_id == building.tenant_id,
            UtilityRecord.community_id == building.community_id,
        ),
    )
    payment_ids = await _ids(
        session,
        select(Payment.id).where(
            Payment.tenant_id == building.tenant_id,
            Payment.community_id == building.community_id,
            or_(
                Payment.property_fee_bill_id.in_(property_bill_ids),
                Payment.utility_record_id.in_(utility_record_ids),
            ),
        ),
    )
    await _purge_payment_bindings(
        session,
        tenant_id=building.tenant_id,
        community_id=building.community_id,
        payment_ids=payment_ids,
    )
    await _purge_file_bindings(
        session,
        tenant_id=building.tenant_id,
        community_id=building.community_id,
        resource_type="utility_record",
        resource_ids=utility_record_ids,
    )


async def _purge_shop_bindings(session: AsyncSession, shop: Shop) -> None:
    bill_ids = await _ids(
        session,
        select(ShopFeeBill.id).where(
            ShopFeeBill.shop_id == shop.id,
            ShopFeeBill.tenant_id == shop.tenant_id,
            ShopFeeBill.community_id == shop.community_id,
        ),
    )
    utility_record_ids = await _ids(
        session,
        select(UtilityRecord.id).where(
            UtilityRecord.shop_id == shop.id,
            UtilityRecord.tenant_id == shop.tenant_id,
            UtilityRecord.community_id == shop.community_id,
        ),
    )
    payment_ids = await _ids(
        session,
        select(Payment.id).where(
            Payment.tenant_id == shop.tenant_id,
            Payment.community_id == shop.community_id,
            or_(
                Payment.shop_fee_bill_id.in_(bill_ids),
                Payment.utility_record_id.in_(utility_record_ids),
            ),
        ),
    )
    await _purge_payment_bindings(
        session,
        tenant_id=shop.tenant_id,
        community_id=shop.community_id,
        payment_ids=payment_ids,
    )
    await _purge_file_bindings(
        session,
        tenant_id=shop.tenant_id,
        community_id=shop.community_id,
        resource_type="utility_record",
        resource_ids=utility_record_ids,
    )
    await _purge_file_bindings(
        session,
        tenant_id=shop.tenant_id,
        community_id=shop.community_id,
        resource_type="shop",
        resource_ids=[shop.id],
    )


async def _purge_parking_bindings(session: AsyncSession, ledger: ParkingLedger) -> None:
    space_ids = await _ids(
        session,
        select(ParkingSpace.id).where(
            ParkingSpace.ledger_id == ledger.id,
            ParkingSpace.tenant_id == ledger.tenant_id,
            ParkingSpace.community_id == ledger.community_id,
        ),
    )
    bill_ids = await _ids(
        session,
        select(ParkingFeeBill.id).where(
            ParkingFeeBill.ledger_id == ledger.id,
            ParkingFeeBill.tenant_id == ledger.tenant_id,
            ParkingFeeBill.community_id == ledger.community_id,
        ),
    )
    utility_record_ids = await _ids(
        session,
        select(UtilityRecord.id).where(
            UtilityRecord.parking_space_id.in_(space_ids),
            UtilityRecord.tenant_id == ledger.tenant_id,
            UtilityRecord.community_id == ledger.community_id,
        ),
    )
    payment_ids = await _ids(
        session,
        select(Payment.id).where(
            Payment.tenant_id == ledger.tenant_id,
            Payment.community_id == ledger.community_id,
            or_(
                Payment.parking_fee_bill_id.in_(bill_ids),
                Payment.utility_record_id.in_(utility_record_ids),
            ),
        ),
    )
    await _purge_payment_bindings(
        session,
        tenant_id=ledger.tenant_id,
        community_id=ledger.community_id,
        payment_ids=payment_ids,
    )
    await _purge_file_bindings(
        session,
        tenant_id=ledger.tenant_id,
        community_id=ledger.community_id,
        resource_type="utility_record",
        resource_ids=utility_record_ids,
    )
    await _purge_file_bindings(
        session,
        tenant_id=ledger.tenant_id,
        community_id=ledger.community_id,
        resource_type="parking",
        resource_ids=space_ids,
    )


async def _delete_asset(session: AsyncSession, asset: object, table: str) -> CascadeResult:
    """删除一个目标资产；关联数据由数据库 FK 级联删除。"""
    await session.delete(asset)
    await session.flush()
    return CascadeResult(deleted_counts={table: 1})


async def delete_building_cascade(
    session: AsyncSession,
    *,
    building: Building,
    unconditional: bool = False,
) -> CascadeResult:
    # 数据库对 shops.building_id 配置了 ON DELETE CASCADE，删除楼栋会连带删除
    # 商铺账单和收款。财务数据不能在楼栋删除路径中被静默清理。
    shop_exists = await session.scalar(
        select(Shop.id)
        .where(
            Shop.building_id == building.id,
            Shop.tenant_id == building.tenant_id,
            Shop.community_id == building.community_id,
            Shop.deleted_at.is_(None),
        )
        .limit(1)
    )
    if shop_exists is not None:
        raise AssetCascadeBlockedError(
            "building still has shops; delete or detach them before deleting the building"
        )
    await _purge_building_bindings(session, building)
    return await _delete_asset(session, building, "buildings")


async def delete_shop_cascade(
    session: AsyncSession,
    *,
    shop: Shop,
    handle_shared: bool = True,
    unconditional: bool = False,
) -> CascadeResult:
    await _purge_shop_bindings(session, shop)
    return await _delete_asset(session, shop, "shops")


async def delete_parking_ledger_cascade(
    session: AsyncSession,
    *,
    ledger: ParkingLedger,
    unconditional: bool = False,
) -> CascadeResult:
    await _purge_parking_bindings(session, ledger)
    return await _delete_asset(session, ledger, "parking_ledgers")
