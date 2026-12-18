"""本地历史资产清理脚本（不可逆，仅在本地演示/测试库手动运行）。

用途：
1. 按资产类型 + ID 显式级联删除资产及其依赖闭包（无条件，不检查欠款/支付/共享引用）。
2. 清扫租户内遗留的 draft/inactive/archived 资产与 draft/calculated 账单/读数。

安全门禁：
- 仅允许 localhost/127.0.0.1 数据库；
- 必须显式传入 --tenant-id（拒绝跨租户范围）与 --yes；
- 单个数据库事务，失败即回滚；执行前后输出表级数量摘要与孤儿检查。

用法：
    uv run python scripts/cleanup_legacy_assets.py \
        --asset-type building --ids <id1,id2> --tenant-id <tenant> --yes
    uv run python scripts/cleanup_legacy_assets.py \
        --asset-type building --sweep --tenant-id <tenant> --yes
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy import select, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import delete as sa_delete  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine  # noqa: E402

from app.models.billing import ParkingFeeBill, Payment, PropertyFeeBill, ShopFeeBill  # noqa: E402
from app.models.buildings import Building  # noqa: E402
from app.models.files import FileBinding  # noqa: E402
from app.models.parking import ParkingLedger  # noqa: E402
from app.models.shops import Shop  # noqa: E402
from app.models.utilities import UtilityRecord  # noqa: E402

SUMMARY_TABLES = (
    "buildings",
    "building_units",
    "building_floors",
    "rooms",
    "shops",
    "parking_ledgers",
    "parking_spaces",
    "parking_maps",
    "parking_map_versions",
    "property_fee_bills",
    "shop_fee_bills",
    "parking_fee_bills",
    "payments",
    "utility_meters",
    "utility_meter_replacements",
    "utility_records",
    "room_subject_bindings",
    "room_vehicle_bindings",
    "shop_subject_bindings",
    "parking_subject_bindings",
    "parking_vehicle_bindings",
    "parking_reservations",
    "room_feature_records",
    "group_resource_scopes",
    "subjects",
    "subject_contacts",
    "user_subject_bindings",
    "vehicles",
    "file_bindings",
    "notifications",
    "outbox_events",
    "audit_logs",
)

LEGACY_ASSET_STATES = ("draft", "inactive", "archived")


def _is_local_database(database_url: str) -> bool:
    if not database_url.startswith("postgresql+asyncpg://"):
        return False
    rest = database_url.split("://", 1)[1]
    host = rest.split("@", 1)[-1].split("/", 1)[0].rsplit(":", 1)[0]
    return host in {"localhost", "127.0.0.1", "::1"}


async def _table_counts(connection, tables: tuple[str, ...]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for table in tables:
        counts[table] = int(await connection.scalar(text(f"SELECT count(*) FROM {table}")) or 0)
    return counts


async def _orphans(connection) -> dict[str, int]:
    checks = {
        "rooms_without_building": (
            "SELECT count(*) FROM rooms r LEFT JOIN buildings b ON b.id = r.building_id "
            "WHERE r.building_id IS NOT NULL AND b.id IS NULL"
        ),
        "bills_without_room": (
            "SELECT count(*) FROM property_fee_bills x LEFT JOIN rooms r ON r.id = x.room_id "
            "WHERE x.room_id IS NOT NULL AND r.id IS NULL"
        ),
        "shop_bills_without_shop": (
            "SELECT count(*) FROM shop_fee_bills x LEFT JOIN shops s ON s.id = x.shop_id "
            "WHERE s.id IS NULL"
        ),
        "parking_bills_without_space": (
            "SELECT count(*) FROM parking_fee_bills x LEFT JOIN parking_spaces sp "
            "ON sp.id = x.space_id WHERE x.space_id IS NOT NULL AND sp.id IS NULL"
        ),
        "payments_without_bill": (
            "SELECT count(*) FROM payments p WHERE p.property_fee_bill_id IS NOT NULL "
            "AND NOT EXISTS (SELECT 1 FROM property_fee_bills b "
            "WHERE b.id = p.property_fee_bill_id)"
        ),
        "readings_without_asset": (
            "SELECT count(*) FROM utility_records u WHERE (u.room_id IS NOT NULL AND NOT EXISTS "
            "(SELECT 1 FROM rooms r WHERE r.id = u.room_id)) OR (u.shop_id IS NOT NULL AND "
            "NOT EXISTS (SELECT 1 FROM shops s WHERE s.id = u.shop_id)) OR "
            "(u.parking_space_id IS NOT NULL AND NOT EXISTS "
            "(SELECT 1 FROM parking_spaces sp WHERE sp.id = u.parking_space_id))"
        ),
    }
    return {name: int(await connection.scalar(text(sql)) or 0) for name, sql in checks.items()}


async def _delete_asset_batch(
    session: AsyncSession,
    model,
    table: str,
    *,
    tenant_id: UUID,
    ids,
) -> int:
    """单条 DELETE 批量删除目标资产，关联闭包交给 PostgreSQL FK CASCADE。"""
    if not ids:
        return 0
    existing = set(
        await session.scalars(
            select(model.id).where(model.tenant_id == tenant_id, model.id.in_(ids))
        )
    )
    if existing != set(ids):
        missing = sorted(str(item) for item in set(ids) - existing)
        raise SystemExit(f"目标范围包含不存在或不属于租户的 {table}: {', '.join(missing)}")
    result = await session.execute(sa_delete(model).where(model.id.in_(ids)))
    return getattr(result, "rowcount", 0) or 0


async def _sweep_legacy_states(session, tenant_id: UUID) -> dict[str, int]:
    """按类型各执行一次批量 DELETE，关联闭包由 PostgreSQL FK CASCADE 清理。"""
    counts: dict[str, int] = {}

    async def add(table: str, result) -> None:
        rowcount = getattr(result, "rowcount", 0) or 0
        if rowcount:
            counts[table] = counts.get(table, 0) + rowcount

    sweep_kinds = (
        (Building, "buildings"),
        (Shop, "shops"),
        (ParkingLedger, "parking_ledgers"),
    )
    for model, kind in sweep_kinds:
        ids = list(
            await session.scalars(
                select(model.id).where(
                    model.tenant_id == tenant_id,
                    model.status.in_(LEGACY_ASSET_STATES),
                    model.deleted_at.is_(None),
                )
            )
        )
        deleted = await _delete_asset_batch(session, model, kind, tenant_id=tenant_id, ids=ids)
        if deleted:
            counts[kind] = deleted

    # 遗留 draft 账单/读数（含缴费与凭证绑定）。
    for bill_model, bill_column in (
        (PropertyFeeBill, "property_fee_bill_id"),
        (ShopFeeBill, "shop_fee_bill_id"),
        (ParkingFeeBill, "parking_fee_bill_id"),
    ):
        bill_ids = list(
            await session.scalars(
                select(bill_model.id).where(
                    bill_model.tenant_id == tenant_id,
                    bill_model.status == "draft",
                )
            )
        )
        if bill_ids:
            payment_ids = list(
                await session.scalars(
                    select(Payment.id).where(getattr(Payment, bill_column).in_(bill_ids))
                )
            )
            if payment_ids:
                await add(
                    "file_bindings",
                    await session.execute(
                        sa_delete(FileBinding).where(
                            FileBinding.resource_type == "payment",
                            FileBinding.resource_id.in_(payment_ids),
                        )
                    ),
                )
            result = await session.execute(
                sa_delete(Payment).where(getattr(Payment, bill_column).in_(bill_ids))
            )
            await add("payments", result)
            result = await session.execute(sa_delete(bill_model).where(bill_model.id.in_(bill_ids)))
            await add(bill_model.__tablename__ or "bills", result)

    record_ids = list(
        await session.scalars(
            select(UtilityRecord.id).where(
                UtilityRecord.tenant_id == tenant_id,
                UtilityRecord.reading_status.in_(("draft", "calculated")),
            )
        )
    )
    if record_ids:
        await add(
            "file_bindings",
            await session.execute(
                sa_delete(FileBinding).where(
                    FileBinding.resource_type == "utility_record",
                    FileBinding.resource_id.in_(record_ids),
                )
            ),
        )
        await add(
            "payments",
            await session.execute(
                sa_delete(Payment).where(Payment.utility_record_id.in_(record_ids))
            ),
        )
        result = await session.execute(
            sa_delete(UtilityRecord).where(UtilityRecord.id.in_(record_ids))
        )
        await add("utility_records", result)

    return counts


async def run(
    database_url: str,
    asset_type: str,
    ids: list[UUID],
    tenant_id: UUID,
    sweep: bool,
) -> int:
    engine = create_async_engine(database_url, pool_pre_ping=True)
    try:
        async with engine.begin() as connection:
            session = AsyncSession(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            before = await _table_counts(connection, SUMMARY_TABLES)
            print("执行前表级数量摘要：")
            for table, count in before.items():
                if count:
                    print(f"  {table}: {count}")

            deleted: dict[str, int] = {}
            if sweep:
                deleted = await _sweep_legacy_states(session, tenant_id)
            elif asset_type == "building":
                deleted["buildings"] = await _delete_asset_batch(
                    session, Building, "buildings", tenant_id=tenant_id, ids=ids
                )
            elif asset_type == "shop":
                deleted["shops"] = await _delete_asset_batch(
                    session, Shop, "shops", tenant_id=tenant_id, ids=ids
                )
            elif asset_type == "parking-ledger":
                deleted["parking_ledgers"] = await _delete_asset_batch(
                    session, ParkingLedger, "parking_ledgers", tenant_id=tenant_id, ids=ids
                )
            else:
                raise SystemExit(f"不支持的资产类型：{asset_type}")

            print("本次删除统计：")
            for table, count in sorted(deleted.items()):
                print(f"  {table}: {count}")
            if not deleted:
                print("  （无删除行）")

            after = await _table_counts(connection, SUMMARY_TABLES)
            orphans = await _orphans(connection)
            print("执行后表级数量摘要（仅列出非零表）：")
            for table, count in after.items():
                if count:
                    print(f"  {table}: {count}")
            print("孤儿检查结果：")
            failed = False
            for name, count in orphans.items():
                mark = "PASS" if count == 0 else "FAIL"
                if count:
                    failed = True
                print(f"  [{mark}] {name}: {count}")
            if failed:
                raise SystemExit("发现孤儿记录，事务回滚")
            await session.flush()
            return 0
    finally:
        await engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--asset-type", required=True, choices=("building", "shop", "parking-ledger")
    )
    parser.add_argument("--ids", default="", help="逗号分隔的资产 ID；--sweep 时可留空")
    parser.add_argument("--tenant-id", required=True, type=UUID)
    parser.add_argument("--database-url", required=True)
    parser.add_argument(
        "--sweep", action="store_true", help="清扫租户内全部遗留状态资产与草稿账单/读数"
    )
    parser.add_argument("--yes", action="store_true", help="确认执行不可逆删除")
    args = parser.parse_args()

    if not args.yes:
        raise SystemExit("拒绝执行：必须显式传入 --yes 确认不可逆删除")
    if not _is_local_database(args.database_url):
        raise SystemExit("拒绝执行：仅允许本地数据库（localhost/127.0.0.1）")

    ids = [UUID(item.strip()) for item in args.ids.split(",") if item.strip()]
    if not args.sweep and not ids:
        raise SystemExit("拒绝执行：--ids 不能为空（跨资产清扫请使用 --sweep）")

    started = datetime.now(UTC).isoformat()
    print(f"开始本地历史清理：{started} asset_type={args.asset_type} ids={ids or 'sweep'}")
    exit_code = asyncio.run(
        run(args.database_url, args.asset_type, ids, args.tenant_id, args.sweep)
    )
    print("清理完成：删除后零孤儿，事务已提交")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
