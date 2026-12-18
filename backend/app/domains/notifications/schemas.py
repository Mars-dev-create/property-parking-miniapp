from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

NotificationType = Literal["system", "payment", "team"]


class NotificationTargetData(BaseModel):
    route: str
    label: str


class NotificationListItemData(BaseModel):
    notification_id: UUID
    notification_type: NotificationType
    title: str
    content_summary: str
    tenant_id: UUID
    tenant_name: str
    community_id: UUID | None
    community_name: str | None
    business_type: str
    business_id: UUID | None
    target: NotificationTargetData | None
    read_at: datetime | None
    is_read: bool
    created_at: datetime


class NotificationListData(BaseModel):
    items: list[NotificationListItemData]
    next_cursor: str | None = None
    has_more: bool


class NotificationUnreadCountData(BaseModel):
    count: int = Field(ge=0)
    notification_type: NotificationType | None = None


class NotificationReadData(BaseModel):
    notification_id: UUID
    read_at: datetime
    idempotent_replay: bool


class NotificationReadAllData(BaseModel):
    updated_count: int = Field(ge=0)
    read_at: datetime
    notification_type: NotificationType | None = None
