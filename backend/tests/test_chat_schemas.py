from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from app.core.cursor_pagination import decode_cursor, encode_cursor
from app.domains.chat.postgres_repository import (
    ChatValidationError,
    build_image_upload_fingerprint,
    build_message_fingerprint,
    validate_text_message,
)
from app.domains.chat.schemas import (
    MAX_IMAGE_BYTES,
    MAX_TEXT_LENGTH,
    ChatMessageData,
    ChatStatusData,
    SendChatMessageRequest,
)


def test_text_validation_accepts_unicode_and_rejects_empty_or_too_long() -> None:
    assert validate_text_message("你好 hello") == "你好 hello"
    assert len(validate_text_message("a" * MAX_TEXT_LENGTH)) == MAX_TEXT_LENGTH
    with pytest.raises(ChatValidationError, match="不能为空"):
        validate_text_message("   ")
    with pytest.raises(ChatValidationError, match="不能超过"):
        validate_text_message("a" * (MAX_TEXT_LENGTH + 1))
    with pytest.raises(ChatValidationError, match="不能为空"):
        validate_text_message(None)


def test_send_request_supports_text_and_image_shapes() -> None:
    text = SendChatMessageRequest(
        client_message_id=uuid4(),
        message_type="text",
        text="hello",
    )
    image_file_id = uuid4()
    image = SendChatMessageRequest(
        client_message_id=uuid4(),
        message_type="image",
        image_file_id=image_file_id,
    )

    assert text.image_file_id is None
    assert image.text is None
    assert image.image_file_id == image_file_id


def test_message_fingerprint_is_stable_and_body_sensitive() -> None:
    group_id = uuid4()
    client_message_id = uuid4()
    first = SendChatMessageRequest(
        client_message_id=client_message_id,
        message_type="text",
        text="hello",
    )
    same = SendChatMessageRequest(
        client_message_id=client_message_id,
        message_type="text",
        text="hello",
    )
    changed = SendChatMessageRequest(
        client_message_id=client_message_id,
        message_type="text",
        text="hello!",
    )

    fingerprint = build_message_fingerprint(group_id=group_id, payload=first)
    assert fingerprint == build_message_fingerprint(group_id=group_id, payload=same)
    assert fingerprint != build_message_fingerprint(group_id=group_id, payload=changed)
    assert fingerprint != build_message_fingerprint(group_id=uuid4(), payload=first)


def test_image_upload_fingerprint_tracks_group_name_and_content() -> None:
    group_id = uuid4()
    content = b"image-bytes"
    fingerprint = build_image_upload_fingerprint(
        group_id=group_id,
        original_name="a.png",
        content=content,
    )

    assert fingerprint == build_image_upload_fingerprint(
        group_id=group_id,
        original_name="a.png",
        content=content,
    )
    assert fingerprint != build_image_upload_fingerprint(
        group_id=group_id,
        original_name="b.png",
        content=content,
    )
    assert fingerprint != build_image_upload_fingerprint(
        group_id=group_id,
        original_name="a.png",
        content=b"other",
    )


def test_status_and_message_schemas_serialize_for_clients() -> None:
    status = ChatStatusData(
        enabled=True,
        transport="local",
        max_text_length=MAX_TEXT_LENGTH,
        max_image_bytes=MAX_IMAGE_BYTES,
    )
    message = ChatMessageData(
        message_id=uuid4(),
        group_id=uuid4(),
        client_message_id=uuid4(),
        sender_user_id=uuid4(),
        sender_name="张三",
        message_type="text",
        text="hello",
        image_url=None,
        moderation_status="approved",
        created_at=datetime(2026, 10, 25, 8, 0, tzinfo=UTC),
    )

    assert status.model_dump()["transport"] == "local"
    payload = message.model_dump(mode="json")
    assert payload["message_type"] == "text"
    assert payload["text"] == "hello"
    assert payload["image_url"] is None
    assert payload["moderation_status"] == "approved"
    UUID(payload["message_id"])


def test_message_cursor_round_trip_is_group_bound() -> None:
    group_id = uuid4()
    message_id = uuid4()
    cursor = encode_cursor(
        {
            "created_at": "2026-10-25T08:00:00+00:00",
            "id": str(message_id),
            "group_id": str(group_id),
        }
    )
    payload = decode_cursor(cursor)

    assert payload["group_id"] == str(group_id)
    assert payload["id"] == str(message_id)
