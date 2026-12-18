from uuid import uuid4

import pytest

from app.core.operational_metrics import (
    operational_metrics_snapshot,
    reset_operational_metrics,
)
from app.dev.build_h5_e2e_fixtures import VALID_AVATAR_JPEG, VALID_PAYMENT_PROOF_PNG
from app.infrastructure.file_storage import (
    FileStorage,
    FileValidationError,
    normalize_original_name,
)


def test_shared_file_storage_validates_purpose_signature_scope_and_size(tmp_path) -> None:
    storage = FileStorage(tmp_path / "files")
    tenant_id = uuid4()
    community_id = uuid4()
    stored = storage.save(
        tenant_id=tenant_id,
        community_id=community_id,
        purpose="shop_image",
        content_type="image/png",
        content=VALID_PAYMENT_PROOF_PNG,
    )
    assert stored.object_key.startswith(f"{tenant_id}/{community_id}/shop_image/")
    assert storage.load(stored.object_key) == VALID_PAYMENT_PROOF_PNG

    with pytest.raises(FileValidationError):
        storage.save(
            tenant_id=tenant_id,
            community_id=community_id,
            purpose="shop_image",
            content_type="application/pdf",
            content=b"%PDF-invalid-for-shop",
        )
    with pytest.raises(FileValidationError):
        storage.save(
            tenant_id=tenant_id,
            community_id=community_id,
            purpose="shop_image",
            content_type="image/png",
            content=b"not-a-png",
        )
    with pytest.raises(FileValidationError):
        storage.load("../../outside.png")

    storage.delete(stored.object_key)
    assert not (tmp_path / "files" / stored.object_key).exists()


def test_shared_file_storage_rejects_image_bombs_malformed_files_and_unsafe_names(
    tmp_path,
) -> None:
    storage = FileStorage(tmp_path / "files")
    tenant_id = uuid4()
    community_id = uuid4()
    bomb = bytearray(VALID_PAYMENT_PROOF_PNG)
    bomb[16:24] = (20_000).to_bytes(4, "big") + (20_000).to_bytes(4, "big")

    reset_operational_metrics()
    with pytest.raises(FileValidationError, match="尺寸"):
        storage.save(
            tenant_id=tenant_id,
            community_id=community_id,
            purpose="avatar",
            content_type="image/png",
            content=bytes(bomb),
        )
    with pytest.raises(FileValidationError, match="尺寸信息"):
        storage.save(
            tenant_id=tenant_id,
            community_id=community_id,
            purpose="avatar",
            content_type="image/jpeg",
            content=b"\xff\xd8\xffnot-a-real-jpeg\xff\xd9",
        )
    with pytest.raises(FileValidationError, match="结构"):
        storage.save(
            tenant_id=tenant_id,
            community_id=community_id,
            purpose="asset_document",
            content_type="application/pdf",
            content=b"%PDF-1.4\nmissing-eof",
        )
    with pytest.raises(FileValidationError):
        normalize_original_name("../../secret.png")
    with pytest.raises(FileValidationError):
        normalize_original_name("receipt\r\nX-Injected: yes.png")

    assert any(
        item.name == "file_upload"
        and item.outcome == "rejected"
        and item.reason == "avatar:unsafe_image_dimensions"
        for item in operational_metrics_snapshot()
    )


def test_shared_file_storage_accepts_structurally_valid_jpeg_and_pdf(tmp_path) -> None:
    storage = FileStorage(tmp_path / "files")
    tenant_id = uuid4()
    community_id = uuid4()
    jpeg = storage.save(
        tenant_id=tenant_id,
        community_id=community_id,
        purpose="avatar",
        content_type="image/jpeg",
        content=VALID_AVATAR_JPEG,
    )
    pdf_content = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n"
    pdf = storage.save(
        tenant_id=tenant_id,
        community_id=community_id,
        purpose="asset_document",
        content_type="application/pdf",
        content=pdf_content,
    )

    assert storage.load(jpeg.object_key) == VALID_AVATAR_JPEG
    assert storage.load(pdf.object_key) == pdf_content


@pytest.mark.anyio
async def test_shared_file_storage_async_save_preserves_validation_and_content(tmp_path) -> None:
    storage = FileStorage(tmp_path / "files")
    stored = await storage.save_async(
        tenant_id=uuid4(),
        community_id=uuid4(),
        purpose="avatar",
        content_type="image/jpeg",
        content=VALID_AVATAR_JPEG,
    )

    assert storage.load(stored.object_key) == VALID_AVATAR_JPEG


def test_shared_file_storage_accepts_images_with_trailing_bytes_after_terminator(
    tmp_path,
) -> None:
    """相册导出和下载器常在 EOI/IEND 之后追加字节，这类图片必须仍然可用。"""
    storage = FileStorage(tmp_path / "files")
    tenant_id = uuid4()
    community_id = uuid4()
    trailing = b"\x00\x00\x00\x00\xff\xd9-append"

    jpeg = storage.save(
        tenant_id=tenant_id,
        community_id=community_id,
        purpose="avatar",
        content_type="image/jpeg",
        content=VALID_AVATAR_JPEG + trailing,
    )
    png = storage.save(
        tenant_id=tenant_id,
        community_id=community_id,
        purpose="avatar",
        content_type="image/png",
        content=VALID_PAYMENT_PROOF_PNG + trailing,
    )

    assert storage.load(jpeg.object_key) == VALID_AVATAR_JPEG + trailing
    assert storage.load(png.object_key) == VALID_PAYMENT_PROOF_PNG + trailing


def test_shared_file_storage_still_rejects_truncated_images(tmp_path) -> None:
    """放宽尾部容忍不能放过真正截断的文件。"""
    storage = FileStorage(tmp_path / "files")
    tenant_id = uuid4()
    community_id = uuid4()

    with pytest.raises(FileValidationError, match="JPEG 图片结构不完整"):
        storage.save(
            tenant_id=tenant_id,
            community_id=community_id,
            purpose="avatar",
            content_type="image/jpeg",
            content=VALID_AVATAR_JPEG[:-2],
        )
    with pytest.raises(FileValidationError, match="PNG 图片结构不完整"):
        storage.save(
            tenant_id=tenant_id,
            community_id=community_id,
            purpose="avatar",
            content_type="image/png",
            content=VALID_PAYMENT_PROOF_PNG[:-12],
        )


def test_shared_file_storage_records_os_failures_without_raw_details(
    tmp_path,
    monkeypatch,
) -> None:
    storage = FileStorage(tmp_path / "files")
    reset_operational_metrics()

    def fail_write(_self, _content):
        raise OSError("sensitive-local-storage-path")

    monkeypatch.setattr("pathlib.Path.write_bytes", fail_write)
    with pytest.raises(OSError, match="sensitive-local-storage-path"):
        storage.save(
            tenant_id=uuid4(),
            community_id=uuid4(),
            purpose="avatar",
            content_type="image/png",
            content=VALID_PAYMENT_PROOF_PNG,
        )

    assert any(
        item.name == "file_upload"
        and item.outcome == "failed"
        and item.reason == "storage_unavailable"
        and item.count == 1
        for item in operational_metrics_snapshot()
    )
