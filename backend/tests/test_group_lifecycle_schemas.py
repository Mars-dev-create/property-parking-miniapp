from app.domains.organization.group_schemas import (
    CreateGroupRequest,
    GroupActionRequest,
    GroupInviteCodeData,
    GroupLeaveRequest,
    GroupOverviewData,
    ManagedGroupData,
)
from app.domains.organization.member_schemas import (
    ManagedMemberData,
    MemberMetadataData,
    UpdateMemberPermissionsRequest,
    UpdateMemberRequest,
)


def test_group_reason_fields_are_optional() -> None:
    created = CreateGroupRequest(name="夜班协作组")
    action = GroupActionRequest(expected_version=1)
    leave = GroupLeaveRequest()
    assert created.reason == ""
    assert action.reason == ""
    assert leave.reason == ""
    assert leave.successor_user_id is None


def test_managed_group_exposes_invite_code_and_owner_fields() -> None:
    fields = ManagedGroupData.model_fields
    assert "invite_code" in fields
    assert "invite_code_expires_at" in fields
    assert "invite_code_used_count" in fields
    assert "invite_code_max_uses" in fields
    assert "is_group_owner" in fields
    assert "owner_display_name" in fields
    assert "expires_at" in GroupInviteCodeData.model_fields
    assert "max_uses" in GroupInviteCodeData.model_fields
    assert "used_count" in GroupInviteCodeData.model_fields


def test_group_and_member_aggregate_fields_are_exposed() -> None:
    assert "total_groups" in GroupOverviewData.model_fields
    assert "active_group_count" in GroupOverviewData.model_fields
    assert "is_group_owner" in ManagedMemberData.model_fields
    assert "effective_permissions" in ManagedMemberData.model_fields
    assert "total_members" in MemberMetadataData.model_fields
    assert "active_invitation_count" in MemberMetadataData.model_fields
    assert "unused_invitation_count" in MemberMetadataData.model_fields


def test_member_reason_is_optional() -> None:
    payload = UpdateMemberRequest(
        version=1,
        role_code="CLERK",
        data_scope_type="TENANT_ALL",
        community_ids=[],
        building_ids=[],
        status="active",
    )
    assert payload.reason == ""


def test_permission_override_normalizes_codes() -> None:
    payload = UpdateMemberPermissionsRequest(
        version=1,
        overrides={" building.read ": True, "shop.delete": False},
    )
    assert payload.overrides == {"building.read": True, "shop.delete": False}
