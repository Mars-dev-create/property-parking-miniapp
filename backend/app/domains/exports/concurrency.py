from __future__ import annotations

import hashlib
from typing import Literal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

ExportLockKind = Literal["tenant", "user"]


def export_lock_key(kind: ExportLockKind, identifier: UUID) -> int:
    digest = hashlib.blake2b(
        f"property-export:{kind}:{identifier}".encode(),
        digest_size=8,
    ).digest()
    return int.from_bytes(digest, byteorder="big", signed=True)


async def acquire_export_lock(
    session: AsyncSession,
    *,
    kind: ExportLockKind,
    identifier: UUID,
) -> None:
    await session.execute(select(func.pg_advisory_xact_lock(export_lock_key(kind, identifier))))


async def try_export_lock(
    session: AsyncSession,
    *,
    kind: ExportLockKind,
    identifier: UUID,
) -> bool:
    return bool(
        await session.scalar(
            select(func.pg_try_advisory_xact_lock(export_lock_key(kind, identifier)))
        )
    )
