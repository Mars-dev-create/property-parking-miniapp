from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO
from uuid import UUID, uuid4


@dataclass(frozen=True)
class StoredExport:
    object_key: str
    size_bytes: int
    sha256: str


@dataclass
class PendingExport:
    object_key: str
    temporary_path: Path
    target_path: Path
    handle: BinaryIO
    committed: bool = False


class ExportStorage:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).expanduser().resolve()

    @contextmanager
    def pending(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        export_id: UUID,
        attempt_count: int,
        output_format: str = "csv",
    ) -> Iterator[PendingExport]:
        if attempt_count < 1:
            raise ValueError("export attempt count must be positive")
        if output_format not in {"csv", "xlsx"}:
            raise ValueError("unsupported export output format")
        object_key = (
            f"{tenant_id}/{community_id}/{export_id}/attempt-{attempt_count}.{output_format}"
        )
        target = self._resolve(object_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        # Keep the temporary filename short enough for Windows MAX_PATH when
        # tenant/community/export UUIDs already make the object key deep.
        temporary = target.with_name(f".{target.name}.{uuid4().hex[:8]}.tmp")
        handle = temporary.open("x+b")
        pending = PendingExport(
            object_key=object_key,
            temporary_path=temporary,
            target_path=target,
            handle=handle,
        )
        try:
            yield pending
        finally:
            if not handle.closed:
                handle.close()
            if not pending.committed:
                temporary.unlink(missing_ok=True)

    def commit(
        self,
        pending: PendingExport,
        *,
        size_bytes: int,
        sha256: str,
    ) -> StoredExport:
        self._validate_pending(pending)
        if size_bytes <= 0:
            raise ValueError("export content cannot be empty")
        pending.handle.flush()
        os.fsync(pending.handle.fileno())
        pending.handle.close()
        if pending.temporary_path.stat().st_size != size_bytes:
            raise ValueError("export size does not match generated metadata")
        os.replace(pending.temporary_path, pending.target_path)
        pending.committed = True
        return StoredExport(
            object_key=pending.object_key,
            size_bytes=size_bytes,
            sha256=sha256,
        )

    def read(self, object_key: str) -> bytes:
        target = self._resolve(object_key)
        return target.read_bytes()

    def delete(self, object_key: str | None) -> None:
        if not object_key:
            return
        target = self._resolve(object_key)
        target.unlink(missing_ok=True)

    def _validate_pending(self, pending: PendingExport) -> None:
        target = self._resolve(pending.object_key)
        if target != pending.target_path or pending.temporary_path.parent != target.parent:
            raise ValueError("pending export escapes configured storage root")
        if pending.committed:
            raise ValueError("pending export is already committed")

    def _resolve(self, object_key: str) -> Path:
        target = (self.root / object_key).resolve()
        if self.root != target and self.root not in target.parents:
            raise ValueError("export object key escapes configured storage root")
        return target
