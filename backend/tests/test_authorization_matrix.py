import importlib.util
from pathlib import Path

from app.domains.authorization_matrix import (
    DERIVED_PERMISSIONS_BY_ROLE,
    PERMISSION_BY_CODE,
    PERMISSION_DEFINITIONS,
    SYSTEM_ROLE_ALLOWED_PERMISSIONS,
    SYSTEM_ROLE_NAMES,
    permission_category,
    permission_entitlement_code,
)


def test_authorization_matrix_covers_eight_roles_and_seventeen_permissions() -> None:
    permission_codes = {item.code for item in PERMISSION_DEFINITIONS}

    assert len(SYSTEM_ROLE_NAMES) == 8
    assert len(PERMISSION_DEFINITIONS) == 17
    assert set(SYSTEM_ROLE_ALLOWED_PERMISSIONS) == set(SYSTEM_ROLE_NAMES)
    assert set(PERMISSION_BY_CODE) == permission_codes
    assert SYSTEM_ROLE_ALLOWED_PERMISSIONS["OWNER"] == permission_codes

    for permission_code in permission_codes:
        allowed_roles = {
            role_code
            for role_code, allowed in SYSTEM_ROLE_ALLOWED_PERMISSIONS.items()
            if permission_code in allowed
        }
        assert allowed_roles, f"{permission_code} has no allow case"
        denied_roles = set(SYSTEM_ROLE_NAMES) - allowed_roles
        if not denied_roles:
            assert permission_entitlement_code(permission_code).endswith(".enabled")
        else:
            assert denied_roles


def test_permission_entitlements_cover_future_and_current_modules() -> None:
    assert permission_entitlement_code("community.manage") == "building.enabled"
    assert permission_entitlement_code("building.read") == "building.enabled"
    assert permission_entitlement_code("shop.write") == "shop.enabled"
    assert permission_entitlement_code("parking.delete") == "parking.enabled"
    assert permission_entitlement_code("export.execute") == "export.enabled"
    assert permission_entitlement_code("property_fee.record") == "building.enabled"
    assert permission_entitlement_code("shop_fee.record") == "shop.enabled"
    assert permission_entitlement_code("parking_fee.record") == "parking.enabled"


def test_permission_categories_cover_room_features_and_fee_permissions() -> None:
    assert permission_category("room_feature.read") == "楼栋与户号"
    assert permission_category("statistics.read") == "统计与导出"
    assert permission_category("property_fee.record") == "费用"


def test_community_management_defaults_to_owner_and_general_manager() -> None:
    allowed_roles = {
        role_code
        for role_code, permissions in SYSTEM_ROLE_ALLOWED_PERMISSIONS.items()
        if "community.manage" in permissions
    }
    assert allowed_roles == {"OWNER", "GENERAL_MANAGER"}


def test_room_feature_permissions_default_to_owner_only() -> None:
    for permission_code in {
        "room_feature.read",
        "room_feature.write",
        "room_feature.statistics",
    }:
        allowed_roles = {
            role_code
            for role_code, permissions in SYSTEM_ROLE_ALLOWED_PERMISSIONS.items()
            if permission_code in permissions
        }
        assert allowed_roles == {"OWNER"}


def test_fee_record_permissions_are_derived_and_not_customizable() -> None:
    permission_codes = set(PERMISSION_BY_CODE)
    assert "property_fee.record" not in permission_codes
    assert "shop_fee.record" not in permission_codes
    assert "parking_fee.record" not in permission_codes
    assert set(DERIVED_PERMISSIONS_BY_ROLE) == {
        "OWNER",
        "GENERAL_MANAGER",
        "MANAGER",
        "CLERK",
        "ACCOUNTANT",
    }


def test_initial_migration_uses_the_runtime_matrix_as_its_only_permission_source() -> None:
    revision_path = (
        Path(__file__).parents[1]
        / "alembic"
        / "versions"
        / "20260804_0001_identity_organization.py"
    )
    spec = importlib.util.spec_from_file_location("identity_organization_revision", revision_path)
    assert spec is not None and spec.loader is not None
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)

    assert [
        (item.code, item.name, item.risk_level) for item in PERMISSION_DEFINITIONS
    ] == revision.PERMISSIONS
    assert list(SYSTEM_ROLE_NAMES.items()) == revision.SYSTEM_ROLES
    assert revision.ALLOWED_PERMISSIONS == SYSTEM_ROLE_ALLOWED_PERMISSIONS
