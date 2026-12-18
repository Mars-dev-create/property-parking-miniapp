from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID, uuid5

from pydantic import SecretStr
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.domains.buildings.schemas import BuildingPlanInput
from app.domains.buildings.service import build_preview_fingerprint, generate_units_and_rooms
from app.domains.identity.security import build_identity_protector
from app.domains.organization.invitation_security import (
    INVITATION_CODE_ALPHABET,
    INVITATION_CODE_LENGTH,
    build_invitation_code_manager,
)
from app.domains.parking.schemas import PreviewParkingLedgerRequest
from app.domains.parking.service import preview_parking_ledger
from app.domains.people.security import build_subject_data_protector
from app.domains.shops.security import build_shop_data_protector
from app.domains.vehicles.security import build_vehicle_data_protector
from app.infrastructure.database import DatabaseRuntime
from app.infrastructure.wechat import DEVELOPMENT_PERSONA_CODES
from app.models.audit_outbox import OutboxEvent
from app.models.billing import ParkingFeeBill, PropertyFeeBill, ShopFeeBill
from app.models.buildings import Building, BuildingFloor, BuildingUnit, Room
from app.models.identity_organization import (
    Community,
    Group,
    GroupMember,
    Role,
    Tenant,
    UserProfile,
    UserSubjectBinding,
)
from app.models.invitations import Invitation
from app.models.notifications import Notification
from app.models.parking import (
    ParkingLedger,
    ParkingSpace,
    ParkingSubjectBinding,
    ParkingVehicleBinding,
)
from app.models.people import RoomSubjectBinding, Subject, SubjectContact
from app.models.shops import Shop, ShopSubjectBinding
from app.models.utilities import UtilityMeter, UtilityRecord
from app.models.vehicles import RoomVehicleBinding, Vehicle
from app.models.workspace_persistence import Plan, Subscription

DEMO_NAMESPACE = UUID("2e277bd6-6ff4-5ab8-bf5f-737eec21af43")
DEMO_DATABASE_NAMES = frozenset({"property_parking_h5_demo", "property_parking_h5_test"})
SYSTEM_ROLE_CODES = frozenset(
    {
        "OWNER",
        "GENERAL_MANAGER",
        "MANAGER",
        "CLERK",
        "ACCOUNTANT",
        "SECURITY_CLEANER",
        "UTILITY_WORKER",
        "RESIDENT",
    }
)


def stable_uuid(key: str) -> UUID:
    return uuid5(DEMO_NAMESPACE, key)


def deterministic_invitation_code(case_key: str) -> SecretStr:
    digest = hashlib.sha256(f"h5-demo-invitation:{case_key}".encode()).digest()
    alphabet_length = len(INVITATION_CODE_ALPHABET)
    code = "".join(
        INVITATION_CODE_ALPHABET[byte % alphabet_length] for byte in digest[:INVITATION_CODE_LENGTH]
    )
    return SecretStr(code)


@dataclass(frozen=True)
class CommunityDefinition:
    key: str
    tenant_key: str
    name: str


@dataclass(frozen=True)
class MembershipDefinition:
    persona: str
    tenant_key: str
    group_key: str
    role_code: str
    data_scope_type: str
    data_scope_keys: tuple[str, ...] = ()
    status: str = "active"


TENANTS = {
    "pro": "宏景物业服务（演示）",
    "basic": "安和物业（基础版演示）",
}
COMMUNITIES = (
    CommunityDefinition("jinyun", "pro", "锦云府（演示）"),
    CommunityDefinition("jiangpan", "pro", "江畔里（演示）"),
    CommunityDefinition("basic", "basic", "安和家园（基础版演示）"),
)
PERSONA_NICKNAMES = {
    "owner_pro": "负责人（专业版）",
    "general_manager": "总经理（专业版）",
    "manager_a": "锦云府经理",
    "clerk_building_1": "1号楼文员",
    "accountant_a": "锦云府会计",
    "security_a": "锦云府保洁保安",
    "utility_worker_1": "1号楼水电工",
    "resident_101": "101室业主",
    "owner_basic": "负责人（基础版）",
    "suspended_member": "已停用成员",
    "new_owner": "待初始化负责人",
    "new_member": "待邀请成员",
    "new_team_member": "待邀请班组成员",
}
MEMBERSHIPS = (
    MembershipDefinition("owner_pro", "pro", "pro-all", "OWNER", "TENANT_ALL"),
    MembershipDefinition("general_manager", "pro", "pro-all", "GENERAL_MANAGER", "TENANT_ALL"),
    MembershipDefinition(
        "manager_a", "pro", "jinyun-team", "MANAGER", "COMMUNITY_SET", ("jinyun",)
    ),
    MembershipDefinition(
        "clerk_building_1", "pro", "jinyun-team", "CLERK", "BUILDING_SET", ("jinyun-b1",)
    ),
    MembershipDefinition(
        "accountant_a", "pro", "jinyun-team", "ACCOUNTANT", "COMMUNITY_SET", ("jinyun",)
    ),
    MembershipDefinition(
        "security_a",
        "pro",
        "jinyun-team",
        "SECURITY_CLEANER",
        "COMMUNITY_SET",
        ("jinyun",),
    ),
    MembershipDefinition(
        "utility_worker_1",
        "pro",
        "jinyun-team",
        "UTILITY_WORKER",
        "BUILDING_SET",
        ("jinyun-b1",),
    ),
    MembershipDefinition(
        "resident_101",
        "pro",
        "jinyun-team",
        "RESIDENT",
        "SELF",
        ("jinyun-b1-u1-f1-101",),
    ),
    MembershipDefinition("owner_basic", "basic", "basic-all", "OWNER", "TENANT_ALL"),
    MembershipDefinition(
        "suspended_member",
        "pro",
        "jinyun-team",
        "CLERK",
        "COMMUNITY_SET",
        ("jinyun",),
        "suspended",
    ),
)


def require_safe_demo_settings(settings: Settings) -> str:
    if settings.app_env not in {"development", "test"}:
        raise RuntimeError("H5 demo seed is only allowed in development or test")
    if settings.database_url is None:
        raise RuntimeError("DATABASE_URL is required for H5 demo seed")
    database_url = settings.database_url.get_secret_value()
    parsed = urlsplit(database_url.replace("postgresql+asyncpg://", "postgresql://", 1))
    host = (parsed.hostname or "").lower()
    database_name = parsed.path.lstrip("/")
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise RuntimeError("H5 demo seed requires a loopback PostgreSQL host")
    if database_name not in DEMO_DATABASE_NAMES:
        allowed = ", ".join(sorted(DEMO_DATABASE_NAMES))
        raise RuntimeError(f"H5 demo seed requires a dedicated database named: {allowed}")
    return database_name


async def _upsert_by_id(session: AsyncSession, model, object_id: UUID, values: dict):
    record = await session.get(model, object_id)
    if record is None:
        record = model(id=object_id, **values)
        session.add(record)
    else:
        for key, value in values.items():
            setattr(record, key, value)
    return record


async def _retire_competing_active_meter(
    session: AsyncSession,
    *,
    canonical_meter_id: UUID,
    utility_type: str,
    deactivated_at: datetime,
    room_id: UUID | None = None,
    shop_id: UUID | None = None,
    parking_space_id: UUID | None = None,
) -> None:
    asset_values = {
        UtilityMeter.room_id: room_id,
        UtilityMeter.shop_id: shop_id,
        UtilityMeter.parking_space_id: parking_space_id,
    }
    asset_conditions = [
        column == value for column, value in asset_values.items() if value is not None
    ]
    if len(asset_conditions) != 1:
        raise ValueError("exactly one utility meter asset is required")
    await session.execute(
        update(UtilityMeter)
        .where(
            UtilityMeter.id != canonical_meter_id,
            UtilityMeter.utility_type == utility_type,
            UtilityMeter.status == "active",
            asset_conditions[0],
        )
        .values(status="inactive", deactivated_at=deactivated_at)
    )
    await session.flush()


def _plan_payload(
    *,
    name: str,
    start_floor: int,
    highest_floor: int,
    default_rooms_per_floor: int,
    units: list[dict],
    skipped_floors: list[int] | None = None,
    floor_overrides: list[dict] | None = None,
) -> BuildingPlanInput:
    return BuildingPlanInput.model_validate(
        {
            "name": name,
            "start_floor": start_floor,
            "highest_floor": highest_floor,
            "default_rooms_per_floor": default_rooms_per_floor,
            "numbering_style": "floor_sequence",
            "skipped_floors": skipped_floors or [],
            "units": units,
            "floor_overrides": floor_overrides or [],
        }
    )


BUILDING_PLANS = {
    "jinyun-b1": (
        "jinyun",
        _plan_payload(
            name="1号楼",
            start_floor=1,
            highest_floor=3,
            default_rooms_per_floor=2,
            units=[{"unit_no": 1, "name": "1单元"}],
        ),
    ),
    "jinyun-b2": (
        "jinyun",
        _plan_payload(
            name="2号楼",
            start_floor=-1,
            highest_floor=4,
            default_rooms_per_floor=2,
            units=[
                {"unit_no": 1, "name": "1单元"},
                {"unit_no": 2, "name": "2单元", "default_rooms_per_floor": 3},
            ],
            skipped_floors=[3],
            floor_overrides=[
                {
                    "unit_no": 1,
                    "start_floor": -1,
                    "end_floor": -1,
                    "usage": "equipment",
                    "room_numbers": ["B1-A"],
                },
                {
                    "unit_no": 2,
                    "start_floor": 2,
                    "end_floor": 2,
                    "usage": "residential",
                    "room_numbers": ["201", "202", "205"],
                },
            ],
        ),
    ),
    "jiangpan-b1": (
        "jiangpan",
        _plan_payload(
            name="1号楼",
            start_floor=1,
            highest_floor=2,
            default_rooms_per_floor=2,
            units=[{"unit_no": 1, "name": "1单元"}],
        ),
    ),
    "basic-b1": (
        "basic",
        _plan_payload(
            name="1号楼",
            start_floor=1,
            highest_floor=2,
            default_rooms_per_floor=2,
            units=[{"unit_no": 1, "name": "1单元"}],
        ),
    ),
}


def _generation_config(plan: BuildingPlanInput) -> dict[str, object]:
    return {
        "version": 2,
        "mode": "rules",
        "start_floor": plan.start_floor,
        "highest_floor": plan.highest_floor,
        "default_rooms_per_floor": plan.default_rooms_per_floor,
        "numbering_style": plan.numbering_style,
        "skipped_floors": plan.skipped_floors,
        "excluded_room_numbers": plan.excluded_room_numbers,
        "units": [unit.model_dump(mode="json") for unit in plan.units],
        "floor_overrides": [override.model_dump(mode="json") for override in plan.floor_overrides],
        "preview_fingerprint": build_preview_fingerprint(plan),
    }


async def _seed_building(
    session: AsyncSession,
    *,
    building_key: str,
    community_id: UUID,
    tenant_id: UUID,
    plan: BuildingPlanInput,
) -> dict[str, UUID]:
    building_id = stable_uuid(f"building:{building_key}")
    generated_units = generate_units_and_rooms(plan)
    await _upsert_by_id(
        session,
        Building,
        building_id,
        {
            "tenant_id": tenant_id,
            "community_id": community_id,
            "name": plan.name,
            "unit_count": len(plan.units),
            "start_floor": plan.start_floor,
            "highest_floor": plan.highest_floor,
            "rooms_per_floor": plan.default_rooms_per_floor,
            "generation_config": _generation_config(plan),
            "status": "active",
            "deleted_at": None,
        },
    )
    await session.flush()
    room_ids: dict[str, UUID] = {}
    for generated_unit in generated_units:
        unit_id = stable_uuid(f"building:{building_key}:unit:{generated_unit.unit_no}")
        await _upsert_by_id(
            session,
            BuildingUnit,
            unit_id,
            {
                "tenant_id": tenant_id,
                "community_id": community_id,
                "building_id": building_id,
                "unit_no": generated_unit.unit_no,
                "name": generated_unit.name,
                "sort_order": generated_unit.unit_no,
                "status": "active",
                "deleted_at": None,
            },
        )
        await session.flush()
        for order, generated_floor in enumerate(generated_unit.floors, start=1):
            floor_id = stable_uuid(
                f"building:{building_key}:unit:{generated_unit.unit_no}:floor:{generated_floor.floor_no}"
            )
            await _upsert_by_id(
                session,
                BuildingFloor,
                floor_id,
                {
                    "tenant_id": tenant_id,
                    "community_id": community_id,
                    "building_id": building_id,
                    "unit_id": unit_id,
                    "floor_no": generated_floor.floor_no,
                    "floor_label": generated_floor.floor_label,
                    "usage": generated_floor.usage,
                    "sort_order": order,
                    "status": "active",
                    "deleted_at": None,
                },
            )
            for generated_room in generated_floor.rooms:
                room_id = stable_uuid(
                    "building:"
                    f"{building_key}:unit:{generated_unit.unit_no}:"
                    f"floor:{generated_room.floor_no}:room:{generated_room.room_no}"
                )
                room_key = (
                    f"{building_key}-u{generated_unit.unit_no}-"
                    f"f{generated_room.floor_no}-{generated_room.room_no.lower()}"
                )
                room_ids[room_key] = room_id
                await _upsert_by_id(
                    session,
                    Room,
                    room_id,
                    {
                        "tenant_id": tenant_id,
                        "community_id": community_id,
                        "building_id": building_id,
                        "unit_id": unit_id,
                        "floor_no": generated_room.floor_no,
                        "room_no": generated_room.room_no,
                        "display_name": generated_room.display_name,
                        "position_order": generated_room.position_order,
                        "living_status": "unknown",
                        "room_tags": [],
                        "usage_purpose": "unknown",
                        "status": "active",
                        "deleted_at": None,
                    },
                )
    return room_ids


async def seed_h5_demo(settings: Settings | None = None) -> dict[str, object]:
    current_settings = settings or get_settings()
    database_name = require_safe_demo_settings(current_settings)
    identity_protector = build_identity_protector(current_settings)
    invitation_code_manager = build_invitation_code_manager(current_settings)
    subject_protector = build_subject_data_protector(current_settings)
    shop_protector = build_shop_data_protector(current_settings)
    vehicle_protector = build_vehicle_data_protector(current_settings)
    runtime = DatabaseRuntime(current_settings)
    now = datetime.now(UTC)

    try:
        async with runtime.session_factory() as session:
            async with session.begin():
                roles = {
                    role.code: role
                    for role in (
                        await session.scalars(
                            select(Role).where(
                                Role.code.in_(SYSTEM_ROLE_CODES),
                                Role.is_system.is_(True),
                                Role.deleted_at.is_(None),
                            )
                        )
                    ).all()
                }
                if roles.keys() != SYSTEM_ROLE_CODES:
                    missing = sorted(SYSTEM_ROLE_CODES - roles.keys())
                    raise RuntimeError(f"missing system roles after migration: {missing}")

                users: dict[str, UserProfile] = {}
                for persona in sorted(DEVELOPMENT_PERSONA_CODES):
                    openid = f"h5-dev-{persona}"
                    user = await _upsert_by_id(
                        session,
                        UserProfile,
                        stable_uuid(f"user:{persona}"),
                        {
                            "wechat_openid_hash": identity_protector.hash_identifier(openid),
                            "wechat_openid_ciphertext": identity_protector.encrypt_identifier(
                                openid
                            ),
                            "wechat_unionid_hash": None,
                            "wechat_unionid_ciphertext": None,
                            "nickname": PERSONA_NICKNAMES[persona],
                            "status": "disabled" if persona == "suspended_member" else "active",
                            "deleted_at": None,
                        },
                    )
                    users[persona] = user
                await session.flush()

                tenant_ids = {key: stable_uuid(f"tenant:{key}") for key in TENANTS}
                owner_by_tenant = {"pro": "owner_pro", "basic": "owner_basic"}
                for tenant_key, tenant_name in TENANTS.items():
                    await _upsert_by_id(
                        session,
                        Tenant,
                        tenant_ids[tenant_key],
                        {
                            "name": tenant_name,
                            "owner_user_id": users[owner_by_tenant[tenant_key]].id,
                            "status": "active",
                            "settings_json": {"demo_key": tenant_key},
                            "deleted_at": None,
                        },
                    )
                await session.flush()

                community_ids: dict[str, UUID] = {}
                for definition in COMMUNITIES:
                    community_id = stable_uuid(f"community:{definition.key}")
                    community_ids[definition.key] = community_id
                    await _upsert_by_id(
                        session,
                        Community,
                        community_id,
                        {
                            "tenant_id": tenant_ids[definition.tenant_key],
                            "name": definition.name,
                            "city_code": "110000",
                            "status": "active",
                            "timezone": "Asia/Shanghai",
                            "deleted_at": None,
                        },
                    )
                await session.flush()

                group_definitions = {
                    "pro-all": ("pro", None, "宏景物业全域团队"),
                    "jinyun-team": ("pro", "jinyun", "锦云府运营团队"),
                    "basic-all": ("basic", None, "安和物业全域团队"),
                }
                groups: dict[str, Group] = {}
                for group_key, (tenant_key, community_key, name) in group_definitions.items():
                    group = await _upsert_by_id(
                        session,
                        Group,
                        stable_uuid(f"group:{group_key}"),
                        {
                            "tenant_id": tenant_ids[tenant_key],
                            "primary_community_id": (
                                community_ids[community_key] if community_key else None
                            ),
                            "name": name,
                            "status": "active",
                            "settings_json": {"demo_key": group_key},
                            "deleted_at": None,
                        },
                    )
                    groups[group_key] = group

                trial_plan = await session.scalar(
                    select(Plan).where(Plan.code == "TRIAL", Plan.deleted_at.is_(None))
                )
                if trial_plan is None:
                    raise RuntimeError("TRIAL plan is missing after migration")
                pro_plan = await session.scalar(
                    select(Plan).where(Plan.code == "PROFESSIONAL", Plan.deleted_at.is_(None))
                )
                basic_plan = await session.scalar(
                    select(Plan).where(Plan.code == "BASIC", Plan.deleted_at.is_(None))
                )
                if pro_plan is None or basic_plan is None:
                    raise RuntimeError("BASIC and PROFESSIONAL plans are missing after migration")

                for tenant_key, plan in (("pro", pro_plan), ("basic", basic_plan)):
                    await _upsert_by_id(
                        session,
                        Subscription,
                        stable_uuid(f"subscription:{tenant_key}"),
                        {
                            "tenant_id": tenant_ids[tenant_key],
                            "plan_id": plan.id,
                            "status": "active",
                            "source": "admin",
                            "starts_at": now - timedelta(days=30),
                            "ends_at": now + timedelta(days=365),
                            "grace_ends_at": None,
                            "entitlement_snapshot_json": dict(plan.entitlements_json),
                            "deleted_at": None,
                        },
                    )

                rooms: dict[str, UUID] = {}
                building_ids = {key: stable_uuid(f"building:{key}") for key in BUILDING_PLANS}
                for building_key, (community_key, plan) in BUILDING_PLANS.items():
                    tenant_key = next(
                        item.tenant_key for item in COMMUNITIES if item.key == community_key
                    )
                    rooms.update(
                        await _seed_building(
                            session,
                            building_key=building_key,
                            community_id=community_ids[community_key],
                            tenant_id=tenant_ids[tenant_key],
                            plan=plan,
                        )
                    )
                await session.flush()

                shop_definitions = {
                    "jinyun-self": {
                        "building_key": "jinyun-b1",
                        "shop_no": "A101",
                        "floor_no": 1,
                        "area_sqm": Decimal("86.50"),
                        "business_type": "retail",
                        "operation_status": "self_operated",
                        "status": "active",
                        "remark": "演示自营便利店",
                    },
                    "jinyun-leased": {
                        "building_key": "jinyun-b1",
                        "shop_no": "A102",
                        "floor_no": 1,
                        "area_sqm": Decimal("120.00"),
                        "business_type": "catering",
                        "operation_status": "leased",
                        "status": "active",
                        "remark": "演示出租餐饮商铺",
                    },
                    "jinyun-vacant": {
                        "building_key": None,
                        "shop_no": "S-01",
                        "floor_no": -1,
                        "area_sqm": Decimal("54.20"),
                        "business_type": "service",
                        "operation_status": "vacant",
                        "status": "active",
                        "remark": None,
                    },
                    "jinyun-renovating": {
                        "building_key": "jinyun-b2",
                        "shop_no": "B201",
                        "floor_no": 2,
                        "area_sqm": Decimal("98.00"),
                        "business_type": "office",
                        "operation_status": "renovating",
                        "status": "active",
                        "remark": "演示装修中商铺",
                    },
                }
                shop_ids: dict[str, UUID] = {}
                for shop_key, definition in shop_definitions.items():
                    shop_id = stable_uuid(f"shop:{shop_key}")
                    shop_ids[shop_key] = shop_id
                    await _upsert_by_id(
                        session,
                        Shop,
                        shop_id,
                        {
                            "tenant_id": tenant_ids["pro"],
                            "community_id": community_ids["jinyun"],
                            "building_id": (
                                building_ids[definition["building_key"]]
                                if definition["building_key"]
                                else None
                            ),
                            "shop_no": definition["shop_no"],
                            "floor_no": definition["floor_no"],
                            "area_sqm": definition["area_sqm"],
                            "business_type": definition["business_type"],
                            "operation_status": definition["operation_status"],
                            "remark_ciphertext": (
                                shop_protector.encrypt_remark(SecretStr(definition["remark"]))
                                if definition["remark"]
                                else None
                            ),
                            "status": definition["status"],
                            "deleted_at": None,
                        },
                    )
                await session.flush()

                membership_ids: dict[str, UUID] = {}
                for definition in MEMBERSHIPS:
                    scope_json: dict[str, object] = {}
                    if definition.data_scope_type == "COMMUNITY_SET":
                        scope_json = {
                            "community_ids": [
                                str(community_ids[key]) for key in definition.data_scope_keys
                            ]
                        }
                    elif definition.data_scope_type == "BUILDING_SET":
                        scope_json = {
                            "building_ids": [
                                str(building_ids[key]) for key in definition.data_scope_keys
                            ]
                        }
                    elif definition.data_scope_type == "SELF":
                        scope_json = {}
                    member_id = stable_uuid(
                        f"membership:{definition.persona}:{definition.group_key}"
                    )
                    membership_ids[definition.persona] = member_id
                    await _upsert_by_id(
                        session,
                        GroupMember,
                        member_id,
                        {
                            "tenant_id": tenant_ids[definition.tenant_key],
                            "group_id": groups[definition.group_key].id,
                            "user_id": users[definition.persona].id,
                            "role_id": roles[definition.role_code].id,
                            "data_scope_type": definition.data_scope_type,
                            "data_scope_json": scope_json,
                            "status": definition.status,
                            "left_at": None,
                            "deleted_at": None,
                        },
                    )

                default_scope_by_persona = {
                    "owner_pro": ("pro", "jinyun"),
                    "general_manager": ("pro", "jinyun"),
                    "manager_a": ("pro", "jinyun"),
                    "clerk_building_1": ("pro", "jinyun"),
                    "accountant_a": ("pro", "jinyun"),
                    "security_a": ("pro", "jinyun"),
                    "utility_worker_1": ("pro", "jinyun"),
                    "resident_101": ("pro", "jinyun"),
                    "owner_basic": ("basic", "basic"),
                    "suspended_member": ("pro", "jinyun"),
                }
                for persona, (tenant_key, community_key) in default_scope_by_persona.items():
                    users[persona].default_tenant_id = tenant_ids[tenant_key]
                    users[persona].default_community_id = community_ids[community_key]

                invitation_cases = {
                    "expired": {
                        "code": deterministic_invitation_code("expired"),
                        "created_at": now - timedelta(days=2),
                        "expires_at": now - timedelta(days=1),
                        "max_uses": 1,
                        "used_count": 0,
                        "status": "expired",
                        "last_used_at": None,
                        "revoked_at": None,
                        "revoked_by_user_id": None,
                    },
                    "revoked": {
                        "code": deterministic_invitation_code("revoked"),
                        "created_at": now - timedelta(hours=2),
                        "expires_at": now + timedelta(hours=22),
                        "max_uses": 1,
                        "used_count": 0,
                        "status": "revoked",
                        "last_used_at": None,
                        "revoked_at": now - timedelta(hours=1),
                        "revoked_by_user_id": users["owner_pro"].id,
                    },
                    "consumed": {
                        "code": deterministic_invitation_code("consumed"),
                        "created_at": now - timedelta(hours=2),
                        "expires_at": now + timedelta(hours=22),
                        "max_uses": 1,
                        "used_count": 1,
                        "status": "consumed",
                        "last_used_at": now - timedelta(hours=1),
                        "revoked_at": None,
                        "revoked_by_user_id": None,
                    },
                }
                for case_key, case in invitation_cases.items():
                    protected = invitation_code_manager.protect(case["code"])
                    await _upsert_by_id(
                        session,
                        Invitation,
                        stable_uuid(f"invitation:{case_key}"),
                        {
                            "tenant_id": tenant_ids["pro"],
                            "group_id": groups["jinyun-team"].id,
                            "code_hash": protected.code_hash,
                            "default_role_id": roles["SECURITY_CLEANER"].id,
                            "created_by_user_id": users["owner_pro"].id,
                            "created_at": case["created_at"],
                            "expires_at": case["expires_at"],
                            "max_uses": case["max_uses"],
                            "used_count": case["used_count"],
                            "status": case["status"],
                            "last_used_at": case["last_used_at"],
                            "revoked_at": case["revoked_at"],
                            "revoked_by_user_id": case["revoked_by_user_id"],
                            "deleted_at": None,
                        },
                    )

                owner_room_id = rooms["jinyun-b1-u1-f1-101"]
                resident = await _upsert_by_id(
                    session,
                    Subject,
                    stable_uuid("person:resident-101"),
                    {
                        "tenant_id": tenant_ids["pro"],
                        "subject_type": "individual",
                        "individual_name": "林晓安",
                        "organization_name": None,
                        "credit_code_hash": None,
                        "credit_code_ciphertext": None,
                        "note_ciphertext": subject_protector.encrypt_note(
                            SecretStr("锦云府 1号楼 101 室演示业主")
                        ),
                        "status": "active",
                        "deleted_at": None,
                    },
                )
                await session.flush()
                phone = subject_protector.protect_phone(SecretStr("13800001001"))
                await _upsert_by_id(
                    session,
                    SubjectContact,
                    stable_uuid("person-phone:resident-101"),
                    {
                        "tenant_id": tenant_ids["pro"],
                        "subject_id": resident.id,
                        "contact_type": "phone",
                        "value_hash": phone.phone_hash,
                        "value_ciphertext": phone.phone_ciphertext,
                        "contact_label": "mobile",
                        "is_primary": True,
                        "status": "active",
                        "deleted_at": None,
                    },
                )
                await _upsert_by_id(
                    session,
                    RoomSubjectBinding,
                    stable_uuid("room-person:jinyun-101-primary"),
                    {
                        "tenant_id": tenant_ids["pro"],
                        "community_id": community_ids["jinyun"],
                        "room_id": owner_room_id,
                        "subject_id": resident.id,
                        "relation_type": "primary_owner",
                        "source": "manual",
                        "reviewed_by_member_id": membership_ids["owner_pro"],
                        "started_at": now - timedelta(days=180),
                        "ended_at": None,
                        "status": "active",
                        "deleted_at": None,
                    },
                )
                await _upsert_by_id(
                    session,
                    UserSubjectBinding,
                    stable_uuid("user-subject:resident-101"),
                    {
                        "tenant_id": tenant_ids["pro"],
                        "user_id": users["resident_101"].id,
                        "subject_id": resident.id,
                        "source": "admin",
                        "reviewed_by_member_id": membership_ids["owner_pro"],
                        "status": "active",
                        "deleted_at": None,
                    },
                )
                await _upsert_by_id(
                    session,
                    ShopSubjectBinding,
                    stable_uuid("shop-subject:jinyun-a101-resident-101"),
                    {
                        "tenant_id": tenant_ids["pro"],
                        "community_id": community_ids["jinyun"],
                        "shop_id": shop_ids["jinyun-self"],
                        "subject_id": resident.id,
                        "relation_type": "owner",
                        "is_primary": True,
                        "source": "manual",
                        "reviewed_by_member_id": membership_ids["owner_pro"],
                        "started_at": now - timedelta(days=180),
                        "ended_at": None,
                        "ended_reason": None,
                        "status": "active",
                        "deleted_at": None,
                    },
                )

                resident_parking_ledger_id = stable_uuid("parking-ledger:jinyun-resident-demo")
                resident_parking_space_id = stable_uuid(
                    "parking-space:jinyun-resident-demo:b1-a-101"
                )
                resident_parking_generation = PreviewParkingLedgerRequest(
                    ledger_name="锦云府地下车库（业主演示）",
                    generation_mode="explicit",
                    explicit_spaces=[
                        {
                            "space_no": space_no,
                            "floor_label": "B1",
                            "zone_name": "A区",
                            "position_order": position,
                            "space_type": "normal",
                            "charging_enabled": position == 1,
                        }
                        for position, space_no in enumerate(
                            ("B1-A-101", "B1-A-102"),
                            start=1,
                        )
                    ],
                )
                resident_parking_preview = preview_parking_ledger(resident_parking_generation)
                assert resident_parking_preview.fingerprint is not None
                await _upsert_by_id(
                    session,
                    ParkingLedger,
                    resident_parking_ledger_id,
                    {
                        "tenant_id": tenant_ids["pro"],
                        "community_id": community_ids["jinyun"],
                        "name": "锦云府地下车库（业主演示）",
                        "generation_mode": "explicit",
                        "generation_config_json": resident_parking_generation.model_dump(
                            mode="json",
                            exclude_none=True,
                        ),
                        "preview_fingerprint": resident_parking_preview.fingerprint,
                        "total_spaces": 2,
                        "status": "active",
                        "deleted_at": None,
                    },
                )
                for position, space_no in enumerate(("B1-A-101", "B1-A-102"), start=1):
                    space_id = (
                        resident_parking_space_id
                        if position == 1
                        else stable_uuid("parking-space:jinyun-resident-demo:b1-a-102")
                    )
                    await _upsert_by_id(
                        session,
                        ParkingSpace,
                        space_id,
                        {
                            "tenant_id": tenant_ids["pro"],
                            "community_id": community_ids["jinyun"],
                            "ledger_id": resident_parking_ledger_id,
                            "space_no": space_no,
                            "floor_label": "B1",
                            "zone_name": "A区",
                            "position_order": position,
                            "space_type": "normal",
                            "charging_enabled": position == 1,
                            "mechanical_level": None,
                            "parent_space_id": None,
                            "manually_adjusted": False,
                            "status": "active",
                            "deleted_at": None,
                        },
                    )
                await session.flush()
                await _upsert_by_id(
                    session,
                    ParkingSubjectBinding,
                    stable_uuid("parking-subject:jinyun-b1-a-101-resident-101"),
                    {
                        "tenant_id": tenant_ids["pro"],
                        "community_id": community_ids["jinyun"],
                        "ledger_id": resident_parking_ledger_id,
                        "space_id": resident_parking_space_id,
                        "subject_id": resident.id,
                        "relation_type": "owner",
                        "is_primary": True,
                        "source": "manual",
                        "reviewed_by_member_id": membership_ids["owner_pro"],
                        "started_at": now - timedelta(days=180),
                        "ended_at": None,
                        "ended_reason": None,
                        "status": "active",
                        "deleted_at": None,
                    },
                )

                protected_plate = vehicle_protector.protect_plate_number(SecretStr("京AD01001"))
                vehicle = await _upsert_by_id(
                    session,
                    Vehicle,
                    stable_uuid("vehicle:resident-101"),
                    {
                        "tenant_id": tenant_ids["pro"],
                        "plate_number_hash": protected_plate.plate_number_hash,
                        "plate_number_ciphertext": protected_plate.plate_number_ciphertext,
                        "plate_color": "green",
                        "vehicle_type": "small_car",
                        "brand": "演示新能源车",
                        "status": "active",
                        "deleted_at": None,
                    },
                )
                await session.flush()
                await _upsert_by_id(
                    session,
                    RoomVehicleBinding,
                    stable_uuid("room-vehicle:jinyun-101"),
                    {
                        "tenant_id": tenant_ids["pro"],
                        "community_id": community_ids["jinyun"],
                        "room_id": owner_room_id,
                        "vehicle_id": vehicle.id,
                        "relation_type": "resident",
                        "source": "manual",
                        "reviewed_by_member_id": membership_ids["owner_pro"],
                        "started_at": now - timedelta(days=120),
                        "ended_at": None,
                        "status": "active",
                        "deleted_at": None,
                    },
                )
                await _upsert_by_id(
                    session,
                    ParkingVehicleBinding,
                    stable_uuid("parking-vehicle:jinyun-b1-a-101-resident-101"),
                    {
                        "tenant_id": tenant_ids["pro"],
                        "community_id": community_ids["jinyun"],
                        "ledger_id": resident_parking_ledger_id,
                        "space_id": resident_parking_space_id,
                        "vehicle_id": vehicle.id,
                        "relation_type": "resident",
                        "is_primary": True,
                        "source": "manual",
                        "reviewed_by_member_id": membership_ids["owner_pro"],
                        "started_at": now - timedelta(days=120),
                        "ended_at": None,
                        "ended_reason": None,
                        "status": "active",
                        "deleted_at": None,
                    },
                )

                current_year = now.year
                demo_room_keys = [
                    "jinyun-b1-u1-f1-101",
                    "jinyun-b1-u1-f1-102",
                    "jinyun-b1-u1-f2-201",
                    "jinyun-b1-u1-f2-202",
                ]
                bill_specs = (
                    ("paid", 120000, 120000, date(current_year, 3, 31)),
                    ("partially_paid", 120000, 60000, date(current_year, 3, 31)),
                    ("overdue", 120000, 0, date(current_year, 1, 31)),
                    ("issued", 120000, 0, date(current_year, 12, 31)),
                )
                for room_key, (status, payable, paid, due_date) in zip(
                    demo_room_keys, bill_specs, strict=True
                ):
                    await _upsert_by_id(
                        session,
                        PropertyFeeBill,
                        stable_uuid(f"property-bill:{room_key}:{current_year}"),
                        {
                            "tenant_id": tenant_ids["pro"],
                            "community_id": community_ids["jinyun"],
                            "room_id": rooms[room_key],
                            "billing_period_start": date(current_year, 1, 1),
                            "billing_period_end": date(current_year, 12, 31),
                            "billing_year": current_year,
                            "amount_due_cents": payable,
                            "discount_amount_cents": 0,
                            "amount_payable_cents": payable,
                            "amount_paid_cents": paid,
                            "due_date": due_date,
                            "status": status,
                            "pricing_snapshot": {"source": "h5-demo", "annual_cents": payable},
                            "issued_at": now - timedelta(days=90),
                            "voided_at": None,
                        },
                    )

                await _upsert_by_id(
                    session,
                    ShopFeeBill,
                    stable_uuid(f"shop-bill:jinyun-a101:{current_year}"),
                    {
                        "tenant_id": tenant_ids["pro"],
                        "community_id": community_ids["jinyun"],
                        "shop_id": shop_ids["jinyun-self"],
                        "billing_period_start": date(current_year, 1, 1),
                        "billing_period_end": date(current_year, 12, 31),
                        "billing_year": current_year,
                        "amount_due_cents": 96000,
                        "discount_amount_cents": 0,
                        "amount_payable_cents": 96000,
                        "amount_paid_cents": 48000,
                        "due_date": date(current_year, 3, 31),
                        "status": "partially_paid",
                        "pricing_snapshot": {
                            "source": "h5-demo",
                            "annual_cents": 96000,
                        },
                        "issued_at": now - timedelta(days=90),
                        "voided_at": None,
                    },
                )
                await _upsert_by_id(
                    session,
                    ParkingFeeBill,
                    stable_uuid(f"parking-bill:jinyun-b1-a-101:{current_year}"),
                    {
                        "tenant_id": tenant_ids["pro"],
                        "community_id": community_ids["jinyun"],
                        "ledger_id": resident_parking_ledger_id,
                        "space_id": resident_parking_space_id,
                        "billing_period_start": date(current_year, 1, 1),
                        "billing_period_end": date(current_year, 12, 31),
                        "billing_year": current_year,
                        "amount_due_cents": 72000,
                        "discount_amount_cents": 0,
                        "amount_payable_cents": 72000,
                        "amount_paid_cents": 0,
                        "due_date": date(current_year, 3, 31),
                        "status": "overdue",
                        "pricing_snapshot": {
                            "source": "h5-demo",
                            "annual_cents": 72000,
                        },
                        "issued_at": now - timedelta(days=90),
                        "voided_at": None,
                    },
                )

                water_meter_id = stable_uuid("utility-meter:jinyun-101-water")
                await _retire_competing_active_meter(
                    session,
                    canonical_meter_id=water_meter_id,
                    utility_type="water",
                    room_id=owner_room_id,
                    deactivated_at=now,
                )
                water_meter = await _upsert_by_id(
                    session,
                    UtilityMeter,
                    water_meter_id,
                    {
                        "tenant_id": tenant_ids["pro"],
                        "community_id": community_ids["jinyun"],
                        "room_id": owner_room_id,
                        "shop_id": None,
                        "parking_space_id": None,
                        "utility_type": "water",
                        "meter_kind": "manual",
                        "meter_number": "H5-W-101",
                        "installed_on": date(current_year - 1, 1, 1),
                        "initial_reading": Decimal("100.000"),
                        "status": "active",
                        "deactivated_at": None,
                    },
                )
                await session.flush()
                await _upsert_by_id(
                    session,
                    UtilityRecord,
                    stable_uuid(f"utility-record:jinyun-101-water:{current_year}-1"),
                    {
                        "tenant_id": tenant_ids["pro"],
                        "community_id": community_ids["jinyun"],
                        "room_id": owner_room_id,
                        "shop_id": None,
                        "parking_space_id": None,
                        "meter_id": water_meter.id,
                        "utility_type": "water",
                        "billing_year": current_year,
                        "billing_month": 1,
                        "previous_reading": Decimal("100.000"),
                        "current_reading": Decimal("112.500"),
                        "usage_amount": Decimal("12.500"),
                        "unit_price": Decimal("3.2000"),
                        "amount_payable_cents": 4000,
                        "amount_paid_cents": 0,
                        "due_date": date(current_year, 2, 15),
                        "reading_status": "issued",
                        "pricing_snapshot": {"source": "h5-demo", "unit_price": "3.2000"},
                        "supersedes_id": None,
                        "issued_at": now - timedelta(days=120),
                        "corrected_at": None,
                        "voided_at": None,
                    },
                )

                shop_utility_id = shop_ids["jinyun-self"]
                shop_meter_id = stable_uuid("utility-meter:jinyun-shop-a101-electricity")
                await _retire_competing_active_meter(
                    session,
                    canonical_meter_id=shop_meter_id,
                    utility_type="electricity",
                    shop_id=shop_utility_id,
                    deactivated_at=now,
                )
                shop_meter = await _upsert_by_id(
                    session,
                    UtilityMeter,
                    shop_meter_id,
                    {
                        "tenant_id": tenant_ids["pro"],
                        "community_id": community_ids["jinyun"],
                        "room_id": None,
                        "shop_id": shop_utility_id,
                        "parking_space_id": None,
                        "utility_type": "electricity",
                        "meter_kind": "manual",
                        "meter_number": "H5-E-A101",
                        "installed_on": date(current_year - 1, 1, 1),
                        "initial_reading": Decimal("50.000"),
                        "status": "active",
                        "deactivated_at": None,
                    },
                )
                await session.flush()
                await _upsert_by_id(
                    session,
                    UtilityRecord,
                    stable_uuid(f"utility-record:jinyun-shop-a101:{current_year}-1"),
                    {
                        "tenant_id": tenant_ids["pro"],
                        "community_id": community_ids["jinyun"],
                        "room_id": None,
                        "shop_id": shop_utility_id,
                        "parking_space_id": None,
                        "meter_id": shop_meter.id,
                        "utility_type": "electricity",
                        "billing_year": current_year,
                        "billing_month": 1,
                        "previous_reading": Decimal("50.000"),
                        "current_reading": Decimal("80.000"),
                        "usage_amount": Decimal("30.000"),
                        "unit_price": Decimal("0.8000"),
                        "amount_payable_cents": 2400,
                        "amount_paid_cents": 0,
                        "due_date": date(current_year, 2, 15),
                        "reading_status": "issued",
                        "pricing_snapshot": {"source": "h5-demo", "unit_price": "0.8000"},
                        "supersedes_id": None,
                        "issued_at": now - timedelta(days=120),
                        "corrected_at": None,
                        "voided_at": None,
                    },
                )

                parking_meter_id = stable_uuid("utility-meter:jinyun-b1-a-101-electricity")
                await _retire_competing_active_meter(
                    session,
                    canonical_meter_id=parking_meter_id,
                    utility_type="electricity",
                    parking_space_id=resident_parking_space_id,
                    deactivated_at=now,
                )
                parking_meter = await _upsert_by_id(
                    session,
                    UtilityMeter,
                    parking_meter_id,
                    {
                        "tenant_id": tenant_ids["pro"],
                        "community_id": community_ids["jinyun"],
                        "room_id": None,
                        "shop_id": None,
                        "parking_space_id": resident_parking_space_id,
                        "utility_type": "electricity",
                        "meter_kind": "manual",
                        "meter_number": "H5-E-P-A101",
                        "installed_on": date(current_year - 1, 1, 1),
                        "initial_reading": Decimal("20.000"),
                        "status": "active",
                        "deactivated_at": None,
                    },
                )
                await session.flush()
                await _upsert_by_id(
                    session,
                    UtilityRecord,
                    stable_uuid(f"utility-record:jinyun-parking-a101:{current_year}-1"),
                    {
                        "tenant_id": tenant_ids["pro"],
                        "community_id": community_ids["jinyun"],
                        "room_id": None,
                        "shop_id": None,
                        "parking_space_id": resident_parking_space_id,
                        "meter_id": parking_meter.id,
                        "utility_type": "electricity",
                        "billing_year": current_year,
                        "billing_month": 1,
                        "previous_reading": Decimal("20.000"),
                        "current_reading": Decimal("35.000"),
                        "usage_amount": Decimal("15.000"),
                        "unit_price": Decimal("0.8000"),
                        "amount_payable_cents": 1200,
                        "amount_paid_cents": 0,
                        "due_date": date(current_year, 2, 15),
                        "reading_status": "issued",
                        "pricing_snapshot": {
                            "source": "h5-demo",
                            "unit_price": "0.8000",
                        },
                        "supersedes_id": None,
                        "issued_at": now - timedelta(days=120),
                        "corrected_at": None,
                        "voided_at": None,
                    },
                )

                resident_event = await _upsert_by_id(
                    session,
                    OutboxEvent,
                    stable_uuid("outbox:resident-101-dashboard-ready"),
                    {
                        "tenant_id": tenant_ids["pro"],
                        "community_id": community_ids["jinyun"],
                        "aggregate_type": "resident_dashboard",
                        "aggregate_id": resident.id,
                        "event_type": "resident.dashboard.seeded",
                        "schema_version": 1,
                        "payload_json": {"subject_id": str(resident.id)},
                        "headers_json": {"source": "h5-demo"},
                        "dedup_key": "resident-101-dashboard-ready",
                        "status": "published",
                        "attempt_count": 0,
                        "available_at": now - timedelta(minutes=5),
                        "locked_at": None,
                        "locked_by": None,
                        "published_at": now - timedelta(minutes=4),
                        "last_error_code": None,
                        "last_error_summary": None,
                    },
                )
                await session.flush()
                await _upsert_by_id(
                    session,
                    Notification,
                    stable_uuid("notification:resident-101-dashboard-ready"),
                    {
                        "tenant_id": tenant_ids["pro"],
                        "community_id": community_ids["jinyun"],
                        "user_id": users["resident_101"].id,
                        "notification_type": "system",
                        "title": "业主资料已完成核验",
                        "content_summary": "房屋、商铺和车位关系已同步，可在工作台查看。",
                        "business_type": "resident_dashboard",
                        "business_id": None,
                        "delivery_status": "ready",
                        "read_at": None,
                        "dedup_key": "resident-101-dashboard-ready",
                        "source_event_id": resident_event.id,
                    },
                )

            counts = {
                "users": await session.scalar(select(func.count()).select_from(UserProfile)),
                "tenants": await session.scalar(select(func.count()).select_from(Tenant)),
                "communities": await session.scalar(select(func.count()).select_from(Community)),
                "memberships": await session.scalar(select(func.count()).select_from(GroupMember)),
                "user_subject_bindings": await session.scalar(
                    select(func.count()).select_from(UserSubjectBinding)
                ),
                "buildings": await session.scalar(select(func.count()).select_from(Building)),
                "shops": await session.scalar(select(func.count()).select_from(Shop)),
                "shop_subject_bindings": await session.scalar(
                    select(func.count()).select_from(ShopSubjectBinding)
                ),
                "rooms": await session.scalar(select(func.count()).select_from(Room)),
                "subjects": await session.scalar(select(func.count()).select_from(Subject)),
                "vehicles": await session.scalar(select(func.count()).select_from(Vehicle)),
                "property_fee_bills": await session.scalar(
                    select(func.count()).select_from(PropertyFeeBill)
                ),
                "shop_fee_bills": await session.scalar(
                    select(func.count()).select_from(ShopFeeBill)
                ),
                "parking_ledgers": await session.scalar(
                    select(func.count()).select_from(ParkingLedger)
                ),
                "parking_spaces": await session.scalar(
                    select(func.count()).select_from(ParkingSpace)
                ),
                "parking_subject_bindings": await session.scalar(
                    select(func.count()).select_from(ParkingSubjectBinding)
                ),
                "parking_vehicle_bindings": await session.scalar(
                    select(func.count()).select_from(ParkingVehicleBinding)
                ),
                "parking_fee_bills": await session.scalar(
                    select(func.count()).select_from(ParkingFeeBill)
                ),
                "utility_meters": await session.scalar(
                    select(func.count()).select_from(UtilityMeter)
                ),
                "utility_records": await session.scalar(
                    select(func.count()).select_from(UtilityRecord)
                ),
                "invitations": await session.scalar(select(func.count()).select_from(Invitation)),
                "notifications": await session.scalar(
                    select(func.count()).select_from(Notification)
                ),
            }
            return {
                "schema_version": 1,
                "database": database_name,
                "personas": {
                    persona: {
                        "user_id": str(users[persona].id),
                        "status": users[persona].status,
                    }
                    for persona in sorted(users)
                },
                "tenants": {
                    key: {"id": str(tenant_ids[key]), "name": TENANTS[key]}
                    for key in sorted(TENANTS)
                },
                "communities": {
                    item.key: {"id": str(community_ids[item.key]), "name": item.name}
                    for item in COMMUNITIES
                },
                "invitation_cases": {
                    key: case["code"].get_secret_value()
                    for key, case in sorted(invitation_cases.items())
                },
                "buildings": {
                    key: {"id": str(building_ids[key]), "name": BUILDING_PLANS[key][1].name}
                    for key in sorted(BUILDING_PLANS)
                },
                "shops": {
                    key: {"id": str(value), "shop_no": shop_definitions[key]["shop_no"]}
                    for key, value in sorted(shop_ids.items())
                },
                "parking": {
                    "resident_ledger_id": str(resident_parking_ledger_id),
                    "resident_space_id": str(resident_parking_space_id),
                    "resident_space_no": "B1-A-101",
                },
                "rooms": {key: str(value) for key, value in sorted(rooms.items())},
                "counts": counts,
            }
    finally:
        await runtime.dispose()


def write_manifest(manifest: dict[str, object], output: Path | None) -> None:
    payload = json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True)
    if output is None:
        print(payload)
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(payload + "\n", encoding="utf-8")
    print(json.dumps({"manifest": str(output), "counts": manifest["counts"]}, ensure_ascii=False))


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed the dedicated local H5 demo database")
    parser.add_argument("--manifest", type=Path, help="write a machine-readable manifest")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    args = parse_args(argv)
    manifest = asyncio.run(seed_h5_demo())
    write_manifest(manifest, args.manifest)


if __name__ == "__main__":
    main()
