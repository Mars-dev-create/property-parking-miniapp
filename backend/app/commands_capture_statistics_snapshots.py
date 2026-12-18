"""Capture the single month-end statistics snapshot fact."""

import argparse
import asyncio
import calendar
from dataclasses import dataclass
from datetime import date

from sqlalchemy import Date, and_, case, cast, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.database import get_database_runtime
from app.models import (
    Building,
    Community,
    ParkingLedger,
    ParkingSpace,
    ParkingSubjectBinding,
    ParkingVehicleBinding,
    Room,
    RoomSubjectBinding,
    Shop,
    StatisticsMonthlySnapshot,
)


@dataclass(frozen=True)
class SnapshotCaptureResult:
    month: date
    created: int


def month_bounds(value: str) -> tuple[date, date]:
    try:
        year, month = (int(part) for part in value.split("-", 1))
        last_day = calendar.monthrange(year, month)[1]
    except (TypeError, ValueError, calendar.IllegalMonthError) as error:
        raise ValueError("月份必须使用 YYYY-MM 格式") from error
    if year < 2000 or year > 2100:
        raise ValueError("月份年份必须在 2000 到 2100 之间")
    return date(year, month, 1), date(year, month, last_day)


async def _insert_if_missing(
    session: AsyncSession,
    *,
    values: dict[str, object],
    identity: dict[str, object],
) -> bool:
    if await session.scalar(select(StatisticsMonthlySnapshot.id).filter_by(**identity)) is not None:
        return False
    session.add(StatisticsMonthlySnapshot(**values))
    return True


async def capture_statistics_snapshots(
    session: AsyncSession,
    *,
    snapshot_month: date,
    observed_on: date | None = None,
) -> SnapshotCaptureResult:
    if snapshot_month.day != 1:
        raise ValueError("snapshot_month 必须是月份第一天")
    as_of_date = date(
        snapshot_month.year,
        snapshot_month.month,
        calendar.monthrange(snapshot_month.year, snapshot_month.month)[1],
    )
    if (observed_on or date.today()) != as_of_date:
        raise ValueError("只能在目标月份最后一天生成该月快照，禁止用当前状态回填历史月份")

    created = 0
    communities = (
        await session.execute(
            select(Community.tenant_id, Community.id).where(
                Community.deleted_at.is_(None),
                Community.status == "active",
            )
        )
    ).all()
    for tenant_id, community_id in communities:
        building_ids = (
            await session.execute(
                select(Building.id).where(
                    Building.tenant_id == tenant_id,
                    Building.community_id == community_id,
                    Building.deleted_at.is_(None),
                )
            )
        ).scalars()
        for building_id in building_ids:
            room_filters = (
                Room.tenant_id == tenant_id,
                Room.community_id == community_id,
                Room.building_id == building_id,
                Room.deleted_at.is_(None),
            )
            total_count = int(
                (await session.scalar(select(func.count(Room.id)).where(*room_filters))) or 0
            )
            completed_ids = select(RoomSubjectBinding.room_id).where(
                RoomSubjectBinding.tenant_id == tenant_id,
                RoomSubjectBinding.community_id == community_id,
                RoomSubjectBinding.relation_type.in_(("primary_owner", "co_owner", "tenant")),
                RoomSubjectBinding.status == "active",
                RoomSubjectBinding.deleted_at.is_(None),
                cast(RoomSubjectBinding.started_at, Date) <= as_of_date,
                RoomSubjectBinding.ended_at.is_(None)
                | (cast(RoomSubjectBinding.ended_at, Date) >= as_of_date),
            )
            primary_count = int(
                (
                    await session.scalar(
                        select(func.count(Room.id)).where(
                            *room_filters,
                            Room.id.in_(completed_ids),
                        )
                    )
                )
                or 0
            )
            created += int(
                await _insert_if_missing(
                    session,
                    values={
                        "tenant_id": tenant_id,
                        "community_id": community_id,
                        "asset_type": "structure",
                        "scope_id": building_id,
                        "snapshot_month": snapshot_month,
                        "as_of_date": as_of_date,
                        "total_count": total_count,
                        "primary_count": primary_count,
                        "secondary_count": max(0, total_count - primary_count),
                    },
                    identity={
                        "tenant_id": tenant_id,
                        "community_id": community_id,
                        "asset_type": "structure",
                        "scope_id": building_id,
                        "snapshot_month": snapshot_month,
                    },
                )
            )

        shop_rows = (
            await session.execute(
                select(
                    Shop.building_id,
                    func.count(Shop.id),
                    func.sum(case((Shop.operation_status == "leased", 1), else_=0)),
                )
                .where(
                    Shop.tenant_id == tenant_id,
                    Shop.community_id == community_id,
                    Shop.status == "active",
                    Shop.operation_status != "closed",
                    Shop.deleted_at.is_(None),
                )
                .group_by(Shop.building_id)
            )
        ).all()
        for scope_id, total_count, primary_count in shop_rows:
            total = int(total_count or 0)
            leased = int(primary_count or 0)
            created += int(
                await _insert_if_missing(
                    session,
                    values={
                        "tenant_id": tenant_id,
                        "community_id": community_id,
                        "asset_type": "shop",
                        "scope_id": scope_id,
                        "snapshot_month": snapshot_month,
                        "as_of_date": as_of_date,
                        "total_count": total,
                        "primary_count": leased,
                        "secondary_count": max(0, total - leased),
                    },
                    identity={
                        "tenant_id": tenant_id,
                        "community_id": community_id,
                        "asset_type": "shop",
                        "scope_id": scope_id,
                        "snapshot_month": snapshot_month,
                    },
                )
            )

        parking_rows = (
            await session.execute(
                select(
                    ParkingSpace.ledger_id,
                    func.count(func.distinct(ParkingSpace.id)),
                    func.count(
                        func.distinct(
                            case(
                                (
                                    or_(
                                        exists(
                                            select(1).where(
                                                ParkingSubjectBinding.space_id == ParkingSpace.id,
                                                ParkingSubjectBinding.tenant_id
                                                == ParkingSpace.tenant_id,
                                                ParkingSubjectBinding.community_id
                                                == ParkingSpace.community_id,
                                                ParkingSubjectBinding.status == "active",
                                                ParkingSubjectBinding.deleted_at.is_(None),
                                            )
                                        ),
                                        exists(
                                            select(1).where(
                                                ParkingVehicleBinding.space_id == ParkingSpace.id,
                                                ParkingVehicleBinding.tenant_id
                                                == ParkingSpace.tenant_id,
                                                ParkingVehicleBinding.community_id
                                                == ParkingSpace.community_id,
                                                ParkingVehicleBinding.status == "active",
                                                ParkingVehicleBinding.deleted_at.is_(None),
                                            )
                                        ),
                                    ),
                                    ParkingSpace.id,
                                ),
                                else_=None,
                            )
                        )
                    ),
                    func.count(
                        func.distinct(
                            case(
                                (
                                    or_(
                                        exists(
                                            select(1).where(
                                                ParkingSubjectBinding.space_id == ParkingSpace.id,
                                                ParkingSubjectBinding.tenant_id
                                                == ParkingSpace.tenant_id,
                                                ParkingSubjectBinding.community_id
                                                == ParkingSpace.community_id,
                                                ParkingSubjectBinding.is_primary.is_(True),
                                                ParkingSubjectBinding.relation_type.in_(
                                                    ("tenant", "user")
                                                ),
                                                ParkingSubjectBinding.status == "active",
                                                ParkingSubjectBinding.deleted_at.is_(None),
                                            )
                                        ),
                                        exists(
                                            select(1).where(
                                                ParkingVehicleBinding.space_id == ParkingSpace.id,
                                                ParkingVehicleBinding.tenant_id
                                                == ParkingSpace.tenant_id,
                                                ParkingVehicleBinding.community_id
                                                == ParkingSpace.community_id,
                                                ParkingVehicleBinding.is_primary.is_(True),
                                                ParkingVehicleBinding.status == "active",
                                                ParkingVehicleBinding.deleted_at.is_(None),
                                            )
                                        ),
                                    ),
                                    ParkingSpace.id,
                                ),
                                else_=None,
                            )
                        )
                    ),
                )
                .select_from(ParkingSpace)
                .join(
                    ParkingLedger,
                    and_(
                        ParkingLedger.id == ParkingSpace.ledger_id,
                        ParkingLedger.tenant_id == ParkingSpace.tenant_id,
                        ParkingLedger.community_id == ParkingSpace.community_id,
                    ),
                )
                .where(
                    ParkingSpace.tenant_id == tenant_id,
                    ParkingSpace.community_id == community_id,
                    ParkingSpace.status == "active",
                    ParkingSpace.deleted_at.is_(None),
                    ParkingLedger.status == "active",
                    ParkingLedger.deleted_at.is_(None),
                )
                .group_by(ParkingSpace.ledger_id)
            )
        ).all()
        for scope_id, total_count, primary_count, secondary_count in parking_rows:
            created += int(
                await _insert_if_missing(
                    session,
                    values={
                        "tenant_id": tenant_id,
                        "community_id": community_id,
                        "asset_type": "parking",
                        "scope_id": scope_id,
                        "snapshot_month": snapshot_month,
                        "as_of_date": as_of_date,
                        "total_count": int(total_count or 0),
                        "primary_count": int(primary_count or 0),
                        "secondary_count": int(secondary_count or 0),
                    },
                    identity={
                        "tenant_id": tenant_id,
                        "community_id": community_id,
                        "asset_type": "parking",
                        "scope_id": scope_id,
                        "snapshot_month": snapshot_month,
                    },
                )
            )
    await session.commit()
    return SnapshotCaptureResult(month=snapshot_month, created=created)


async def _run(month: str) -> SnapshotCaptureResult:
    snapshot_month, _ = month_bounds(month)
    runtime = get_database_runtime()
    async with runtime.session_factory() as session:
        return await capture_statistics_snapshots(session, snapshot_month=snapshot_month)


def main() -> None:
    parser = argparse.ArgumentParser(description="Capture month-end statistics snapshots")
    parser.add_argument("--month", required=True, help="Snapshot month in YYYY-MM format")
    args = parser.parse_args()
    result = asyncio.run(_run(args.month))
    print(f"captured month={result.month.isoformat()} created={result.created}")


if __name__ == "__main__":
    main()
