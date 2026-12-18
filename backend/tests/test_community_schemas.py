import pytest
from pydantic import ValidationError

from app.domains.organization.community_schemas import (
    CommunityRiskActionRequest,
    CreateCommunityRequest,
    UpdateCommunityRequest,
)


def test_create_community_normalizes_optional_fields_and_timezone() -> None:
    payload = CreateCommunityRequest(
        name="  晨光   花园二期 ",
        city_code=" 110105 ",
        address=" 北京市   朝阳区 虚构路 1 号 ",
    )

    assert payload.name == "晨光 花园二期"
    assert payload.city_code == "110105"
    assert payload.address == "北京市 朝阳区 虚构路 1 号"
    assert payload.timezone == "Asia/Shanghai"


def test_community_mutations_require_version_and_audit_reason() -> None:
    update = UpdateCommunityRequest(
        name="晨光花园二期",
        expected_version=2,
        reason=" 补充   地址 ",
    )
    risk = CommunityRiskActionRequest(expected_version=3, reason=" 暂停   服务 ")

    assert update.reason == "补充 地址"
    assert risk.reason == "暂停 服务"

    with pytest.raises(ValidationError):
        CommunityRiskActionRequest(expected_version=0, reason="停用")
