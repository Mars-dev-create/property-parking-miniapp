from __future__ import annotations

import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

ChatMessageType = Literal["text", "image"]
ChatReportStatus = Literal["pending", "handled", "dismissed"]
ChatModerationStatus = Literal["approved", "pending", "rejected"]

MAX_TEXT_LENGTH = 2000
MAX_IMAGE_BYTES = 5 * 1024 * 1024


class ChatStatusData(BaseModel):
    enabled: bool
    transport: Literal["local"]
    max_text_length: int
    max_image_bytes: int


class ChatLastMessageData(BaseModel):
    message_id: UUID
    sender_name: str
    message_type: ChatMessageType
    preview: str
    created_at: datetime


class ChatConversationData(BaseModel):
    group_id: UUID
    unread_count: int
    can_send: bool
    last_message: ChatLastMessageData | None = None


class ChatConversationListData(BaseModel):
    items: list[ChatConversationData]


class ChatRoomData(BaseModel):
    group_id: UUID
    group_name: str
    member_count: int
    can_read: bool
    can_send: bool
    read_only: bool
    unread_count: int
    # 我在这两个字段上的个人设置：昵称群内可见，备注只有自己可见。
    my_nickname: str | None = None
    my_remark: str | None = None


class ChatMessageData(BaseModel):
    message_id: UUID
    group_id: UUID
    client_message_id: UUID
    sender_user_id: UUID
    sender_name: str
    message_type: ChatMessageType
    text: str | None = None
    image_url: str | None = None
    moderation_status: ChatModerationStatus
    created_at: datetime


class ChatMessageListData(BaseModel):
    items: list[ChatMessageData]
    next_cursor: str | None = None
    has_more: bool


class SendChatMessageRequest(BaseModel):
    client_message_id: UUID
    message_type: ChatMessageType
    text: str | None = None
    image_file_id: UUID | None = None


class ChatReadRequest(BaseModel):
    last_message_id: UUID


class UpdateMyMembershipRequest(BaseModel):
    """改我在本群的昵称和群备注；两者都可以单独提交，null 表示清空。"""

    model_config = ConfigDict(extra="forbid")

    nickname: str | None = Field(default=None, max_length=40)
    remark: str | None = Field(default=None, max_length=40)

    @field_validator("nickname", "remark")
    @classmethod
    def normalize_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = re.sub(r"\s+", " ", value.strip())
        return normalized or None


class ChatReadData(BaseModel):
    group_id: UUID
    last_read_message_id: UUID
    read_at: datetime
    unread_count: int


class ChatReportRequest(BaseModel):
    reason: str


class ChatReportData(BaseModel):
    report_id: UUID
    status: ChatReportStatus


class ChatImageUploadData(BaseModel):
    file_id: UUID
    content_type: Literal["image/jpeg", "image/png"]
    size_bytes: int
    moderation_status: ChatModerationStatus
    trace_id: str | None = None


class ChatReportMessageData(BaseModel):
    """Report queue preview; never carries full message content or media URLs."""

    type: ChatMessageType
    preview: str


class ChatReportItemData(BaseModel):
    report_id: UUID
    message_id: UUID
    reporter_user_id: UUID
    reporter_name: str
    reason: str
    status: ChatReportStatus
    created_at: datetime
    message: ChatReportMessageData


class ChatReportListData(BaseModel):
    items: list[ChatReportItemData]
    next_cursor: str | None = None
    has_more: bool


class ChatReportResolveRequest(BaseModel):
    action: Literal["hide", "dismiss"]
    reason: str | None = Field(default=None, max_length=200)


class ChatReportResolutionData(BaseModel):
    report_id: UUID
    message_id: UUID
    status: ChatReportStatus


class ChatWsTicketData(BaseModel):
    ticket: str
    expires_at: datetime
    ws_path: str
