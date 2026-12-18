from __future__ import annotations

import asyncio
import hashlib
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from struct import unpack
from uuid import UUID, uuid4

from app.core.operational_metrics import record_operational_metric

MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000
MAX_IMAGE_DIMENSION = 20_000
PURPOSE_LIMITS = {
    "shop_image": 10 * 1024 * 1024,
    "payment_proof": 5 * 1024 * 1024,
    "avatar": 5 * 1024 * 1024,
    "community_logo": 5 * 1024 * 1024,
    "asset_document": 10 * 1024 * 1024,
    "chat_image": 5 * 1024 * 1024,
}
PURPOSE_CONTENT_TYPES = {
    "shop_image": frozenset({"image/jpeg", "image/png"}),
    "payment_proof": frozenset({"image/jpeg", "image/png", "application/pdf"}),
    "avatar": frozenset({"image/jpeg", "image/png"}),
    "community_logo": frozenset({"image/jpeg", "image/png"}),
    "asset_document": frozenset({"image/jpeg", "image/png", "application/pdf"}),
    "chat_image": frozenset({"image/jpeg", "image/png"}),
}
FILE_SIGNATURES = {
    "image/jpeg": (b"\xff\xd8\xff", ".jpg"),
    "image/png": (b"\x89PNG\r\n\x1a\n", ".png"),
    "application/pdf": (b"%PDF-", ".pdf"),
}
_CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f]")


class FileValidationError(ValueError):
    pass


def normalize_original_name(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).strip()
    if (
        not normalized
        or len(normalized) > 200
        or normalized in {".", ".."}
        or "/" in normalized
        or "\\" in normalized
        or _CONTROL_CHARACTERS.search(normalized)
    ):
        raise FileValidationError("文件名应为 1–200 个安全字符")
    return normalized


@dataclass(frozen=True)
class StoredFileObject:
    object_key: str
    content_type: str
    size_bytes: int
    sha256: str


class FileStorage:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).expanduser().resolve()

    def save(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        purpose: str,
        content_type: str,
        content: bytes,
    ) -> StoredFileObject:
        allowed_types = PURPOSE_CONTENT_TYPES.get(purpose)
        maximum = PURPOSE_LIMITS.get(purpose)
        if allowed_types is None or maximum is None:
            self._reject(purpose=purpose, reason="unsupported_purpose", message="文件用途不受支持")
        if content_type not in allowed_types:
            self._reject(
                purpose=purpose,
                reason="unsupported_content_type",
                message="该业务仅支持指定的 JPG、PNG 或 PDF 文件",
            )
        signature = FILE_SIGNATURES.get(content_type)
        if signature is None or not content.startswith(signature[0]):
            self._reject(
                purpose=purpose,
                reason="signature_mismatch",
                message="文件内容与声明类型不一致",
            )
        if not content or len(content) > maximum:
            self._reject(
                purpose=purpose,
                reason="invalid_size",
                message=f"文件大小必须在 1B–{maximum // 1024 // 1024}MB 之间",
            )
        if content_type == "image/png":
            self._validate_png(purpose=purpose, content=content)
        elif content_type == "image/jpeg":
            self._validate_jpeg(purpose=purpose, content=content)
        elif content_type == "application/pdf":
            self._validate_pdf(purpose=purpose, content=content)

        object_key = f"{tenant_id}/{community_id}/{purpose}/{uuid4()}{signature[1]}"
        target = self._resolve_key(object_key)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_suffix(f"{target.suffix}.tmp")
            temporary.write_bytes(content)
            temporary.replace(target)
        except OSError:
            record_operational_metric(
                name="file_upload",
                outcome="failed",
                reason="storage_unavailable",
            )
            raise
        return StoredFileObject(
            object_key=object_key,
            content_type=content_type,
            size_bytes=len(content),
            sha256=hashlib.sha256(content).hexdigest(),
        )

    async def save_async(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        purpose: str,
        content_type: str,
        content: bytes,
    ) -> StoredFileObject:
        """Run validation and blocking filesystem I/O outside the event loop."""
        return await asyncio.to_thread(
            self.save,
            tenant_id=tenant_id,
            community_id=community_id,
            purpose=purpose,
            content_type=content_type,
            content=content,
        )

    def load(self, object_key: str) -> bytes:
        target = self._resolve_key(object_key)
        if not target.is_file():
            raise FileNotFoundError(object_key)
        return target.read_bytes()

    def delete(self, object_key: str) -> None:
        self._resolve_key(object_key).unlink(missing_ok=True)

    def _resolve_key(self, object_key: str) -> Path:
        target = (self.root / object_key).resolve()
        if self.root not in target.parents:
            raise FileValidationError("文件对象键不合法")
        return target

    @staticmethod
    def _reject(*, purpose: str, reason: str, message: str) -> None:
        record_operational_metric(
            name="file_upload",
            outcome="rejected",
            reason=f"{purpose}:{reason}",
        )
        raise FileValidationError(message)

    @classmethod
    def _validate_dimensions(cls, *, purpose: str, width: int, height: int) -> None:
        if (
            width < 1
            or height < 1
            or width > MAX_IMAGE_DIMENSION
            or height > MAX_IMAGE_DIMENSION
            or width * height > MAX_IMAGE_PIXELS
        ):
            cls._reject(
                purpose=purpose,
                reason="unsafe_image_dimensions",
                message="图片尺寸超出安全范围",
            )

    @classmethod
    def _validate_png(cls, *, purpose: str, content: bytes) -> None:
        if len(content) < 33 or content[12:16] != b"IHDR":
            cls._reject(
                purpose=purpose,
                reason="invalid_png",
                message="PNG 图片结构不完整",
            )
        offset = 8
        chunk_names: list[bytes] = []
        while offset + 12 <= len(content):
            chunk_length = unpack(">I", content[offset : offset + 4])[0]
            chunk_name = content[offset + 4 : offset + 8]
            chunk_end = offset + 12 + chunk_length
            if chunk_end > len(content):
                cls._reject(
                    purpose=purpose,
                    reason="invalid_png",
                    message="PNG 图片结构不完整",
                )
            chunk_names.append(chunk_name)
            offset = chunk_end
            if chunk_name == b"IEND":
                break
        # 相册导出和下载器常在 IEND 之后追加字节，因此只要求 IEND 存在，不要求文件正好以它结尾。
        if (
            not chunk_names
            or chunk_names[0] != b"IHDR"
            or b"IDAT" not in chunk_names
            or chunk_names[-1] != b"IEND"
        ):
            cls._reject(
                purpose=purpose,
                reason="invalid_png",
                message="PNG 图片结构不完整",
            )
        width, height = unpack(">II", content[16:24])
        cls._validate_dimensions(purpose=purpose, width=width, height=height)

    @classmethod
    def _validate_jpeg(cls, *, purpose: str, content: bytes) -> None:
        # 真实 JPEG 允许在 EOI 之后带尾部数据（相册导出、下载器、MPO 都会这样），
        # 因此只要求 EOI 存在，不要求文件正好以它结尾。
        if len(content) < 12 or b"\xff\xd9" not in content[2:]:
            cls._reject(
                purpose=purpose,
                reason="invalid_jpeg",
                message="JPEG 图片结构不完整",
            )
        offset = 2
        while offset + 4 <= len(content):
            if content[offset] != 0xFF:
                offset += 1
                continue
            marker = content[offset + 1]
            if marker == 0xFF:
                offset += 1
                continue
            offset += 2
            if marker == 0xD9:
                break
            if marker == 0xD8 or marker == 0x01 or 0xD0 <= marker <= 0xD7:
                continue
            if offset + 2 > len(content):
                break
            segment_length = unpack(">H", content[offset : offset + 2])[0]
            if segment_length < 2 or offset + segment_length > len(content):
                break
            if marker in {
                0xC0,
                0xC1,
                0xC2,
                0xC3,
                0xC5,
                0xC6,
                0xC7,
                0xC9,
                0xCA,
                0xCB,
                0xCD,
                0xCE,
                0xCF,
            }:
                if segment_length < 7:
                    break
                height, width = unpack(">HH", content[offset + 3 : offset + 7])
                cls._validate_dimensions(purpose=purpose, width=width, height=height)
                return
            offset += segment_length
        cls._reject(
            purpose=purpose,
            reason="invalid_jpeg",
            message="JPEG 图片缺少有效尺寸信息",
        )

    @classmethod
    def _validate_pdf(cls, *, purpose: str, content: bytes) -> None:
        if (
            not re.match(rb"%PDF-1\.[0-7](?:\r?\n|\r)", content[:16])
            or b"%%EOF" not in content[-1024:]
        ):
            cls._reject(
                purpose=purpose,
                reason="invalid_pdf",
                message="PDF 文件结构不完整",
            )
