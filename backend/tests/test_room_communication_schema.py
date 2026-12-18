"""沟通记录的 schema 校验与幂等指纹单元测试。

集成用例需要 PostgreSQL（TEST_DATABASE_URL），这里只覆盖不依赖数据库的部分：
请求体规范化、长度边界，以及指纹对内容/目标变化的敏感度。
"""

from datetime import date
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.domains.buildings.schemas import (
    CreateRoomCommunicationLogRequest,
    RoomCommunicationLogData,
)
from app.domains.buildings.service import (
    build_room_communication_delete_fingerprint,
    build_room_communication_fingerprint,
)


def test_content_is_trimmed() -> None:
    payload = CreateRoomCommunicationLogRequest(content="  业主反映漏水  ")
    assert payload.content == "业主反映漏水"


def test_blank_content_is_rejected() -> None:
    with pytest.raises(ValidationError, match="must not be blank"):
        CreateRoomCommunicationLogRequest(content="   ")


def test_content_length_limits() -> None:
    # 500 字是数据库 CheckConstraint 与 Pydantic 的共同上限
    assert len(CreateRoomCommunicationLogRequest(content="字" * 500).content) == 500
    with pytest.raises(ValidationError):
        CreateRoomCommunicationLogRequest(content="字" * 501)


def test_occurred_at_defaults_to_none() -> None:
    """不传日期时由服务端按业务日期补，请求体里保持 None。"""

    assert CreateRoomCommunicationLogRequest(content="电话沟通").occurred_at is None


def test_occurred_at_accepts_iso_date() -> None:
    payload = CreateRoomCommunicationLogRequest(
        content="上门查看",
        occurred_at="2026-12-13",
    )
    assert payload.occurred_at == date(2026, 12, 13)


def test_fingerprint_changes_with_content() -> None:
    first = build_room_communication_fingerprint(
        CreateRoomCommunicationLogRequest(content="内容 A")
    )
    second = build_room_communication_fingerprint(
        CreateRoomCommunicationLogRequest(content="内容 B")
    )
    assert first != second


def test_fingerprint_stable_for_same_content() -> None:
    payload = CreateRoomCommunicationLogRequest(content="同一段内容")
    assert build_room_communication_fingerprint(payload) == build_room_communication_fingerprint(
        payload
    )


def test_delete_fingerprint_depends_on_target() -> None:
    room_id = uuid4()
    log_a = uuid4()
    log_b = uuid4()
    assert build_room_communication_delete_fingerprint(
        room_id=room_id, log_id=log_a
    ) == build_room_communication_delete_fingerprint(room_id=room_id, log_id=log_a)
    assert build_room_communication_delete_fingerprint(
        room_id=room_id, log_id=log_a
    ) != build_room_communication_delete_fingerprint(room_id=room_id, log_id=log_b)


def test_log_data_requires_all_fields() -> None:
    """响应模型字段齐全，避免前端拿到空对象。"""

    room_id = uuid4()
    data = RoomCommunicationLogData(
        log_id=uuid4(),
        room_id=room_id,
        content="记录内容",
        operator_member_id=uuid4(),
        operator_name="张经理",
        occurred_at=date(2026, 12, 13),
        created_at="2026-12-13T10:00:00Z",
    )
    assert data.room_id == room_id
    assert data.operator_name == "张经理"
