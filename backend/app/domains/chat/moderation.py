from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal, Protocol
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.identity.security import IdentityCiphertextError, IdentityProtector
from app.models.chat import ChatModerationRecord
from app.models.identity_organization import UserProfile

ContentSecuritySuggest = Literal["pass", "review", "risky"]
ModerationVerdict = Literal["risky", "review", "unavailable"]
ModerationTargetType = Literal["message", "image"]


class ContentSecurityUnavailableError(RuntimeError):
    """The content security check could not produce a trustworthy verdict."""


class ChatContentRejectedError(ValueError):
    """The content security provider rejected the submitted text or image."""


@dataclass(frozen=True)
class ContentSecurityVerdict:
    allowed: bool
    suggest: ContentSecuritySuggest
    label: int | None = None

    @classmethod
    def passed(cls) -> ContentSecurityVerdict:
        return cls(allowed=True, suggest="pass", label=None)


class ContentSecurityProvider(Protocol):
    @property
    def enabled(self) -> bool: ...

    @property
    def requires_openid(self) -> bool: ...

    @property
    def image_mode(self) -> Literal["sync", "async"]: ...

    async def check_text(
        self,
        content: str,
        openid: str | None,
    ) -> ContentSecurityVerdict: ...

    async def check_image(
        self,
        content: bytes,
        content_type: str,
        openid: str | None,
    ) -> ContentSecurityVerdict: ...

    async def check_image_async(
        self,
        *,
        media_url: str,
        openid: str | None,
    ) -> str:
        """Submit an image URL to mediaCheckAsync and return its trace_id."""
        ...


class DisabledContentSecurityProvider:
    """Development/test provider that approves every submission."""

    name = "disabled"
    enabled = False
    requires_openid = False
    image_mode: Literal["sync", "async"] = "sync"

    async def check_text(self, content: str, openid: str | None) -> ContentSecurityVerdict:
        del content, openid
        return ContentSecurityVerdict.passed()

    async def check_image(
        self,
        content: bytes,
        content_type: str,
        openid: str | None,
    ) -> ContentSecurityVerdict:
        del content, content_type, openid
        return ContentSecurityVerdict.passed()

    async def check_image_async(
        self,
        *,
        media_url: str,
        openid: str | None,
    ) -> str:
        del media_url, openid
        raise ContentSecurityUnavailableError("content security is disabled")


class ChatOpenIdResolver:
    """Decrypts the actor's WeChat openid only for the content security provider."""

    def __init__(self, session: AsyncSession, *, protector: IdentityProtector | None) -> None:
        self.session = session
        self.protector = protector

    async def __call__(self, user_id: UUID) -> str | None:
        if self.protector is None:
            raise ContentSecurityUnavailableError("identity protector is not configured")
        ciphertext = await self.session.scalar(
            select(UserProfile.wechat_openid_ciphertext).where(UserProfile.id == user_id)
        )
        if not ciphertext:
            raise ContentSecurityUnavailableError("wechat openid is unavailable")
        try:
            openid = self.protector.decrypt_identifier(ciphertext)
        except IdentityCiphertextError as error:
            raise ContentSecurityUnavailableError("wechat openid cannot be decrypted") from error
        return openid or None


def _provider_name(provider: ContentSecurityProvider) -> str:
    name = getattr(provider, "name", None)
    if isinstance(name, str) and name:
        return name
    return type(provider).__name__


class ChatModerationService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        provider: ContentSecurityProvider,
        openid_resolver: Callable[[UUID], Awaitable[str | None]],
    ) -> None:
        self.session = session
        self.provider = provider
        self.openid_resolver = openid_resolver

    async def enforce_text(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        group_id: UUID,
        user_id: UUID,
        content: str,
        client_message_id: UUID,
    ) -> None:
        if not self.provider.enabled:
            return
        await self._enforce(
            tenant_id=tenant_id,
            community_id=community_id,
            group_id=group_id,
            user_id=user_id,
            target_type="message",
            client_message_id=client_message_id,
            file_id=None,
            check=lambda openid: self.provider.check_text(content, openid),
            rejection_message="消息包含违规内容，请修改后重新发送",
        )

    async def enforce_image(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        group_id: UUID,
        user_id: UUID,
        content: bytes,
        content_type: str,
    ) -> None:
        if not self.provider.enabled:
            return
        await self._enforce(
            tenant_id=tenant_id,
            community_id=community_id,
            group_id=group_id,
            user_id=user_id,
            target_type="image",
            client_message_id=None,
            file_id=None,
            check=lambda openid: self.provider.check_image(content, content_type, openid),
            rejection_message="图片包含违规内容，请更换后重新上传",
        )

    async def _enforce(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        group_id: UUID,
        user_id: UUID,
        target_type: ModerationTargetType,
        client_message_id: UUID | None,
        file_id: UUID | None,
        check: Callable[[str | None], Awaitable[ContentSecurityVerdict]],
        rejection_message: str,
    ) -> None:
        try:
            openid = await self._openid(user_id)
            verdict = await check(openid)
        except ContentSecurityUnavailableError:
            await self._record(
                tenant_id=tenant_id,
                community_id=community_id,
                group_id=group_id,
                user_id=user_id,
                target_type=target_type,
                client_message_id=client_message_id,
                file_id=file_id,
                verdict="unavailable",
                label=None,
            )
            raise
        if verdict.allowed:
            return
        moderation_verdict: ModerationVerdict = "risky" if verdict.suggest == "risky" else "review"
        await self._record(
            tenant_id=tenant_id,
            community_id=community_id,
            group_id=group_id,
            user_id=user_id,
            target_type=target_type,
            client_message_id=client_message_id,
            file_id=file_id,
            verdict=moderation_verdict,
            label=verdict.label,
        )
        raise ChatContentRejectedError(rejection_message)

    async def _openid(self, user_id: UUID) -> str | None:
        if not self.provider.requires_openid:
            return None
        openid = await self.openid_resolver(user_id)
        if not openid:
            raise ContentSecurityUnavailableError("wechat openid is unavailable")
        return openid

    async def _record(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        group_id: UUID,
        user_id: UUID,
        target_type: ModerationTargetType,
        client_message_id: UUID | None,
        file_id: UUID | None,
        verdict: ModerationVerdict,
        label: int | None,
    ) -> None:
        self.session.add(
            ChatModerationRecord(
                id=uuid4(),
                tenant_id=tenant_id,
                community_id=community_id,
                group_id=group_id,
                user_id=user_id,
                target_type=target_type,
                client_message_id=client_message_id,
                file_id=file_id,
                verdict=verdict,
                label=label,
                provider=_provider_name(self.provider),
                created_at=datetime.now(UTC),
            )
        )
        await self.session.commit()
