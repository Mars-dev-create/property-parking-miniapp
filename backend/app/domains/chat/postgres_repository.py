from __future__ import annotations

import hashlib
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cursor_pagination import InvalidCursorError, decode_cursor, encode_cursor
from app.domains.chat.moderation import (
    ChatContentRejectedError,
    ChatModerationService,
    ContentSecurityProvider,
    ContentSecurityUnavailableError,
)
from app.domains.chat.schemas import (
    MAX_IMAGE_BYTES,
    MAX_TEXT_LENGTH,
    ChatConversationData,
    ChatConversationListData,
    ChatImageUploadData,
    ChatLastMessageData,
    ChatMessageData,
    ChatMessageListData,
    ChatReadData,
    ChatReportData,
    ChatReportItemData,
    ChatReportListData,
    ChatReportMessageData,
    ChatReportResolutionData,
    ChatRoomData,
    ChatStatusData,
    ChatWsTicketData,
    SendChatMessageRequest,
    UpdateMyMembershipRequest,
)
from app.domains.chat.security import ChatTokenError, ChatTokenManager
from app.infrastructure.file_storage import (
    FileStorage,
    FileValidationError,
    normalize_original_name,
)
from app.models.chat import ChatMediaCheck, ChatMessage, ChatReadState, ChatReport
from app.models.files import StoredFile
from app.models.identity_organization import Group, GroupMember, UserProfile
from app.models.workspace_persistence import IdempotencyRecord

MESSAGE_IDEMPOTENCY_ACTION = "chat.message.send"
IMAGE_IDEMPOTENCY_ACTION = "chat.image.upload"
IDEMPOTENCY_TTL = timedelta(hours=24)
PREVIEW_LIMIT = 80


class ChatNotFoundError(LookupError):
    """Group, membership, message or image is not visible in the current scope."""


class ChatReadOnlyError(PermissionError):
    """The group is inactive and accepts no new writes."""


class ChatPermissionError(PermissionError):
    """The current user may not act on the referenced chat resource."""


class ChatValidationError(ValueError):
    """The request body is structurally valid but violates chat rules."""


class ChatImageTooLargeError(ValueError):
    """The uploaded image exceeds the chat image byte limit."""


class ChatConflictError(RuntimeError):
    """Idempotency key, message or image is already used by another request."""


def validate_text_message(text: str | None) -> str:
    value = text or ""
    if not value.strip():
        raise ChatValidationError("文本消息不能为空")
    if len(value) > MAX_TEXT_LENGTH:
        raise ChatValidationError(f"文本消息不能超过 {MAX_TEXT_LENGTH} 个字符")
    return value


@dataclass(frozen=True)
class ChatActorScope:
    user_id: UUID
    tenant_id: UUID
    community_id: UUID


@dataclass(frozen=True)
class ChatRoomContext:
    group: Group
    membership: GroupMember
    member_count: int


def build_message_fingerprint(
    *,
    group_id: UUID,
    payload: SendChatMessageRequest,
) -> str:
    canonical = json.dumps(
        {
            "group_id": str(group_id),
            "client_message_id": str(payload.client_message_id),
            "message_type": payload.message_type,
            "text": payload.text,
            "image_file_id": str(payload.image_file_id) if payload.image_file_id else None,
        },
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_image_upload_fingerprint(
    *,
    group_id: UUID,
    original_name: str,
    content: bytes,
) -> str:
    canonical = json.dumps(
        {
            "group_id": str(group_id),
            "original_name": original_name,
            "sha256": hashlib.sha256(content).hexdigest(),
        },
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _sender_name(user_id: UUID, nickname: str | None) -> str:
    normalized = (nickname or "").strip()
    return normalized or f"成员 {str(user_id)[:8]}"


def _message_preview(message_type: str, text_content: str | None) -> str:
    if message_type == "image":
        return "[图片]"
    value = " ".join((text_content or "").split())
    return value[:PREVIEW_LIMIT]


class PostgresChatRepository:
    def __init__(
        self,
        session: AsyncSession,
        *,
        storage: FileStorage,
        token_manager: ChatTokenManager,
        image_url_prefix: str,
        media_url_prefix: str,
        content_security: ContentSecurityProvider,
        openid_resolver: Callable[[UUID], Awaitable[str | None]],
    ) -> None:
        self.session = session
        self.storage = storage
        self.token_manager = token_manager
        self.image_url_prefix = image_url_prefix.rstrip("/")
        self.media_url_prefix = media_url_prefix.rstrip("/")
        self.openid_resolver = openid_resolver
        self.moderation = ChatModerationService(
            session,
            provider=content_security,
            openid_resolver=openid_resolver,
        )

    async def status(self) -> ChatStatusData:
        return ChatStatusData(
            enabled=True,
            transport="local",
            max_text_length=MAX_TEXT_LENGTH,
            max_image_bytes=MAX_IMAGE_BYTES,
        )

    async def list_conversations(
        self,
        *,
        actor: ChatActorScope,
    ) -> ChatConversationListData:
        rows = list(
            (
                await self.session.execute(
                    select(Group, GroupMember)
                    .join(
                        GroupMember,
                        and_(
                            GroupMember.tenant_id == Group.tenant_id,
                            GroupMember.group_id == Group.id,
                            GroupMember.user_id == actor.user_id,
                            GroupMember.status == "active",
                            GroupMember.deleted_at.is_(None),
                        ),
                    )
                    .where(
                        Group.tenant_id == actor.tenant_id,
                        Group.deleted_at.is_(None),
                        Group.status != "archived",
                        or_(
                            Group.primary_community_id == actor.community_id,
                            Group.primary_community_id.is_(None),
                        ),
                    )
                )
            ).all()
        )
        if not rows:
            return ChatConversationListData(items=[])
        groups = [group for group, _ in rows]
        group_ids = [group.id for group in groups]
        last_messages = await self._last_messages(actor=actor, group_ids=group_ids)
        read_states = await self._read_states(actor=actor, group_ids=group_ids)
        unread_counts = await self._unread_counts(
            actor=actor,
            group_ids=group_ids,
            read_states=read_states,
        )
        items = [
            ChatConversationData(
                group_id=group.id,
                unread_count=unread_counts.get(group.id, 0),
                can_send=group.status == "active",
                last_message=last_messages.get(group.id),
            )
            for group in groups
        ]
        name_order = {group.id: group.name for group in groups}
        items.sort(
            key=lambda item: (
                0 if item.last_message is not None else 1,
                -(
                    item.last_message.created_at.timestamp()
                    if item.last_message is not None
                    else 0.0
                ),
                name_order[item.group_id],
            )
        )
        return ChatConversationListData(items=items)

    async def room(self, *, actor: ChatActorScope, group_id: UUID) -> ChatRoomData:
        room = await self._room(actor=actor, group_id=group_id)
        read_state = await self._read_state(actor=actor, group_id=group_id)
        unread_count = await self._unread_count(
            actor=actor,
            group_id=group_id,
            read_state=read_state,
        )
        read_only = room.group.status != "active"
        return ChatRoomData(
            group_id=room.group.id,
            group_name=room.group.name,
            member_count=room.member_count,
            can_read=True,
            can_send=not read_only,
            read_only=read_only,
            unread_count=unread_count,
            my_nickname=room.membership.nickname,
            my_remark=room.membership.remark,
        )

    async def update_my_membership(
        self,
        *,
        actor: ChatActorScope,
        group_id: UUID,
        payload: UpdateMyMembershipRequest,
        now: datetime | None = None,
    ) -> ChatRoomData:
        """改我在本群的昵称与群备注。

        两者都只写当前群的这条成员记录：昵称群内可见，备注仅本人可见。
        用 model_fields_set 区分「没提交这个字段」和「显式传 null 清空」。
        """
        await self._room(actor=actor, group_id=group_id)
        membership = await self.session.scalar(
            select(GroupMember)
            .where(
                GroupMember.tenant_id == actor.tenant_id,
                GroupMember.group_id == group_id,
                GroupMember.user_id == actor.user_id,
                GroupMember.deleted_at.is_(None),
            )
            .with_for_update()
        )
        if membership is None:
            raise ChatNotFoundError("群组成员记录不存在")
        fields = payload.model_fields_set
        if "nickname" in fields:
            membership.nickname = payload.nickname
        if "remark" in fields:
            membership.remark = payload.remark
        membership.version += 1
        await self.session.flush()
        return await self.room(actor=actor, group_id=group_id)

    async def list_messages(
        self,
        *,
        actor: ChatActorScope,
        group_id: UUID,
        cursor: str | None,
        page_size: int,
        now: datetime | None = None,
    ) -> ChatMessageListData:
        await self._room(actor=actor, group_id=group_id)
        conditions = self._message_conditions(actor=actor, group_id=group_id)
        if cursor is not None:
            payload = decode_cursor(cursor)
            try:
                cursor_created_at = datetime.fromisoformat(str(payload["created_at"]))
                cursor_id = UUID(str(payload["id"]))
                cursor_group_id = UUID(str(payload["group_id"]))
            except (KeyError, TypeError, ValueError) as error:
                raise InvalidCursorError("chat cursor is invalid") from error
            if cursor_created_at.tzinfo is None or cursor_group_id != group_id:
                raise InvalidCursorError("chat cursor does not match current group")
            conditions.append(
                or_(
                    ChatMessage.created_at < cursor_created_at,
                    and_(
                        ChatMessage.created_at == cursor_created_at,
                        ChatMessage.id < cursor_id,
                    ),
                )
            )
        rows = list(
            (
                await self.session.execute(
                    select(
                        ChatMessage,
                        # 群昵称优先，没设就回落到全局昵称；退出群的成员不再带群昵称。
                        func.coalesce(
                            GroupMember.nickname, UserProfile.nickname
                        ).label("display_name"),
                    )
                    .outerjoin(UserProfile, UserProfile.id == ChatMessage.sender_user_id)
                    .outerjoin(
                        GroupMember,
                        and_(
                            GroupMember.group_id == ChatMessage.group_id,
                            GroupMember.user_id == ChatMessage.sender_user_id,
                            GroupMember.deleted_at.is_(None),
                        ),
                    )
                    .where(*conditions)
                    .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
                    .limit(page_size + 1)
                )
            ).all()
        )
        has_more = len(rows) > page_size
        page = rows[:page_size]
        checked_at = now or datetime.now(UTC)
        next_cursor = None
        if has_more and page:
            last_message = page[-1][0]
            next_cursor = encode_cursor(
                {
                    "created_at": last_message.created_at.isoformat(),
                    "id": str(last_message.id),
                    "group_id": str(group_id),
                }
            )
        return ChatMessageListData(
            items=[
                self._message_data(message, nickname=nickname, now=checked_at)
                for message, nickname in page
            ],
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def send_message(
        self,
        *,
        actor: ChatActorScope,
        group_id: UUID,
        payload: SendChatMessageRequest,
        idempotency_key: UUID,
        now: datetime | None = None,
    ) -> ChatMessageData:
        checked_at = now or datetime.now(UTC)
        fingerprint = build_message_fingerprint(group_id=group_id, payload=payload)
        room = await self._room(actor=actor, group_id=group_id, require_active=True)
        replayed = await self._replay_message(
            actor=actor,
            group_id=group_id,
            idempotency_key=idempotency_key,
            fingerprint=fingerprint,
            now=checked_at,
        )
        if replayed is not None:
            return replayed

        text_content, image_file = await self._validated_content(actor=actor, payload=payload)
        duplicate = await self._find_client_message(
            actor=actor,
            group_id=group_id,
            client_message_id=payload.client_message_id,
        )
        if duplicate is not None:
            self._assert_same_message(duplicate, payload=payload)
            self._store_message_idempotency(
                actor=actor,
                idempotency_key=idempotency_key,
                fingerprint=fingerprint,
                message=duplicate,
                now=checked_at,
            )
            await self.session.commit()
            return await self._message_data_with_name(duplicate, now=checked_at)

        if text_content is not None:
            await self.moderation.enforce_text(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                group_id=room.group.id,
                user_id=actor.user_id,
                content=text_content,
                client_message_id=payload.client_message_id,
            )

        media_check: ChatMediaCheck | None = None
        if image_file is not None:
            media_check = await self._image_media_check(
                actor=actor,
                group_id=room.group.id,
                file_id=image_file.id,
            )
            if media_check.status == "rejected":
                raise ChatContentRejectedError("图片未通过内容安全审核，请更换后重新上传")
            used = await self.session.scalar(
                select(ChatMessage.id).where(
                    ChatMessage.image_file_id == image_file.id,
                    ChatMessage.deleted_at.is_(None),
                )
            )
            if used is not None:
                raise ChatConflictError("图片已经发送过，请重新选择")

        moderation_status = (
            "pending" if media_check is not None and media_check.status == "pending" else "approved"
        )
        message = ChatMessage(
            id=uuid4(),
            tenant_id=actor.tenant_id,
            community_id=actor.community_id,
            group_id=room.group.id,
            sender_user_id=actor.user_id,
            client_message_id=payload.client_message_id,
            message_type=payload.message_type,
            text_content=text_content,
            image_file_id=image_file.id if image_file is not None else None,
            moderation_status=moderation_status,
            created_at=checked_at,
        )
        self.session.add(message)
        self._store_message_idempotency(
            actor=actor,
            idempotency_key=idempotency_key,
            fingerprint=fingerprint,
            message=message,
            now=checked_at,
        )
        try:
            if media_check is not None:
                # 先写入消息行，再回填 chat_media_checks.message_id，避免复合外键
                # 在单元工作里先于消息 INSERT 执行。
                await self.session.flush()
                media_check.message_id = message.id
            await self.session.commit()
        except IntegrityError as error:
            await self.session.rollback()
            duplicate = await self._find_client_message(
                actor=actor,
                group_id=group_id,
                client_message_id=payload.client_message_id,
            )
            if duplicate is not None:
                self._assert_same_message(duplicate, payload=payload)
                return await self._message_data_with_name(duplicate, now=checked_at)
            replayed = await self._replay_message(
                actor=actor,
                group_id=group_id,
                idempotency_key=idempotency_key,
                fingerprint=fingerprint,
                now=checked_at,
            )
            if replayed is not None:
                return replayed
            raise ChatConflictError("聊天消息正在处理中，请稍后重试") from error
        return await self._message_data_with_name(message, now=checked_at)

    async def upload_image(
        self,
        *,
        actor: ChatActorScope,
        group_id: UUID,
        original_name: str,
        content_type: str,
        content: bytes,
        idempotency_key: UUID,
        now: datetime | None = None,
    ) -> ChatImageUploadData:
        checked_at = now or datetime.now(UTC)
        try:
            normalized_name = normalize_original_name(original_name)
        except FileValidationError as error:
            raise ChatValidationError(str(error)) from error
        fingerprint = build_image_upload_fingerprint(
            group_id=group_id,
            original_name=normalized_name,
            content=content,
        )
        room = await self._room(actor=actor, group_id=group_id, require_active=True)
        existing = await self._find_idempotency(
            actor=actor,
            action=IMAGE_IDEMPOTENCY_ACTION,
            idempotency_key=idempotency_key,
        )
        if existing is not None:
            if existing.request_fingerprint != fingerprint:
                raise ChatConflictError("幂等键已用于不同的图片上传")
            if existing.status != "succeeded":
                raise ChatConflictError("图片上传正在处理中，请稍后重试")
            return ChatImageUploadData.model_validate(existing.response_json)

        if len(content) > MAX_IMAGE_BYTES:
            raise ChatImageTooLargeError(f"图片不能超过 {MAX_IMAGE_BYTES // 1024 // 1024}MB")
        if content_type not in {"image/jpeg", "image/png"}:
            raise ChatValidationError("聊天图片仅支持 JPEG 或 PNG")
        if not content:
            raise ChatValidationError("图片内容不能为空")
        async_image = (
            self.moderation.provider.enabled and self.moderation.provider.image_mode == "async"
        )
        if not async_image:
            # 同步模式（小图/测试）：上传时直接得到结论，不进入待审核状态。
            await self.moderation.enforce_image(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                group_id=room.group.id,
                user_id=actor.user_id,
                content=content,
                content_type=content_type,
            )
        try:
            stored = await self.storage.save_async(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                purpose="chat_image",
                content_type=content_type,
                content=content,
            )
        except FileValidationError as error:
            message = str(error)
            if "大小" in message:
                raise ChatImageTooLargeError(message) from error
            raise ChatValidationError(message) from error

        file_id = uuid4()
        file_record = StoredFile(
            id=file_id,
            tenant_id=actor.tenant_id,
            community_id=actor.community_id,
            object_key=stored.object_key,
            original_name=normalized_name,
            purpose="chat_image",
            content_type=stored.content_type,
            size_bytes=stored.size_bytes,
            sha256=stored.sha256,
            scan_status="clean",
            uploaded_by_member_id=room.membership.id,
            status="active",
        )
        if async_image:
            # Media check fetches the signed URL immediately, so the file row and
            # the check row must be committed before calling WeChat.
            media_check = ChatMediaCheck(
                id=uuid4(),
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                group_id=room.group.id,
                user_id=actor.user_id,
                file_id=file_id,
                trace_id=f"pending-{uuid4().hex}",
                status="pending",
                created_at=checked_at,
            )
            media_check_id = media_check.id
            self.session.add(file_record)
            await self.session.flush()
            self.session.add(media_check)
            await self.session.flush()
            try:
                await self.session.commit()
            except Exception:
                await self.session.rollback()
                self.storage.delete(stored.object_key)
                raise
            media_token, _ = self.token_manager.issue_media_token(
                file_id=file_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                group_id=room.group.id,
                now=checked_at,
            )
            media_url = f"{self.media_url_prefix}/{file_id}?token={media_token}"
            try:
                openid = await self._openid(actor.user_id)
                trace_id = await self.moderation.provider.check_image_async(
                    media_url=media_url,
                    openid=openid,
                )
                media_check.trace_id = trace_id
                response = ChatImageUploadData(
                    file_id=file_id,
                    content_type=stored.content_type,
                    size_bytes=stored.size_bytes,
                    moderation_status="pending",
                    trace_id=trace_id,
                )
                await self.session.flush()
                # Commit the real trace_id before WeChat can deliver the callback.
                await self.session.commit()
            except Exception:
                # Submitting to WeChat failed: remove the committed quarantine rows
                # and the object so no orphan file or pending check remains.
                await self.session.rollback()
                await self.session.execute(
                    delete(ChatMediaCheck).where(ChatMediaCheck.id == media_check_id)
                )
                await self.session.execute(delete(StoredFile).where(StoredFile.id == file_id))
                await self.session.commit()
                self.storage.delete(stored.object_key)
                raise
        else:
            response = ChatImageUploadData(
                file_id=file_id,
                content_type=stored.content_type,
                size_bytes=stored.size_bytes,
                moderation_status="approved",
                trace_id=None,
            )
            media_check = ChatMediaCheck(
                id=uuid4(),
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                group_id=room.group.id,
                user_id=actor.user_id,
                file_id=file_id,
                trace_id=f"sync-{uuid4().hex}",
                status="approved",
                created_at=checked_at,
                resolved_at=checked_at,
            )
            self.session.add(file_record)
            # chat_media_checks 通过复合外键引用 files；没有 relationship 时单元工作
            # 不会按表依赖排序，先 flush 文件行保证外键可见。
            await self.session.flush()
            self.session.add(media_check)
        try:
            self.session.add(
                IdempotencyRecord(
                    id=uuid4(),
                    tenant_id=actor.tenant_id,
                    user_id=actor.user_id,
                    action=IMAGE_IDEMPOTENCY_ACTION,
                    idempotency_key=idempotency_key,
                    request_fingerprint=fingerprint,
                    status="succeeded",
                    resource_type="chat_image",
                    resource_id=file_id,
                    response_status=201,
                    response_json=response.model_dump(mode="json"),
                    expires_at=checked_at + IDEMPOTENCY_TTL,
                    completed_at=checked_at,
                )
            )
            await self.session.commit()
        except IntegrityError as error:
            await self.session.rollback()
            if async_image:
                await self.session.execute(
                    delete(ChatMediaCheck).where(ChatMediaCheck.id == media_check_id)
                )
                await self.session.execute(delete(StoredFile).where(StoredFile.id == file_id))
                await self.session.commit()
            self.storage.delete(stored.object_key)
            existing = await self._find_idempotency(
                actor=actor,
                action=IMAGE_IDEMPOTENCY_ACTION,
                idempotency_key=idempotency_key,
            )
            if existing is not None and existing.request_fingerprint == fingerprint:
                return ChatImageUploadData.model_validate(existing.response_json)
            raise ChatConflictError("图片上传正在处理中，请稍后重试") from error
        except Exception:
            await self.session.rollback()
            if async_image:
                await self.session.execute(
                    delete(ChatMediaCheck).where(ChatMediaCheck.id == media_check_id)
                )
                await self.session.execute(delete(StoredFile).where(StoredFile.id == file_id))
                await self.session.commit()
            self.storage.delete(stored.object_key)
            raise
        return response

    async def mark_read(
        self,
        *,
        actor: ChatActorScope,
        group_id: UUID,
        last_message_id: UUID,
        now: datetime | None = None,
    ) -> ChatReadData:
        checked_at = now or datetime.now(UTC)
        await self._room(actor=actor, group_id=group_id)
        message = await self.session.scalar(
            select(ChatMessage).where(
                ChatMessage.id == last_message_id,
                *self._message_conditions(actor=actor, group_id=group_id),
            )
        )
        if message is None:
            raise ChatNotFoundError("消息不存在或不在当前群组")
        state = await self.session.scalar(
            select(ChatReadState)
            .where(
                ChatReadState.tenant_id == actor.tenant_id,
                ChatReadState.group_id == group_id,
                ChatReadState.user_id == actor.user_id,
            )
            .with_for_update()
        )
        if state is None:
            state = ChatReadState(
                id=uuid4(),
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                group_id=group_id,
                user_id=actor.user_id,
                last_read_message_id=message.id,
                last_read_at=message.created_at,
            )
            self.session.add(state)
        elif state.last_read_at is None or message.created_at > state.last_read_at:
            state.last_read_message_id = message.id
            state.last_read_at = message.created_at
            state.updated_at = checked_at
        try:
            await self.session.commit()
        except IntegrityError as error:
            await self.session.rollback()
            state = await self.session.scalar(
                select(ChatReadState).where(
                    ChatReadState.tenant_id == actor.tenant_id,
                    ChatReadState.group_id == group_id,
                    ChatReadState.user_id == actor.user_id,
                )
            )
            if state is None:
                raise ChatConflictError("已读状态正在更新，请稍后重试") from error
        unread_count = await self._unread_count(
            actor=actor,
            group_id=group_id,
            read_state=state,
        )
        return ChatReadData(
            group_id=group_id,
            last_read_message_id=state.last_read_message_id or message.id,
            read_at=state.last_read_at or checked_at,
            unread_count=unread_count,
        )

    async def report_message(
        self,
        *,
        actor: ChatActorScope,
        group_id: UUID,
        message_id: UUID,
        reason: str,
        now: datetime | None = None,
    ) -> ChatReportData:
        checked_at = now or datetime.now(UTC)
        await self._room(actor=actor, group_id=group_id)
        message = await self.session.scalar(
            select(ChatMessage.id).where(
                ChatMessage.id == message_id,
                *self._message_conditions(actor=actor, group_id=group_id),
            )
        )
        if message is None:
            raise ChatNotFoundError("消息不存在或不在当前群组")
        normalized_reason = " ".join((reason or "").split())
        if not 1 <= len(normalized_reason) <= 200:
            raise ChatValidationError("举报原因需为 1–200 个字符")
        existing = await self.session.scalar(
            select(ChatReport).where(
                ChatReport.message_id == message_id,
                ChatReport.reporter_user_id == actor.user_id,
            )
        )
        if existing is not None:
            return ChatReportData(report_id=existing.id, status=existing.status)
        report = ChatReport(
            id=uuid4(),
            tenant_id=actor.tenant_id,
            community_id=actor.community_id,
            group_id=group_id,
            message_id=message_id,
            reporter_user_id=actor.user_id,
            reason=normalized_reason,
            status="pending",
            created_at=checked_at,
        )
        self.session.add(report)
        try:
            await self.session.commit()
        except IntegrityError as error:
            await self.session.rollback()
            existing = await self.session.scalar(
                select(ChatReport).where(
                    ChatReport.message_id == message_id,
                    ChatReport.reporter_user_id == actor.user_id,
                )
            )
            if existing is not None:
                return ChatReportData(report_id=existing.id, status=existing.status)
            raise ChatConflictError("举报正在处理中，请稍后重试") from error
        return ChatReportData(report_id=report.id, status=report.status)

    async def list_reports(
        self,
        *,
        actor: ChatActorScope,
        group_id: UUID,
        status: str | None,
        cursor: str | None,
        page_size: int,
    ) -> ChatReportListData:
        await self._room(actor=actor, group_id=group_id)
        conditions: list[object] = [
            ChatReport.tenant_id == actor.tenant_id,
            ChatReport.community_id == actor.community_id,
            ChatReport.group_id == group_id,
        ]
        if status is not None:
            conditions.append(ChatReport.status == status)
        if cursor is not None:
            payload = decode_cursor(cursor)
            try:
                cursor_created_at = datetime.fromisoformat(str(payload["created_at"]))
                cursor_id = UUID(str(payload["id"]))
                cursor_group_id = UUID(str(payload["group_id"]))
            except (KeyError, TypeError, ValueError) as error:
                raise InvalidCursorError("report cursor is invalid") from error
            if cursor_created_at.tzinfo is None or cursor_group_id != group_id:
                raise InvalidCursorError("report cursor does not match current group")
            conditions.append(
                or_(
                    ChatReport.created_at < cursor_created_at,
                    and_(
                        ChatReport.created_at == cursor_created_at,
                        ChatReport.id < cursor_id,
                    ),
                )
            )
        rows = list(
            (
                await self.session.execute(
                    select(
                        ChatReport,
                        UserProfile.nickname,
                        ChatMessage.message_type,
                        ChatMessage.text_content,
                    )
                    .outerjoin(UserProfile, UserProfile.id == ChatReport.reporter_user_id)
                    .outerjoin(ChatMessage, ChatMessage.id == ChatReport.message_id)
                    .where(*conditions)
                    .order_by(ChatReport.created_at.desc(), ChatReport.id.desc())
                    .limit(page_size + 1)
                )
            ).all()
        )
        has_more = len(rows) > page_size
        page = rows[:page_size]
        next_cursor = None
        if has_more and page:
            last_report = page[-1][0]
            next_cursor = encode_cursor(
                {
                    "created_at": last_report.created_at.isoformat(),
                    "id": str(last_report.id),
                    "group_id": str(group_id),
                }
            )
        return ChatReportListData(
            items=[
                ChatReportItemData(
                    report_id=report.id,
                    message_id=report.message_id,
                    reporter_user_id=report.reporter_user_id,
                    reporter_name=_sender_name(report.reporter_user_id, nickname),
                    reason=report.reason,
                    status=report.status,
                    created_at=report.created_at,
                    message=ChatReportMessageData(
                        type=message_type or "text",
                        preview=_message_preview(message_type or "text", text_content),
                    ),
                )
                for report, nickname, message_type, text_content in page
            ],
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def resolve_report(
        self,
        *,
        actor: ChatActorScope,
        group_id: UUID,
        report_id: UUID,
        action: str,
        now: datetime | None = None,
    ) -> ChatReportResolutionData:
        checked_at = now or datetime.now(UTC)
        await self._room(actor=actor, group_id=group_id)
        report = await self.session.scalar(
            select(ChatReport)
            .where(
                ChatReport.id == report_id,
                ChatReport.tenant_id == actor.tenant_id,
                ChatReport.community_id == actor.community_id,
                ChatReport.group_id == group_id,
            )
            .with_for_update()
        )
        if report is None:
            raise ChatNotFoundError("举报不存在或不在当前群组")
        if report.status != "pending":
            return ChatReportResolutionData(
                report_id=report.id,
                message_id=report.message_id,
                status=report.status,
            )
        if action == "hide":
            message = await self.session.scalar(
                select(ChatMessage).where(
                    ChatMessage.id == report.message_id,
                    ChatMessage.tenant_id == actor.tenant_id,
                    ChatMessage.community_id == actor.community_id,
                    ChatMessage.group_id == group_id,
                )
            )
            if message is not None and message.deleted_at is None:
                message.deleted_at = checked_at
            report.status = "handled"
        else:
            report.status = "dismissed"
        report.handled_at = checked_at
        report.handled_by_user_id = actor.user_id
        await self.session.commit()
        return ChatReportResolutionData(
            report_id=report.id,
            message_id=report.message_id,
            status=report.status,
        )

    async def issue_ws_ticket(
        self,
        *,
        actor: ChatActorScope,
        now: datetime | None = None,
    ) -> ChatWsTicketData:
        checked_at = now or datetime.now(UTC)
        ticket, expires_at = self.token_manager.issue_ws_ticket(
            user_id=actor.user_id,
            tenant_id=actor.tenant_id,
            community_id=actor.community_id,
            now=checked_at,
        )
        return ChatWsTicketData(
            ticket=ticket,
            expires_at=expires_at,
            ws_path="/api/v1/chat/ws",
        )

    async def active_member_user_ids(
        self,
        *,
        tenant_id: UUID,
        group_id: UUID,
    ) -> set[UUID]:
        return set(
            await self.session.scalars(
                select(GroupMember.user_id).where(
                    GroupMember.tenant_id == tenant_id,
                    GroupMember.group_id == group_id,
                    GroupMember.status == "active",
                    GroupMember.deleted_at.is_(None),
                )
            )
        )

    async def image_for_download(
        self,
        *,
        file_id: UUID,
        token: str,
        now: datetime | None = None,
    ) -> tuple[str, bytes]:
        checked_at = now or datetime.now(UTC)
        try:
            claims = self.token_manager.verify_image_token(token, now=checked_at)
        except ChatTokenError:
            raise
        if claims.file_id != file_id:
            raise ChatTokenError("图片凭证与文件不匹配")
        file_record = await self.session.scalar(
            select(StoredFile).where(
                StoredFile.id == file_id,
                StoredFile.tenant_id == claims.tenant_id,
                StoredFile.community_id == claims.community_id,
                StoredFile.purpose == "chat_image",
                StoredFile.status == "active",
            )
        )
        if file_record is None:
            raise ChatNotFoundError("图片不存在")
        bound = await self.session.scalar(
            select(ChatMessage.id).where(
                ChatMessage.tenant_id == claims.tenant_id,
                ChatMessage.community_id == claims.community_id,
                ChatMessage.group_id == claims.group_id,
                ChatMessage.image_file_id == file_id,
                ChatMessage.moderation_status == "approved",
                ChatMessage.deleted_at.is_(None),
            )
        )
        if bound is None:
            raise ChatNotFoundError("图片不存在")
        try:
            content = self.storage.load(file_record.object_key)
        except FileNotFoundError as error:
            raise ChatNotFoundError("图片不存在") from error
        return file_record.content_type, content

    async def media_for_fetch(
        self,
        *,
        file_id: UUID,
        token: str,
        now: datetime | None = None,
    ) -> tuple[str, bytes]:
        """Serve a just-uploaded chat image to WeChat using a media_fetch token.

        This never exposes a permanent URL: the credential is bound to the file,
        tenant, community, group and purpose, and expires after 30 minutes.
        """

        checked_at = now or datetime.now(UTC)
        claims = self.token_manager.verify_media_token(token, now=checked_at)
        if claims.file_id != file_id:
            raise ChatTokenError("图片凭证与文件不匹配")
        file_record = await self.session.scalar(
            select(StoredFile).where(
                StoredFile.id == file_id,
                StoredFile.tenant_id == claims.tenant_id,
                StoredFile.community_id == claims.community_id,
                StoredFile.purpose == "chat_image",
                StoredFile.status == "active",
            )
        )
        if file_record is None:
            raise ChatNotFoundError("图片不存在")
        check = await self.session.scalar(
            select(ChatMediaCheck.id).where(
                ChatMediaCheck.file_id == file_id,
                ChatMediaCheck.tenant_id == claims.tenant_id,
                ChatMediaCheck.community_id == claims.community_id,
                ChatMediaCheck.group_id == claims.group_id,
            )
        )
        if check is None:
            raise ChatNotFoundError("图片不存在")
        try:
            content = self.storage.load(file_record.object_key)
        except FileNotFoundError as error:
            raise ChatNotFoundError("图片不存在") from error
        return file_record.content_type, content

    async def _room(
        self,
        *,
        actor: ChatActorScope,
        group_id: UUID,
        require_active: bool = False,
    ) -> ChatRoomContext:
        row = (
            await self.session.execute(
                select(Group, GroupMember)
                .join(
                    GroupMember,
                    and_(
                        GroupMember.tenant_id == Group.tenant_id,
                        GroupMember.group_id == Group.id,
                        GroupMember.user_id == actor.user_id,
                        GroupMember.status == "active",
                        GroupMember.deleted_at.is_(None),
                    ),
                )
                .where(
                    Group.id == group_id,
                    Group.tenant_id == actor.tenant_id,
                    Group.deleted_at.is_(None),
                    Group.status != "archived",
                    or_(
                        Group.primary_community_id == actor.community_id,
                        Group.primary_community_id.is_(None),
                    ),
                )
            )
        ).one_or_none()
        if row is None:
            raise ChatNotFoundError("当前小区中不存在可访问的群组")
        group, membership = row
        if require_active and group.status != "active":
            raise ChatReadOnlyError("群组已停用，只能查看历史消息")
        member_count = (
            await self.session.scalar(
                select(func.count())
                .select_from(GroupMember)
                .where(
                    GroupMember.tenant_id == actor.tenant_id,
                    GroupMember.group_id == group.id,
                    GroupMember.status == "active",
                    GroupMember.deleted_at.is_(None),
                )
            )
            or 0
        )
        return ChatRoomContext(group=group, membership=membership, member_count=int(member_count))

    def _message_conditions(self, *, actor: ChatActorScope, group_id: UUID) -> list[object]:
        return [
            ChatMessage.tenant_id == actor.tenant_id,
            ChatMessage.community_id == actor.community_id,
            ChatMessage.group_id == group_id,
            ChatMessage.deleted_at.is_(None),
            # 审核中的图片只对发送者可见，通过后才对群成员开放。
            or_(
                ChatMessage.moderation_status == "approved",
                ChatMessage.sender_user_id == actor.user_id,
            ),
        ]

    async def _validated_content(
        self,
        *,
        actor: ChatActorScope,
        payload: SendChatMessageRequest,
    ) -> tuple[str | None, StoredFile | None]:
        if payload.message_type == "text":
            if payload.image_file_id is not None:
                raise ChatValidationError("文本消息不能携带图片")
            return validate_text_message(payload.text), None
        if payload.text is not None:
            raise ChatValidationError("图片消息不能携带文本")
        if payload.image_file_id is None:
            raise ChatValidationError("图片消息缺少文件")
        return None, await self._resolve_image(
            actor=actor,
            image_file_id=payload.image_file_id,
        )

    async def _resolve_image(
        self,
        *,
        actor: ChatActorScope,
        image_file_id: UUID,
    ) -> StoredFile:
        file_record = await self.session.scalar(
            select(StoredFile).where(
                StoredFile.id == image_file_id,
                StoredFile.tenant_id == actor.tenant_id,
                StoredFile.community_id == actor.community_id,
            )
        )
        if file_record is None:
            raise ChatNotFoundError("图片不存在")
        if file_record.purpose != "chat_image":
            raise ChatValidationError("图片用途不是聊天图片")
        if file_record.content_type not in {"image/jpeg", "image/png"}:
            raise ChatValidationError("聊天图片仅支持 JPEG 或 PNG")
        if file_record.status != "active":
            raise ChatNotFoundError("图片不存在")
        uploader = await self.session.scalar(
            select(GroupMember.user_id).where(
                GroupMember.id == file_record.uploaded_by_member_id,
                GroupMember.tenant_id == actor.tenant_id,
                GroupMember.deleted_at.is_(None),
            )
        )
        if uploader != actor.user_id:
            raise ChatPermissionError("只能发送本人上传的图片")
        return file_record

    async def _openid(self, user_id: UUID) -> str | None:
        provider = self.moderation.provider
        if not provider.requires_openid:
            return None
        openid = await self.openid_resolver(user_id)
        if not openid:
            raise ContentSecurityUnavailableError("wechat openid is unavailable")
        return openid

    async def _image_media_check(
        self,
        *,
        actor: ChatActorScope,
        group_id: UUID,
        file_id: UUID,
    ) -> ChatMediaCheck:
        check = await self.session.scalar(
            select(ChatMediaCheck).where(
                ChatMediaCheck.file_id == file_id,
                ChatMediaCheck.tenant_id == actor.tenant_id,
                ChatMediaCheck.community_id == actor.community_id,
                ChatMediaCheck.group_id == group_id,
                ChatMediaCheck.user_id == actor.user_id,
            )
        )
        if check is None:
            raise ChatValidationError("图片尚未完成安全上传，请重新上传")
        return check

    async def _find_idempotency(
        self,
        *,
        actor: ChatActorScope,
        action: str,
        idempotency_key: UUID,
    ) -> IdempotencyRecord | None:
        return await self.session.scalar(
            select(IdempotencyRecord).where(
                IdempotencyRecord.user_id == actor.user_id,
                IdempotencyRecord.action == action,
                IdempotencyRecord.idempotency_key == idempotency_key,
            )
        )

    async def _replay_message(
        self,
        *,
        actor: ChatActorScope,
        group_id: UUID,
        idempotency_key: UUID,
        fingerprint: str,
        now: datetime,
    ) -> ChatMessageData | None:
        existing = await self._find_idempotency(
            actor=actor,
            action=MESSAGE_IDEMPOTENCY_ACTION,
            idempotency_key=idempotency_key,
        )
        if existing is None:
            return None
        if existing.request_fingerprint != fingerprint:
            raise ChatConflictError("幂等键已用于不同的聊天消息")
        if existing.status != "succeeded" or existing.resource_id is None:
            raise ChatConflictError("聊天消息正在处理中，请稍后重试")
        message = await self.session.scalar(
            select(ChatMessage).where(
                ChatMessage.id == existing.resource_id,
                ChatMessage.tenant_id == actor.tenant_id,
                ChatMessage.community_id == actor.community_id,
                ChatMessage.group_id == group_id,
                ChatMessage.deleted_at.is_(None),
            )
        )
        if message is None:
            raise ChatNotFoundError("消息不存在")
        return await self._message_data_with_name(message, now=now)

    async def _find_client_message(
        self,
        *,
        actor: ChatActorScope,
        group_id: UUID,
        client_message_id: UUID,
    ) -> ChatMessage | None:
        return await self.session.scalar(
            select(ChatMessage).where(
                ChatMessage.tenant_id == actor.tenant_id,
                ChatMessage.community_id == actor.community_id,
                ChatMessage.group_id == group_id,
                ChatMessage.sender_user_id == actor.user_id,
                ChatMessage.client_message_id == client_message_id,
                ChatMessage.deleted_at.is_(None),
            )
        )

    def _assert_same_message(
        self,
        message: ChatMessage,
        *,
        payload: SendChatMessageRequest,
    ) -> None:
        if (
            message.message_type != payload.message_type
            or message.text_content != payload.text
            or message.image_file_id != payload.image_file_id
        ):
            raise ChatConflictError("同一 client_message_id 已用于不同的消息内容")

    def _store_message_idempotency(
        self,
        *,
        actor: ChatActorScope,
        idempotency_key: UUID,
        fingerprint: str,
        message: ChatMessage,
        now: datetime,
    ) -> None:
        self.session.add(
            IdempotencyRecord(
                id=uuid4(),
                tenant_id=actor.tenant_id,
                user_id=actor.user_id,
                action=MESSAGE_IDEMPOTENCY_ACTION,
                idempotency_key=idempotency_key,
                request_fingerprint=fingerprint,
                status="succeeded",
                resource_type="chat_message",
                resource_id=message.id,
                response_status=201,
                response_json={"message_id": str(message.id)},
                expires_at=now + IDEMPOTENCY_TTL,
                completed_at=now,
            )
        )

    async def _message_data_with_name(
        self,
        message: ChatMessage,
        *,
        now: datetime,
    ) -> ChatMessageData:
        nickname = await self.session.scalar(
            select(func.coalesce(GroupMember.nickname, UserProfile.nickname))
            .select_from(ChatMessage)
            .outerjoin(UserProfile, UserProfile.id == ChatMessage.sender_user_id)
            .outerjoin(
                GroupMember,
                and_(
                    GroupMember.group_id == ChatMessage.group_id,
                    GroupMember.user_id == ChatMessage.sender_user_id,
                    GroupMember.deleted_at.is_(None),
                ),
            )
            .where(ChatMessage.id == message.id)
        )
        return self._message_data(message, nickname=nickname, now=now)

    def _message_data(
        self,
        message: ChatMessage,
        *,
        nickname: str | None,
        now: datetime,
    ) -> ChatMessageData:
        image_url = None
        if message.image_file_id is not None and message.moderation_status == "approved":
            token, _ = self.token_manager.issue_image_token(
                file_id=message.image_file_id,
                tenant_id=message.tenant_id,
                community_id=message.community_id,
                group_id=message.group_id,
                now=now,
            )
            image_url = f"{self.image_url_prefix}/{message.image_file_id}?token={token}"
        return ChatMessageData(
            message_id=message.id,
            group_id=message.group_id,
            client_message_id=message.client_message_id,
            sender_user_id=message.sender_user_id,
            sender_name=_sender_name(message.sender_user_id, nickname),
            message_type=message.message_type,
            text=message.text_content,
            image_url=image_url,
            moderation_status=message.moderation_status,
            created_at=message.created_at,
        )

    async def _last_messages(
        self,
        *,
        actor: ChatActorScope,
        group_ids: list[UUID],
    ) -> dict[UUID, ChatLastMessageData]:
        rows = (
            await self.session.execute(
                select(
                    ChatMessage.group_id,
                    ChatMessage.id,
                    ChatMessage.sender_user_id,
                    ChatMessage.message_type,
                    ChatMessage.text_content,
                    ChatMessage.created_at,
                    func.coalesce(
                        GroupMember.nickname, UserProfile.nickname
                    ).label("nickname"),
                )
                .outerjoin(UserProfile, UserProfile.id == ChatMessage.sender_user_id)
                .outerjoin(
                    GroupMember,
                    and_(
                        GroupMember.group_id == ChatMessage.group_id,
                        GroupMember.user_id == ChatMessage.sender_user_id,
                        GroupMember.deleted_at.is_(None),
                    ),
                )
                .where(
                    ChatMessage.tenant_id == actor.tenant_id,
                    ChatMessage.community_id == actor.community_id,
                    ChatMessage.group_id.in_(group_ids),
                    ChatMessage.deleted_at.is_(None),
                    ChatMessage.moderation_status == "approved",
                )
                .order_by(
                    ChatMessage.group_id,
                    ChatMessage.created_at.desc(),
                    ChatMessage.id.desc(),
                )
                .distinct(ChatMessage.group_id)
            )
        ).all()
        return {
            group_id: ChatLastMessageData(
                message_id=message_id,
                sender_name=_sender_name(sender_user_id, nickname),
                message_type=message_type,
                preview=_message_preview(message_type, text_content),
                created_at=created_at,
            )
            for (
                group_id,
                message_id,
                sender_user_id,
                message_type,
                text_content,
                created_at,
                nickname,
            ) in rows
        }

    async def _read_states(
        self,
        *,
        actor: ChatActorScope,
        group_ids: list[UUID],
    ) -> dict[UUID, ChatReadState]:
        rows = await self.session.scalars(
            select(ChatReadState).where(
                ChatReadState.tenant_id == actor.tenant_id,
                ChatReadState.user_id == actor.user_id,
                ChatReadState.group_id.in_(group_ids),
            )
        )
        return {state.group_id: state for state in rows}

    async def _read_state(
        self,
        *,
        actor: ChatActorScope,
        group_id: UUID,
    ) -> ChatReadState | None:
        return await self.session.scalar(
            select(ChatReadState).where(
                ChatReadState.tenant_id == actor.tenant_id,
                ChatReadState.user_id == actor.user_id,
                ChatReadState.group_id == group_id,
            )
        )

    async def _unread_counts(
        self,
        *,
        actor: ChatActorScope,
        group_ids: list[UUID],
        read_states: dict[UUID, ChatReadState],
    ) -> dict[UUID, int]:
        conditions: list[object] = [
            ChatMessage.tenant_id == actor.tenant_id,
            ChatMessage.community_id == actor.community_id,
            ChatMessage.group_id.in_(group_ids),
            ChatMessage.sender_user_id != actor.user_id,
            ChatMessage.deleted_at.is_(None),
        ]
        cursor_conditions: list[object] = []
        for group_id in group_ids:
            state = read_states.get(group_id)
            if state is None or state.last_read_at is None:
                cursor_conditions.append(ChatMessage.group_id == group_id)
            else:
                cursor_conditions.append(
                    and_(
                        ChatMessage.group_id == group_id,
                        ChatMessage.created_at > state.last_read_at,
                    )
                )
        conditions.append(or_(*cursor_conditions))
        rows = await self.session.execute(
            select(ChatMessage.group_id, func.count())
            .where(*conditions)
            .group_by(ChatMessage.group_id)
        )
        return {group_id: int(count) for group_id, count in rows}

    async def _unread_count(
        self,
        *,
        actor: ChatActorScope,
        group_id: UUID,
        read_state: ChatReadState | None,
    ) -> int:
        conditions: list[object] = [
            *self._message_conditions(actor=actor, group_id=group_id),
            ChatMessage.sender_user_id != actor.user_id,
        ]
        if read_state is not None and read_state.last_read_at is not None:
            conditions.append(ChatMessage.created_at > read_state.last_read_at)
        return (
            await self.session.scalar(
                select(func.count()).select_from(ChatMessage).where(*conditions)
            )
            or 0
        )
