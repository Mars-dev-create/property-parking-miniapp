"""群内昵称与群备注的契约测试。

不依赖数据库：只验证请求归一化、显示名回落规则和消息查询的 SQL 结构。
真正的读写与可见性由 tests/test_chat_group_member_integration.py 在
有 TEST_DATABASE_URL 时覆盖。
"""

import pytest
from pydantic import ValidationError

from app.domains.chat.postgres_repository import _sender_name
from app.domains.chat.schemas import ChatRoomData, UpdateMyMembershipRequest
from app.domains.profile.schemas import ProfileGroupMembershipData


class TestGroupListCarriesRemark:
    """「我的群组」列表要带上我给的群备注，前端才能备注优先显示。"""

    def test_profile_group_has_remark_fields(self) -> None:
        fields = ProfileGroupMembershipData.model_fields
        assert "my_remark" in fields
        assert "my_nickname" in fields

    def test_defaults_to_none(self) -> None:
        data = ProfileGroupMembershipData(
            group_id="00000000-0000-4000-8000-000000000001",
            group_name="一号群",
            group_status="active",
            community_id="00000000-0000-4000-8000-000000000002",
            community_name="测试小区",
            role_code="OWNER",
            role_name="群主",
            data_scope_type="COMMUNITY_SET",
            joined_at="2026-12-13T00:00:00Z",  # type: ignore[arg-type]
            is_owner_group=False,
        )
        assert data.my_remark is None
        assert data.my_nickname is None


class TestUpdateRequestNormalization:
    """昵称与备注都要做空白归一化，空白串等价于清空。"""

    def test_nickname_collapses_inner_spaces(self) -> None:
        payload = UpdateMyMembershipRequest(nickname="  王   小明  ")
        assert payload.nickname == "王 小明"

    def test_blank_nickname_becomes_null(self) -> None:
        assert UpdateMyMembershipRequest(nickname="   ").nickname is None

    def test_remark_is_normalized_too(self) -> None:
        payload = UpdateMyMembershipRequest(remark="  阳光花园  物业群 ")
        assert payload.remark == "阳光花园 物业群"

    def test_both_fields_optional(self) -> None:
        payload = UpdateMyMembershipRequest()
        assert payload.nickname is None
        assert payload.remark is None

    def test_max_length_is_40(self) -> None:
        ok = UpdateMyMembershipRequest(nickname="昵" * 40)
        assert len(ok.nickname or "") == 40
        with pytest.raises(ValidationError):
            UpdateMyMembershipRequest(nickname="昵" * 41)

    def test_unknown_field_rejected(self) -> None:
        with pytest.raises(ValidationError):
            UpdateMyMembershipRequest(nickname="王小明", group_name="改名")  # type: ignore[call-arg]


class TestFieldPresenceSemantics:
    """区分「没提交这个字段」和「显式传 null 清空」。"""

    def test_absent_fields_not_in_fields_set(self) -> None:
        payload = UpdateMyMembershipRequest(nickname="王小明")
        assert "nickname" in payload.model_fields_set
        assert "remark" not in payload.model_fields_set

    def test_explicit_null_is_in_fields_set(self) -> None:
        payload = UpdateMyMembershipRequest.model_validate({"nickname": None})
        assert "nickname" in payload.model_fields_set
        assert payload.nickname is None


class TestRoomDataShape:
    def test_carries_my_settings(self) -> None:
        fields = ChatRoomData.model_fields
        assert "my_nickname" in fields
        assert "my_remark" in fields

    def test_defaults_to_none(self) -> None:
        data = ChatRoomData(
            group_id="00000000-0000-4000-8000-000000000001",
            group_name="测试群",
            member_count=3,
            can_read=True,
            can_send=True,
            read_only=False,
            unread_count=0,
        )
        assert data.my_nickname is None
        assert data.my_remark is None


class TestSenderNameFallback:
    """显示名最终回落链：群昵称 → 全局昵称 → 成员占位。"""

    def test_uses_provided_name(self) -> None:
        assert _sender_name("00000000-0000-4000-8000-000000000001", "王小明") == "王小明"

    def test_strips_spaces(self) -> None:
        assert _sender_name("00000000-0000-4000-8000-000000000001", "  王小明 ") == "王小明"

    def test_falls_back_to_placeholder(self) -> None:
        user_id = "12345678-0000-4000-8000-000000000000"
        assert _sender_name(user_id, None) == "成员 12345678"

    def test_blank_name_falls_back(self) -> None:
        user_id = "12345678-0000-4000-8000-000000000000"
        assert _sender_name(user_id, "   ") == "成员 12345678"
