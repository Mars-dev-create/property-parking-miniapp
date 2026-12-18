from typing import Any
from uuid import uuid4

import pytest
from pydantic import SecretStr
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.api.v1.chat import get_chat_token_manager
from app.domains.chat.hub import ChatHub, chat_hub
from app.domains.chat.security import ChatTokenManager
from app.main import create_app


class FakeSocket:
    def __init__(self) -> None:
        self.frames: list[dict[str, Any]] = []
        self.fail = False

    async def send_json(self, data: Any) -> None:
        if self.fail:
            raise RuntimeError("socket closed")
        self.frames.append(data)


@pytest.mark.anyio
async def test_hub_broadcasts_only_to_matching_active_members() -> None:
    hub = ChatHub()
    tenant_id = uuid4()
    community_id = uuid4()
    member = uuid4()
    outsider = uuid4()
    other_community_member = uuid4()
    member_socket = FakeSocket()
    outsider_socket = FakeSocket()
    other_community_socket = FakeSocket()

    await hub.register(
        socket=member_socket,
        user_id=member,
        tenant_id=tenant_id,
        community_id=community_id,
    )
    await hub.register(
        socket=outsider_socket,
        user_id=outsider,
        tenant_id=tenant_id,
        community_id=community_id,
    )
    await hub.register(
        socket=other_community_socket,
        user_id=other_community_member,
        tenant_id=tenant_id,
        community_id=uuid4(),
    )

    payload = {"type": "message.created", "data": {"message_id": "m1"}}
    await hub.broadcast_group(
        tenant_id=tenant_id,
        community_id=community_id,
        member_user_ids={member, other_community_member},
        payload=payload,
    )

    assert member_socket.frames == [payload]
    assert outsider_socket.frames == []
    assert other_community_socket.frames == []
    assert hub.connection_count() == 3


@pytest.mark.anyio
async def test_hub_sends_read_updates_to_the_owner_and_drops_failed_sockets() -> None:
    hub = ChatHub()
    user_id = uuid4()
    tenant_id = uuid4()
    community_id = uuid4()
    socket = FakeSocket()
    await hub.register(
        socket=socket,
        user_id=user_id,
        tenant_id=tenant_id,
        community_id=community_id,
    )

    await hub.send_to_user(
        user_id=user_id,
        tenant_id=tenant_id,
        community_id=community_id,
        payload={"type": "read.updated", "data": {"unread_count": 0}},
    )
    assert socket.frames[0]["type"] == "read.updated"

    socket.fail = True
    await hub.send_to_user(
        user_id=user_id,
        tenant_id=tenant_id,
        community_id=community_id,
        payload={"type": "pong"},
    )
    assert hub.connection_count() == 0


def test_websocket_accepts_valid_ticket_and_answers_ping() -> None:
    manager = ChatTokenManager(secret_key=SecretStr("chat-ws-test-key-at-least-32-bytes-long"))
    user_id = uuid4()
    ticket, _ = manager.issue_ws_ticket(
        user_id=user_id,
        tenant_id=uuid4(),
        community_id=uuid4(),
    )
    app = create_app()
    app.dependency_overrides[get_chat_token_manager] = lambda: manager
    chat_hub.reset()

    with (
        TestClient(app) as client,
        client.websocket_connect(f"/api/v1/chat/ws?ticket={ticket}") as websocket,
    ):
        ready = websocket.receive_json()
        assert ready == {"type": "ready", "data": {"user_id": str(user_id)}}
        websocket.send_text("not-json")
        websocket.send_json({"type": "ping"})
        assert websocket.receive_json() == {"type": "pong"}

    assert chat_hub.connection_count() == 0


def test_websocket_rejects_invalid_ticket() -> None:
    manager = ChatTokenManager(secret_key=SecretStr("chat-ws-test-key-at-least-32-bytes-long"))
    app = create_app()
    app.dependency_overrides[get_chat_token_manager] = lambda: manager
    chat_hub.reset()

    with (
        TestClient(app) as client,
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect("/api/v1/chat/ws?ticket=tampered") as websocket,
    ):
        websocket.receive_json()
