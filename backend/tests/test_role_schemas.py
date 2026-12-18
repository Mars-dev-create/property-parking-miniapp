from uuid import UUID

import pytest
from pydantic import ValidationError

from app.domains.organization.member_schemas import UpdateMemberRequest
from app.domains.organization.role_schemas import CreateRoleRequest
from app.domains.organization.role_service import custom_role_code


def test_role_text_is_normalized_before_length_validation() -> None:
    payload = CreateRoleRequest(
        name="  楼栋   协管  ",
        reason="  新增   细分岗位  ",
        permissions={f"permission.{index}": index % 2 == 0 for index in range(14)},
    )

    assert payload.name == "楼栋 协管"
    assert payload.reason == "新增 细分岗位"

    with pytest.raises(ValidationError):
        CreateRoleRequest(
            name="       ",
            reason="新增角色",
            permissions={f"permission.{index}": False for index in range(14)},
        )


def test_custom_role_code_is_stable_and_nonsemantic() -> None:
    role_id = UUID("11111111-2222-4333-8444-555555555555")

    assert custom_role_code(role_id) == "CUSTOM_1111111122224333"


def test_member_scope_contract_rejects_client_selected_self_resources() -> None:
    building_id = UUID("11111111-1111-4111-8111-111111111111")
    community_id = UUID("22222222-2222-4222-8222-222222222222")

    building_scope = UpdateMemberRequest(
        version=1,
        role_code="clerk",
        data_scope_type="BUILDING_SET",
        building_ids=[building_id, building_id],
        status="active",
        reason="限定负责楼栋",
    )
    assert building_scope.role_code == "CLERK"
    assert building_scope.building_ids == [building_id]

    with pytest.raises(ValidationError):
        UpdateMemberRequest(
            version=1,
            role_code="RESIDENT",
            data_scope_type="SELF",
            community_ids=[community_id],
            status="active",
            reason="尝试扩展本人范围",
        )

    with pytest.raises(ValidationError):
        UpdateMemberRequest(
            version=1,
            role_code="CLERK",
            data_scope_type="BUILDING_SET",
            status="active",
            reason="缺少楼栋",
        )
