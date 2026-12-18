from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

FilePurpose = Literal[
    "shop_image",
    "payment_proof",
    "avatar",
    "community_logo",
    "asset_document",
]
FileResourceType = Literal[
    "shop",
    "payment",
    "utility_record",
    "profile",
    "community",
    "vehicle",
    "parking",
]
FileBindingType = Literal[
    "shop_image",
    "payment_proof",
    "avatar",
    "community_logo",
    "asset_document",
]


class FileData(BaseModel):
    file_id: UUID
    original_name: str
    purpose: FilePurpose
    content_type: Literal["image/jpeg", "image/png", "application/pdf"]
    size_bytes: int
    sha256: str
    scan_status: Literal["clean", "rejected"]
    status: Literal["active", "deleted"]
    expires_at: datetime | None = None
    created_at: datetime
    version: int


class FileBindingData(BaseModel):
    binding_id: UUID
    file: FileData
    resource_type: FileResourceType
    resource_id: UUID
    binding_type: FileBindingType
    sort_order: int
    status: Literal["active", "inactive"]
    version: int


class UploadedFileData(BaseModel):
    file: FileData
    binding: FileBindingData | None = None
    idempotency_replayed: bool = False


class ResourceFilesData(BaseModel):
    resource_type: FileResourceType
    resource_id: UUID
    items: list[FileBindingData]
    total: int


class UnbindFileRequest(BaseModel):
    version: int = Field(ge=1)
    reason: str = Field(min_length=2, max_length=500)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if len(normalized) < 2:
            raise ValueError("unbind reason must contain at least 2 characters")
        return normalized


class FileUnboundData(BaseModel):
    binding_id: UUID
    file_id: UUID
    status: Literal["inactive"]
    version: int
    idempotency_replayed: bool = False


class ExpiredFilesCleanupData(BaseModel):
    deleted_count: int
