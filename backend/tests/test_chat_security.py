from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import SecretStr

from app.dev.build_h5_e2e_fixtures import VALID_AVATAR_JPEG, VALID_PAYMENT_PROOF_PNG
from app.domains.chat.security import (
    IMAGE_TOKEN_MINUTES,
    WS_TICKET_MINUTES,
    ChatTokenError,
    ChatTokenManager,
)
from app.infrastructure.file_storage import (
    MAX_FILE_BYTES,
    PURPOSE_CONTENT_TYPES,
    PURPOSE_LIMITS,
    FileStorage,
    FileValidationError,
)

TEST_KEY = SecretStr("chat-token-test-key-at-least-32-bytes-long")
OTHER_KEY = SecretStr("chat-token-other-key-at-least-32-bytes-long")


def _manager(key: SecretStr = TEST_KEY) -> ChatTokenManager:
    return ChatTokenManager(secret_key=key)


def test_image_token_binds_file_scope_and_expires_after_ten_minutes() -> None:
    manager = _manager()
    file_id = uuid4()
    tenant_id = uuid4()
    community_id = uuid4()
    group_id = uuid4()
    now = datetime(2026, 10, 25, 8, 0, tzinfo=UTC)

    token, expires_at = manager.issue_image_token(
        file_id=file_id,
        tenant_id=tenant_id,
        community_id=community_id,
        group_id=group_id,
        now=now,
    )
    claims = manager.verify_image_token(token, now=now)

    assert expires_at == now + timedelta(minutes=IMAGE_TOKEN_MINUTES)
    assert claims.file_id == file_id
    assert claims.tenant_id == tenant_id
    assert claims.community_id == community_id
    assert claims.group_id == group_id
    with pytest.raises(ChatTokenError, match="过期"):
        manager.verify_image_token(token, now=expires_at)


def test_token_rejects_tampering_wrong_key_and_malformed_values() -> None:
    manager = _manager()
    token, _ = manager.issue_image_token(
        file_id=uuid4(),
        tenant_id=uuid4(),
        community_id=uuid4(),
        group_id=uuid4(),
    )

    encoded, signature = token.split(".", maxsplit=1)
    with pytest.raises(ChatTokenError):
        manager.verify_image_token(f"{encoded}x.{signature}")
    tampered = ("A" if signature[0] != "A" else "B") + signature[1:]
    with pytest.raises(ChatTokenError):
        manager.verify_image_token(f"{encoded}.{tampered}")
    with pytest.raises(ChatTokenError):
        manager.verify_image_token("not-a-token")
    with pytest.raises(ChatTokenError):
        manager.verify_image_token("聊天.凭证")
    with pytest.raises(ChatTokenError):
        _manager(OTHER_KEY).verify_image_token(token)


def test_ws_ticket_expires_after_five_minutes_and_round_trips_user_scope() -> None:
    manager = _manager()
    user_id = uuid4()
    tenant_id = uuid4()
    community_id = uuid4()
    now = datetime(2026, 10, 25, 8, 0, tzinfo=UTC)

    ticket, expires_at = manager.issue_ws_ticket(
        user_id=user_id,
        tenant_id=tenant_id,
        community_id=community_id,
        now=now,
    )
    claims = manager.verify_ws_ticket(ticket, now=now)

    assert expires_at == now + timedelta(minutes=WS_TICKET_MINUTES)
    assert claims.user_id == user_id
    assert claims.tenant_id == tenant_id
    assert claims.community_id == community_id
    with pytest.raises(ChatTokenError, match="过期"):
        manager.verify_ws_ticket(ticket, now=expires_at)


def test_chat_image_storage_accepts_jpeg_png_and_rejects_other_or_oversize(tmp_path) -> None:
    storage = FileStorage(tmp_path / "files")
    tenant_id = uuid4()
    community_id = uuid4()

    assert PURPOSE_LIMITS["chat_image"] == 5 * 1024 * 1024
    assert PURPOSE_CONTENT_TYPES["chat_image"] == frozenset({"image/jpeg", "image/png"})

    png = storage.save(
        tenant_id=tenant_id,
        community_id=community_id,
        purpose="chat_image",
        content_type="image/png",
        content=VALID_PAYMENT_PROOF_PNG,
    )
    assert png.object_key.startswith(f"{tenant_id}/{community_id}/chat_image/")
    jpeg = storage.save(
        tenant_id=tenant_id,
        community_id=community_id,
        purpose="chat_image",
        content_type="image/jpeg",
        content=VALID_AVATAR_JPEG,
    )
    assert jpeg.object_key.endswith(".jpg")

    with pytest.raises(FileValidationError):
        storage.save(
            tenant_id=tenant_id,
            community_id=community_id,
            purpose="chat_image",
            content_type="application/pdf",
            content=b"%PDF-1.7\n%%EOF",
        )
    oversize = VALID_PAYMENT_PROOF_PNG + b"x" * (PURPOSE_LIMITS["chat_image"] + 1)
    with pytest.raises(FileValidationError, match="大小"):
        storage.save(
            tenant_id=tenant_id,
            community_id=community_id,
            purpose="chat_image",
            content_type="image/png",
            content=oversize,
        )
    assert PURPOSE_LIMITS["chat_image"] <= MAX_FILE_BYTES
