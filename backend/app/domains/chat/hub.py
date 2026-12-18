"""In-process WebSocket fanout for local chat.

The hub only knows about sockets connected to this process. The API is expected to
run with a single uvicorn worker; multi-worker fanout would require a shared
pub/sub transport and is explicitly out of scope for the local chat slice.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID

logger = logging.getLogger(__name__)


class ChatSocket(Protocol):
    async def send_json(self, data: Any) -> None: ...


@dataclass(frozen=True)
class ChatConnection:
    socket: ChatSocket
    user_id: UUID
    tenant_id: UUID
    community_id: UUID


class ChatHub:
    def __init__(self) -> None:
        self._connections: dict[int, ChatConnection] = {}
        self._lock = asyncio.Lock()

    async def register(
        self,
        *,
        socket: ChatSocket,
        user_id: UUID,
        tenant_id: UUID,
        community_id: UUID,
    ) -> ChatConnection:
        connection = ChatConnection(
            socket=socket,
            user_id=user_id,
            tenant_id=tenant_id,
            community_id=community_id,
        )
        async with self._lock:
            self._connections[id(socket)] = connection
        return connection

    async def unregister(self, connection: ChatConnection) -> None:
        async with self._lock:
            self._connections.pop(id(connection.socket), None)

    async def send_to_user(
        self,
        *,
        user_id: UUID,
        tenant_id: UUID,
        community_id: UUID,
        payload: dict[str, Any],
    ) -> None:
        async with self._lock:
            targets = [
                connection
                for connection in self._connections.values()
                if connection.user_id == user_id
                and connection.tenant_id == tenant_id
                and connection.community_id == community_id
            ]
        for connection in targets:
            await self._send(connection, payload)

    async def broadcast_group(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        member_user_ids: set[UUID],
        payload: dict[str, Any],
    ) -> None:
        async with self._lock:
            targets = [
                connection
                for connection in self._connections.values()
                if connection.tenant_id == tenant_id
                and connection.community_id == community_id
                and connection.user_id in member_user_ids
            ]
        for connection in targets:
            await self._send(connection, payload)

    def connection_count(self) -> int:
        return len(self._connections)

    def reset(self) -> None:
        self._connections.clear()

    async def _send(self, connection: ChatConnection, payload: dict[str, Any]) -> None:
        try:
            await connection.socket.send_json(payload)
        except Exception:
            logger.info(
                "Chat websocket delivery failed user_id=%s",
                connection.user_id,
                exc_info=True,
            )
            await self.unregister(connection)


chat_hub = ChatHub()
