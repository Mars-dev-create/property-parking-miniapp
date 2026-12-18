from uuid import uuid4

import pytest

from app.infrastructure.export_storage import ExportStorage


def test_export_storage_uses_attempt_scoped_keys_and_blocks_traversal(tmp_path) -> None:
    storage = ExportStorage(tmp_path / "exports")
    tenant_id = uuid4()
    community_id = uuid4()
    export_id = uuid4()

    with storage.pending(
        tenant_id=tenant_id,
        community_id=community_id,
        export_id=export_id,
        attempt_count=1,
    ) as pending:
        pending.handle.write(b"first")
        first = storage.commit(pending, size_bytes=5, sha256="a" * 64)
    with storage.pending(
        tenant_id=tenant_id,
        community_id=community_id,
        export_id=export_id,
        attempt_count=2,
        output_format="xlsx",
    ) as pending:
        pending.handle.write(b"second")
        second = storage.commit(pending, size_bytes=6, sha256="b" * 64)

    assert first.object_key.endswith("/attempt-1.csv")
    assert second.object_key.endswith("/attempt-2.xlsx")
    assert first.object_key != second.object_key
    assert storage.read(first.object_key) == b"first"
    assert storage.read(second.object_key) == b"second"

    storage.delete(first.object_key)
    assert storage.read(second.object_key) == b"second"
    with pytest.raises(FileNotFoundError):
        storage.read(first.object_key)

    with pytest.raises(ValueError, match="escapes"):
        storage.read("../../outside.csv")
    with (
        pytest.raises(ValueError, match="positive"),
        storage.pending(
            tenant_id=tenant_id,
            community_id=community_id,
            export_id=export_id,
            attempt_count=0,
        ),
    ):
        pass


def test_export_storage_removes_partial_file_when_generation_fails(tmp_path) -> None:
    storage = ExportStorage(tmp_path / "exports")

    with (
        pytest.raises(RuntimeError, match="generation failed"),
        storage.pending(
            tenant_id=uuid4(),
            community_id=uuid4(),
            export_id=uuid4(),
            attempt_count=1,
        ) as pending,
    ):
        pending.handle.write(b"partial-sensitive-content")
        temporary_path = pending.temporary_path
        raise RuntimeError("generation failed")

    assert temporary_path.exists() is False
    assert list((tmp_path / "exports").rglob("*.csv")) == []
