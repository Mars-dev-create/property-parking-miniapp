from __future__ import annotations

import hashlib
import re
import unicodedata
import zipfile
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path, PurePosixPath
from uuid import UUID, uuid4

MAX_IMPORT_WORKBOOK_BYTES = 5 * 1024 * 1024
MAX_IMPORT_UNCOMPRESSED_BYTES = 50 * 1024 * 1024
MAX_IMPORT_ARCHIVE_FILES = 500
ALLOWED_IMPORT_CONTENT_TYPES = {
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/octet-stream",
    "application/zip",
}
_CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f]")


class ImportWorkbookValidationError(ValueError):
    pass


@dataclass(frozen=True)
class StoredImportWorkbook:
    object_key: str
    size_bytes: int
    sha256: str


def normalize_import_workbook_name(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).strip()
    if (
        not normalized
        or len(normalized) > 200
        or normalized in {".", ".."}
        or "/" in normalized
        or "\\" in normalized
        or _CONTROL_CHARACTERS.search(normalized)
        or not normalized.lower().endswith(".xlsx")
        or not normalized[:-5].strip(". ")
    ):
        raise ImportWorkbookValidationError("导入文件名应为 1–200 个安全字符并使用 .xlsx 后缀")
    return normalized


def validate_import_workbook(
    *,
    original_name: str,
    content_type: str,
    content: bytes,
) -> None:
    normalize_import_workbook_name(original_name)
    if content_type not in ALLOWED_IMPORT_CONTENT_TYPES:
        raise ImportWorkbookValidationError("导入文件类型不受支持")
    if not content or len(content) > MAX_IMPORT_WORKBOOK_BYTES:
        raise ImportWorkbookValidationError("导入文件大小必须在 1B–5MB 之间")
    if not content.startswith(b"PK\x03\x04"):
        raise ImportWorkbookValidationError("导入文件签名不是有效的 XLSX")

    try:
        with zipfile.ZipFile(BytesIO(content)) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_IMPORT_ARCHIVE_FILES:
                raise ImportWorkbookValidationError("导入工作簿包含过多内部文件")
            total_uncompressed = sum(entry.file_size for entry in entries)
            if total_uncompressed > MAX_IMPORT_UNCOMPRESSED_BYTES:
                raise ImportWorkbookValidationError("导入工作簿解压后体积过大")
            for entry in entries:
                original_name = entry.orig_filename
                path = PurePosixPath(original_name)
                if (
                    path.is_absolute()
                    or ".." in path.parts
                    or "\\" in original_name
                    or _CONTROL_CHARACTERS.search(original_name)
                ):
                    raise ImportWorkbookValidationError("导入工作簿包含不安全路径")
                lowered = original_name.lower()
                if "vbaproject.bin" in lowered or lowered.startswith("xl/externallinks/"):
                    raise ImportWorkbookValidationError("导入工作簿不能包含宏或外部链接")
    except zipfile.BadZipFile as error:
        raise ImportWorkbookValidationError("导入文件不是有效的 XLSX") from error


class ImportWorkbookStorage:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).expanduser().resolve()

    def save(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        original_name: str,
        content_type: str,
        content: bytes,
    ) -> StoredImportWorkbook:
        validate_import_workbook(
            original_name=original_name,
            content_type=content_type,
            content=content,
        )
        object_key = f"{tenant_id}/{community_id}/{uuid4()}.xlsx"
        target = self._resolve_key(object_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(".xlsx.tmp")
        temporary.write_bytes(content)
        temporary.replace(target)
        return StoredImportWorkbook(
            object_key=object_key,
            size_bytes=len(content),
            sha256=hashlib.sha256(content).hexdigest(),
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
            raise ImportWorkbookValidationError("导入文件对象键不合法")
        return target
