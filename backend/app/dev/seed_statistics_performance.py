from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
from collections.abc import Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from urllib.parse import urlparse
from uuid import UUID, uuid5

import asyncpg

from app.domains.buildings.persistence import building_generation_config
from app.domains.buildings.schemas import BuildingPlanInput
from app.domains.buildings.service import generate_units_and_rooms

PERFORMANCE_DATABASE = "property_parking_h5_performance"
NAMESPACE = UUID("b762352f-8708-4b9d-9b4e-e73d2f1a0a72")
BUILDING_COUNT = 20
ROOM_COUNT = 2_000
SHOP_COUNT = 500
PARKING_SPACE_COUNT = 1_000
FEE_YEAR_COUNT = 5
ROOMS_PER_BUILDING = ROOM_COUNT // BUILDING_COUNT
ROOMS_PER_FLOOR = 5


def stable_uuid(value: str) -> UUID:
    return uuid5(NAMESPACE, value)


def performance_building_plan(building_index: int) -> BuildingPlanInput:
    complete_floors, remaining_rooms = divmod(ROOMS_PER_BUILDING, ROOMS_PER_FLOOR)
    highest_floor = complete_floors + bool(remaining_rooms)
    floor_overrides: list[dict[str, object]] = []
    if remaining_rooms:
        floor_overrides.append(
            {
                "unit_no": 1,
                "start_floor": highest_floor,
                "end_floor": highest_floor,
                "usage": "residential",
                "rooms_per_floor": remaining_rooms,
            }
        )
    return BuildingPlanInput(
        name=f"性能{building_index + 1}号楼",
        start_floor=1,
        highest_floor=highest_floor,
        default_rooms_per_floor=ROOMS_PER_FLOOR,
        numbering_style="floor_dash_sequence",
        skipped_floors=[],
        excluded_room_numbers=[],
        units=[
            {
                "unit_no": 1,
                "name": "1单元",
                "default_rooms_per_floor": ROOMS_PER_FLOOR,
            }
        ],
        floor_overrides=floor_overrides,
    )


def performance_building_generation_config(building_index: int) -> dict[str, object]:
    return building_generation_config(performance_building_plan(building_index))


def expected_counts() -> dict[str, int]:
    asset_count = ROOM_COUNT + SHOP_COUNT + PARKING_SPACE_COUNT
    return {
        "buildings": BUILDING_COUNT,
        "building_floors": BUILDING_COUNT * len(performance_building_plan(0).floor_numbers()),
        "rooms": ROOM_COUNT,
        "shops": SHOP_COUNT,
        "parking_spaces": PARKING_SPACE_COUNT,
        "property_fee_bills": ROOM_COUNT * FEE_YEAR_COUNT,
        "shop_fee_bills": SHOP_COUNT * FEE_YEAR_COUNT,
        "parking_fee_bills": PARKING_SPACE_COUNT * FEE_YEAR_COUNT,
        "utility_meters": asset_count,
        "utility_records": asset_count * FEE_YEAR_COUNT,
    }


def require_safe_database_url(database_url: str) -> str:
    parsed = urlparse(database_url.replace("postgresql+asyncpg://", "postgresql://", 1))
    if parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise RuntimeError("statistics performance seed requires a loopback PostgreSQL host")
    if parsed.path.removeprefix("/") != PERFORMANCE_DATABASE:
        raise RuntimeError(
            f"statistics performance seed requires database {PERFORMANCE_DATABASE!r}"
        )
    return database_url


def _bill_state(index: int, payable_cents: int) -> tuple[str, int]:
    selector = index % 4
    if selector == 0:
        return "paid", payable_cents
    if selector == 1:
        return "partially_paid", payable_cents // 2
    if selector == 2:
        return "overdue", 0
    return "issued", 0


async def _copy(
    connection: asyncpg.Connection,
    table: str,
    columns: Sequence[str],
    records: Sequence[tuple[object, ...]],
) -> None:
    if records:
        await connection.copy_records_to_table(table, records=records, columns=list(columns))


async def seed(database_url: str) -> dict[str, object]:
    safe_url = require_safe_database_url(database_url)
    connection = await asyncpg.connect(
        safe_url.replace("postgresql+asyncpg://", "postgresql://", 1)
    )
    now = datetime.now(UTC)
    tenant_id = stable_uuid("tenant")
    community_id = stable_uuid("community")
    user_id = stable_uuid("owner-user")
    ledger_id = stable_uuid("parking-ledger")
    current_year = now.year
    years = tuple(range(current_year - FEE_YEAR_COUNT + 1, current_year + 1))
    expected = expected_counts()
    try:
        existing = await connection.fetchval(
            "SELECT count(*) FROM tenants WHERE id = $1", tenant_id
        )
        if existing:
            actual = {
                table: int(
                    await connection.fetchval(
                        f"SELECT count(*) FROM {table} WHERE tenant_id = $1",  # noqa: S608
                        tenant_id,
                    )
                )
                for table in expected
            }
            if actual != expected:
                raise RuntimeError(
                    "performance database already contains an incomplete seed; "
                    "run the fixed reset script"
                )
            return {
                "database": PERFORMANCE_DATABASE,
                "tenant_id": str(tenant_id),
                "community_id": str(community_id),
                "years": list(years),
                "counts": actual,
                "reused": True,
            }

        async with connection.transaction():
            openid = b"local-statistics-performance-owner"
            await connection.execute(
                """
                INSERT INTO user_profiles (
                    id, wechat_openid_hash, wechat_openid_ciphertext, nickname,
                    status, version, created_at, updated_at
                ) VALUES ($1, $2, $3, $4, 'active', 1, $5, $5)
                """,
                user_id,
                hashlib.sha256(openid).hexdigest(),
                openid,
                "本地性能验收负责人",
                now,
            )
            await connection.execute(
                """
                INSERT INTO tenants (
                    id, name, owner_user_id, status, settings_json,
                    version, created_at, updated_at
                ) VALUES ($1, $2, $3, 'active', $4::jsonb, 1, $5, $5)
                """,
                tenant_id,
                "本地统计性能租户",
                user_id,
                json.dumps({"purpose": "local-statistics-performance"}),
                now,
            )
            await connection.execute(
                """
                INSERT INTO communities (
                    id, tenant_id, name, city_code, status, timezone,
                    version, created_at, updated_at
                ) VALUES ($1, $2, $3, '110000', 'active', 'Asia/Shanghai', 1, $4, $4)
                """,
                community_id,
                tenant_id,
                "本地统计性能小区",
                now,
            )

            building_rows: list[tuple[object, ...]] = []
            unit_rows: list[tuple[object, ...]] = []
            floor_rows: list[tuple[object, ...]] = []
            room_rows: list[tuple[object, ...]] = []
            room_ids: list[UUID] = []
            for building_index in range(BUILDING_COUNT):
                building_id = stable_uuid(f"building:{building_index}")
                unit_id = stable_uuid(f"unit:{building_index}")
                plan = performance_building_plan(building_index)
                generated_unit = generate_units_and_rooms(plan)[0]
                building_rows.append(
                    (
                        building_id,
                        tenant_id,
                        community_id,
                        plan.name,
                        1,
                        plan.start_floor,
                        plan.highest_floor,
                        plan.default_rooms_per_floor,
                        json.dumps(performance_building_generation_config(building_index)),
                        "active",
                        1,
                        now,
                        now,
                    )
                )
                unit_rows.append(
                    (
                        unit_id,
                        tenant_id,
                        community_id,
                        building_id,
                        1,
                        "1单元",
                        1,
                        "active",
                        1,
                        now,
                        now,
                    )
                )
                floor_rows.extend(
                    (
                        stable_uuid(f"floor:{building_index}:{floor.floor_no}"),
                        tenant_id,
                        community_id,
                        building_id,
                        unit_id,
                        floor.floor_no,
                        floor.floor_label,
                        floor.usage,
                        sort_order,
                        "active",
                        1,
                        now,
                        now,
                    )
                    for sort_order, floor in enumerate(generated_unit.floors, start=1)
                )
                for offset in range(ROOMS_PER_BUILDING):
                    floor_no = offset // ROOMS_PER_FLOOR + 1
                    position = offset % ROOMS_PER_FLOOR + 1
                    room_no = f"{floor_no:02d}{position:02d}"
                    room_id = stable_uuid(f"room:{building_index}:{offset}")
                    room_ids.append(room_id)
                    room_rows.append(
                        (
                            room_id,
                            tenant_id,
                            community_id,
                            building_id,
                            unit_id,
                            floor_no,
                            room_no,
                            f"1-{room_no}",
                            position,
                            Decimal("89.50"),
                            ("long_stay", "rented", "vacant", "renovating")[offset % 4],
                            [],
                            "self_use",
                            "active",
                            1,
                            now,
                            now,
                        )
                    )
            await _copy(
                connection,
                "buildings",
                (
                    "id",
                    "tenant_id",
                    "community_id",
                    "name",
                    "unit_count",
                    "start_floor",
                    "highest_floor",
                    "rooms_per_floor",
                    "generation_config",
                    "status",
                    "version",
                    "created_at",
                    "updated_at",
                ),
                building_rows,
            )
            await _copy(
                connection,
                "building_units",
                (
                    "id",
                    "tenant_id",
                    "community_id",
                    "building_id",
                    "unit_no",
                    "name",
                    "sort_order",
                    "status",
                    "version",
                    "created_at",
                    "updated_at",
                ),
                unit_rows,
            )
            await _copy(
                connection,
                "building_floors",
                (
                    "id",
                    "tenant_id",
                    "community_id",
                    "building_id",
                    "unit_id",
                    "floor_no",
                    "floor_label",
                    "usage",
                    "sort_order",
                    "status",
                    "version",
                    "created_at",
                    "updated_at",
                ),
                floor_rows,
            )
            await _copy(
                connection,
                "rooms",
                (
                    "id",
                    "tenant_id",
                    "community_id",
                    "building_id",
                    "unit_id",
                    "floor_no",
                    "room_no",
                    "display_name",
                    "position_order",
                    "area_sqm",
                    "living_status",
                    "room_tags",
                    "usage_purpose",
                    "status",
                    "version",
                    "created_at",
                    "updated_at",
                ),
                room_rows,
            )

            shop_ids: list[UUID] = []
            shop_rows = []
            for index in range(SHOP_COUNT):
                shop_id = stable_uuid(f"shop:{index}")
                shop_ids.append(shop_id)
                shop_rows.append(
                    (
                        shop_id,
                        tenant_id,
                        community_id,
                        stable_uuid(f"building:{index % BUILDING_COUNT}"),
                        f"S{index + 1:04d}",
                        index % 20 + 1,
                        Decimal("72.50"),
                        ("retail", "catering", "service", "office")[index % 4],
                        ("self_operated", "leased", "vacant", "renovating")[index % 4],
                        "active",
                        1,
                        now,
                        now,
                    )
                )
            await _copy(
                connection,
                "shops",
                (
                    "id",
                    "tenant_id",
                    "community_id",
                    "building_id",
                    "shop_no",
                    "floor_no",
                    "area_sqm",
                    "business_type",
                    "operation_status",
                    "status",
                    "version",
                    "created_at",
                    "updated_at",
                ),
                shop_rows,
            )

            await connection.execute(
                """
                INSERT INTO parking_ledgers (
                    id, tenant_id, community_id, name, generation_mode,
                    generation_config_json, preview_fingerprint, total_spaces,
                    status, version, created_at, updated_at
                ) VALUES ($1, $2, $3, $4, 'explicit', $5::jsonb, $6, $7, 'active', 1, $8, $8)
                """,
                ledger_id,
                tenant_id,
                community_id,
                "本地性能车位台账",
                json.dumps({"purpose": "performance"}),
                "0" * 64,
                PARKING_SPACE_COUNT,
                now,
            )
            parking_ids: list[UUID] = []
            parking_rows = []
            for index in range(PARKING_SPACE_COUNT):
                space_id = stable_uuid(f"parking:{index}")
                parking_ids.append(space_id)
                parking_rows.append(
                    (
                        space_id,
                        tenant_id,
                        community_id,
                        ledger_id,
                        f"P{index + 1:04d}",
                        f"B{index // 500 + 1}",
                        f"{chr(65 + index % 5)}区",
                        index % 500 + 1,
                        "normal",
                        index % 8 == 0,
                        False,
                        "active",
                        1,
                        now,
                        now,
                    )
                )
            await _copy(
                connection,
                "parking_spaces",
                (
                    "id",
                    "tenant_id",
                    "community_id",
                    "ledger_id",
                    "space_no",
                    "floor_label",
                    "zone_name",
                    "position_order",
                    "space_type",
                    "charging_enabled",
                    "manually_adjusted",
                    "status",
                    "version",
                    "created_at",
                    "updated_at",
                ),
                parking_rows,
            )

            property_bills = []
            shop_bills = []
            parking_bills = []
            for year in years:
                issued_at = datetime(year, 1, 1, tzinfo=UTC)
                for index, room_id in enumerate(room_ids):
                    month = index % 12 + 1
                    payable = 120_000 + index % 10 * 1_000
                    status, paid = _bill_state(index + year, payable)
                    property_bills.append(
                        (
                            stable_uuid(f"property-bill:{room_id}:{year}"),
                            tenant_id,
                            community_id,
                            room_id,
                            date(year, month, 1),
                            date(year, month, 28),
                            year,
                            payable,
                            0,
                            payable,
                            paid,
                            date(year, month, 28),
                            status,
                            json.dumps({"source": "performance"}),
                            issued_at,
                            1,
                            now,
                            now,
                        )
                    )
                for index, shop_id in enumerate(shop_ids):
                    month = index % 12 + 1
                    payable = 240_000 + index % 10 * 2_000
                    status, paid = _bill_state(index + year, payable)
                    shop_bills.append(
                        (
                            stable_uuid(f"shop-bill:{shop_id}:{year}"),
                            tenant_id,
                            community_id,
                            shop_id,
                            date(year, month, 1),
                            date(year, month, 28),
                            year,
                            payable,
                            0,
                            payable,
                            paid,
                            date(year, month, 28),
                            status,
                            json.dumps({"source": "performance"}),
                            issued_at,
                            1,
                            now,
                            now,
                        )
                    )
                for index, space_id in enumerate(parking_ids):
                    month = index % 12 + 1
                    payable = 36_000 + index % 10 * 500
                    status, paid = _bill_state(index + year, payable)
                    parking_bills.append(
                        (
                            stable_uuid(f"parking-bill:{space_id}:{year}"),
                            tenant_id,
                            community_id,
                            ledger_id,
                            space_id,
                            date(year, month, 1),
                            date(year, month, 28),
                            year,
                            payable,
                            0,
                            payable,
                            paid,
                            date(year, month, 28),
                            status,
                            json.dumps({"source": "performance"}),
                            issued_at,
                            1,
                            now,
                            now,
                        )
                    )
            common_bill_columns = (
                "id",
                "tenant_id",
                "community_id",
            )
            await _copy(
                connection,
                "property_fee_bills",
                common_bill_columns
                + (
                    "room_id",
                    "billing_period_start",
                    "billing_period_end",
                    "billing_year",
                    "amount_due_cents",
                    "discount_amount_cents",
                    "amount_payable_cents",
                    "amount_paid_cents",
                    "due_date",
                    "status",
                    "pricing_snapshot",
                    "issued_at",
                    "version",
                    "created_at",
                    "updated_at",
                ),
                property_bills,
            )
            await _copy(
                connection,
                "shop_fee_bills",
                common_bill_columns
                + (
                    "shop_id",
                    "billing_period_start",
                    "billing_period_end",
                    "billing_year",
                    "amount_due_cents",
                    "discount_amount_cents",
                    "amount_payable_cents",
                    "amount_paid_cents",
                    "due_date",
                    "status",
                    "pricing_snapshot",
                    "issued_at",
                    "version",
                    "created_at",
                    "updated_at",
                ),
                shop_bills,
            )
            await _copy(
                connection,
                "parking_fee_bills",
                common_bill_columns
                + (
                    "ledger_id",
                    "space_id",
                    "billing_period_start",
                    "billing_period_end",
                    "billing_year",
                    "amount_due_cents",
                    "discount_amount_cents",
                    "amount_payable_cents",
                    "amount_paid_cents",
                    "due_date",
                    "status",
                    "pricing_snapshot",
                    "issued_at",
                    "version",
                    "created_at",
                    "updated_at",
                ),
                parking_bills,
            )

            utility_meters = []
            utility_records = []
            assets = (
                [("room", item) for item in room_ids]
                + [("shop", item) for item in shop_ids]
                + [("parking", item) for item in parking_ids]
            )
            for index, (asset_type, asset_id) in enumerate(assets):
                meter_id = stable_uuid(f"meter:{asset_type}:{asset_id}")
                room_id = asset_id if asset_type == "room" else None
                shop_id = asset_id if asset_type == "shop" else None
                parking_id = asset_id if asset_type == "parking" else None
                utility_meters.append(
                    (
                        meter_id,
                        tenant_id,
                        community_id,
                        room_id,
                        shop_id,
                        parking_id,
                        "water",
                        f"PERF-{index + 1:05d}",
                        date(years[0] - 1, 1, 1),
                        Decimal("0.000"),
                        "active",
                        1,
                        now,
                        now,
                    )
                )
                for year in years:
                    month = index % 12 + 1
                    payable = 4_000 + index % 10 * 100
                    paid = payable if (index + year) % 4 == 0 else payable // 2
                    utility_records.append(
                        (
                            stable_uuid(f"utility:{asset_type}:{asset_id}:{year}"),
                            tenant_id,
                            community_id,
                            room_id,
                            shop_id,
                            parking_id,
                            meter_id,
                            "water",
                            year,
                            month,
                            Decimal("0.000"),
                            Decimal("10.000"),
                            Decimal("10.000"),
                            Decimal("4.0000"),
                            payable,
                            paid,
                            date(year, month, 28),
                            "issued",
                            json.dumps({"source": "performance"}),
                            datetime(year, month, 1, tzinfo=UTC),
                            1,
                            now,
                            now,
                        )
                    )
            await _copy(
                connection,
                "utility_meters",
                (
                    "id",
                    "tenant_id",
                    "community_id",
                    "room_id",
                    "shop_id",
                    "parking_space_id",
                    "utility_type",
                    "meter_number",
                    "installed_on",
                    "initial_reading",
                    "status",
                    "version",
                    "created_at",
                    "updated_at",
                ),
                utility_meters,
            )
            await _copy(
                connection,
                "utility_records",
                (
                    "id",
                    "tenant_id",
                    "community_id",
                    "room_id",
                    "shop_id",
                    "parking_space_id",
                    "meter_id",
                    "utility_type",
                    "billing_year",
                    "billing_month",
                    "previous_reading",
                    "current_reading",
                    "usage_amount",
                    "unit_price",
                    "amount_payable_cents",
                    "amount_paid_cents",
                    "due_date",
                    "reading_status",
                    "pricing_snapshot",
                    "issued_at",
                    "version",
                    "created_at",
                    "updated_at",
                ),
                utility_records,
            )

        return {
            "database": PERFORMANCE_DATABASE,
            "tenant_id": str(tenant_id),
            "community_id": str(community_id),
            "years": list(years),
            "counts": expected,
            "reused": False,
        }
    finally:
        await connection.close()


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed the fixed local statistics database")
    parser.add_argument("--database-url", required=True)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    args = parse_args(argv)
    result = asyncio.run(seed(args.database_url))
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
