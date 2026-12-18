from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from pydantic import SecretStr

from app.domains.identity.repository import IdentityRepository, SessionRepository
from app.domains.identity.schemas import WechatIdentity
from app.domains.identity.security import IssuedSessionTokens, SessionTokenManager
from app.models.identity_organization import Session, UserProfile


class IdentityAccountUnavailableError(PermissionError):
    """Raised when a disabled or deleted account attempts to create a session."""


@dataclass(frozen=True)
class IssuedSession:
    session_id: UUID
    tokens: IssuedSessionTokens


class IdentitySessionService:
    def __init__(
        self,
        identity_repository: IdentityRepository,
        session_repository: SessionRepository,
        token_manager: SessionTokenManager,
    ) -> None:
        self.identity_repository = identity_repository
        self.session_repository = session_repository
        self.token_manager = token_manager

    async def resolve_active_user(self, identity: WechatIdentity) -> UserProfile:
        user = await self.identity_repository.get_or_create(identity)
        if user.status != "active" or user.deleted_at is not None:
            raise IdentityAccountUnavailableError("identity account is unavailable")
        return user

    async def issue_unscoped_session(
        self,
        user: UserProfile,
        *,
        now: datetime | None = None,
    ) -> IssuedSession:
        if user.status != "active" or user.deleted_at is not None:
            raise IdentityAccountUnavailableError("identity account is unavailable")
        tokens = self.token_manager.issue(now)
        session_record = await self.session_repository.create_unscoped(
            user_id=user.id,
            tokens_access=tokens.access_token,
            tokens_refresh=tokens.refresh_token,
            issued_at=tokens.issued_at,
            expires_at=tokens.expires_at,
            refresh_expires_at=tokens.refresh_expires_at,
        )
        return IssuedSession(session_id=session_record.id, tokens=tokens)

    async def authenticate(
        self,
        access_token: SecretStr,
        *,
        now: datetime | None = None,
    ) -> Session | None:
        checked_at = now or datetime.now(UTC)
        if checked_at.tzinfo is None:
            raise ValueError("session authentication time must be timezone-aware")
        return await self.session_repository.find_active_by_access_token(
            access_token,
            now=checked_at,
        )

    async def rotate(
        self,
        current: Session,
        *,
        now: datetime | None = None,
    ) -> IssuedSession:
        checked_at = now or datetime.now(UTC)
        tokens = self.token_manager.issue(checked_at)
        await self.session_repository.revoke(current, now=checked_at)
        replacement = await self.session_repository.create(
            user_id=current.user_id,
            tokens_access=tokens.access_token,
            tokens_refresh=tokens.refresh_token,
            issued_at=tokens.issued_at,
            expires_at=tokens.expires_at,
            refresh_expires_at=tokens.refresh_expires_at,
            tenant_id=current.tenant_id,
            community_id=current.community_id,
        )
        return IssuedSession(session_id=replacement.id, tokens=tokens)
