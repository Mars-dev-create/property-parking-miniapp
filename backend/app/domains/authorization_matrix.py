from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal

PermissionRisk = Literal["low", "medium", "high"]


@dataclass(frozen=True)
class PermissionDefinition:
    code: str
    name: str
    risk_level: PermissionRisk
    entitlement_code: str


SYSTEM_ROLE_NAMES: Mapping[str, str] = MappingProxyType(
    {
        "OWNER": "负责人",
        "GENERAL_MANAGER": "总经理",
        "MANAGER": "经理",
        "CLERK": "文员",
        "ACCOUNTANT": "会计",
        "SECURITY_CLEANER": "保洁/保安",
        "UTILITY_WORKER": "水电工",
        "RESIDENT": "业主",
    }
)

PERMISSION_DEFINITIONS = (
    PermissionDefinition("community.manage", "小区管理", "high", "building.enabled"),
    PermissionDefinition("building.read", "楼栋查看", "low", "building.enabled"),
    PermissionDefinition("building.write", "楼栋编辑", "medium", "building.enabled"),
    PermissionDefinition("room_feature.read", "户号特征查看", "medium", "building.enabled"),
    PermissionDefinition("room_feature.write", "户号特征编辑", "high", "building.enabled"),
    PermissionDefinition(
        "room_feature.statistics",
        "户号特征统计",
        "high",
        "building.enabled",
    ),
    PermissionDefinition("building.delete", "楼栋删除", "high", "building.enabled"),
    PermissionDefinition("parking.read", "车位查看", "low", "parking.enabled"),
    PermissionDefinition("parking.write", "车位编辑", "medium", "parking.enabled"),
    PermissionDefinition("parking.delete", "车位删除", "high", "parking.enabled"),
    PermissionDefinition("shop.read", "商铺查看", "low", "shop.enabled"),
    PermissionDefinition("shop.write", "商铺编辑", "medium", "shop.enabled"),
    PermissionDefinition("shop.delete", "商铺删除", "high", "shop.enabled"),
    PermissionDefinition("statistics.read", "统计查看", "medium", "building.enabled"),
    PermissionDefinition("export.execute", "Excel 导出", "high", "export.enabled"),
    PermissionDefinition("utility_fee.write", "水电费登记", "high", "building.enabled"),
    PermissionDefinition("member.manage", "成员管理", "high", "building.enabled"),
)

SYSTEM_ROLE_ALLOWED_PERMISSIONS: Mapping[str, frozenset[str]] = MappingProxyType(
    {
        "OWNER": frozenset(item.code for item in PERMISSION_DEFINITIONS),
        "GENERAL_MANAGER": frozenset(
            {
                "community.manage",
                "building.read",
                "building.write",
                "parking.read",
                "parking.write",
                "shop.read",
                "shop.write",
                "statistics.read",
                "export.execute",
                "utility_fee.write",
            }
        ),
        "MANAGER": frozenset(
            {
                "building.read",
                "building.write",
                "parking.read",
                "parking.write",
                "shop.read",
                "shop.write",
                "statistics.read",
                "utility_fee.write",
            }
        ),
        "CLERK": frozenset(
            {
                "building.read",
                "building.write",
                "parking.read",
                "shop.read",
                "statistics.read",
                "utility_fee.write",
            }
        ),
        "ACCOUNTANT": frozenset(
            {
                "building.read",
                "parking.read",
                "shop.read",
                "statistics.read",
                "export.execute",
                "utility_fee.write",
            }
        ),
        "SECURITY_CLEANER": frozenset({"building.read", "parking.read", "shop.read"}),
        "UTILITY_WORKER": frozenset(
            {
                "building.read",
                "parking.read",
                "shop.read",
                "statistics.read",
                "utility_fee.write",
            }
        ),
        "RESIDENT": frozenset({"building.read", "parking.read", "shop.read", "statistics.read"}),
    }
)

DERIVED_PERMISSIONS_BY_ROLE: Mapping[str, frozenset[str]] = MappingProxyType(
    {
        "OWNER": frozenset({"property_fee.record", "shop_fee.record", "parking_fee.record"}),
        "GENERAL_MANAGER": frozenset(
            {"property_fee.record", "shop_fee.record", "parking_fee.record"}
        ),
        "MANAGER": frozenset({"property_fee.record", "shop_fee.record", "parking_fee.record"}),
        "CLERK": frozenset({"property_fee.record", "shop_fee.record", "parking_fee.record"}),
        "ACCOUNTANT": frozenset({"property_fee.record", "shop_fee.record", "parking_fee.record"}),
    }
)

PERMISSION_BY_CODE: Mapping[str, PermissionDefinition] = MappingProxyType(
    {item.code: item for item in PERMISSION_DEFINITIONS}
)


def permission_entitlement_code(permission_code: str) -> str:
    definition = PERMISSION_BY_CODE.get(permission_code)
    if definition is not None:
        return definition.entitlement_code
    if permission_code == "property_fee.record":
        return "building.enabled"
    if permission_code == "shop_fee.record":
        return "shop.enabled"
    if permission_code == "parking_fee.record":
        return "parking.enabled"
    raise KeyError(permission_code)


def permission_category(permission_code: str) -> str:
    if permission_code == "community.manage":
        return "组织与小区"
    if permission_code.startswith(("building.", "room_feature.")):
        return "楼栋与户号"
    if permission_code.startswith("shop."):
        return "商铺"
    if permission_code.startswith("parking."):
        return "车位"
    if permission_code in {"statistics.read", "export.execute"}:
        return "统计与导出"
    if permission_code in {
        "utility_fee.write",
        "property_fee.record",
        "shop_fee.record",
        "parking_fee.record",
    }:
        return "费用"
    return "成员"
