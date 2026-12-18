from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from pydantic import SecretStr

from app.domains.organization.invitation_security import InvitationCodeManager


class InvitationCodeCollisionError(RuntimeError):
    """Raised when a generated code hash already exists."""


class InvitationCodeGenerationError(RuntimeError):
    """Raised when unique code generation exhausts its bounded retries."""


@dataclass(frozen=True)
class InvitationActorScope:
    user_id: UUID
    session_id: UUID
    tenant_id: UUID
    community_id: UUID
    member_id: UUID | None = None


@dataclass(frozen=True)
class CreateInvitationCommand:
    actor: InvitationActorScope
    idempotency_key: UUID
    group_id: UUID
    max_uses: int | None = None
    expires_in_hours: int | None = None
    request_id: str = "internal-invitation-create"


@dataclass(frozen=True)
class CreateInvitationResult:
    invitation_id: UUID
    tenant_id: UUID
    community_id: UUID
    group_id: UUID
    default_role_code: str
    code: SecretStr
    expires_at: datetime
    max_uses: int
    used_count: int
    status: str
    idempotency_replayed: bool = False


@dataclass(frozen=True)
class RevokeInvitationCommand:
    actor: InvitationActorScope
    idempotency_key: UUID
    invitation_id: UUID
    request_id: str = "internal-invitation-revoke"


@dataclass(frozen=True)
class RevokeInvitationResult:
    invitation_id: UUID
    status: str
    revoked_at: datetime
    idempotency_replayed: bool = False


@dataclass(frozen=True)
class AcceptInvitationCommand:
    user_id: UUID
    session_id: UUID
    idempotency_key: UUID
    code: SecretStr
    request_id: str = "internal-invitation-accept"


@dataclass(frozen=True)
class AcceptInvitationResult:
    invitation_id: UUID
    membership_id: UUID
    tenant_id: UUID
    community_id: UUID
    group_id: UUID
    role_code: str
    used_count: int
    max_uses: int
    invitation_status: str
    idempotency_replayed: bool = False


@dataclass(frozen=True)
class AtomicCreateInvitationSpecification:
    code: SecretStr
    code_hash: str
    code_ciphertext: str


class InvitationGateway(Protocol):
    async def create_atomic_invitation(
        self,
        *,
        command: CreateInvitationCommand,
        request_fingerprint: str,
        specification: AtomicCreateInvitationSpecification,
        now: datetime,
    ) -> CreateInvitationResult: ...

    async def revoke_atomic_invitation(
        self,
        *,
        command: RevokeInvitationCommand,
        request_fingerprint: str,
        now: datetime,
    ) -> RevokeInvitationResult: ...

    async def accept_atomic_invitation(
        self,
        *,
        command: AcceptInvitationCommand,
        code_hash: str,
        request_fingerprint: str,
        now: datetime,
    ) -> AcceptInvitationResult: ...


def _fingerprint(payload: dict[str, object]) -> str:
    canonical = json.dumps(
        {**payload, "version": 1},
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class InvitationService:
    def __init__(
        self,
        gateway: InvitationGateway,
        code_manager: InvitationCodeManager,
        *,
        generation_attempts: int = 5,
    ) -> None:
        if generation_attempts < 1:
            raise ValueError("generation_attempts must be positive")
        self.gateway = gateway
        self.code_manager = code_manager
        self.generation_attempts = generation_attempts

    async def create(
        self,
        command: CreateInvitationCommand,
        *,
        now: datetime,
    ) -> CreateInvitationResult:
        _require_aware_time(now)
        if command.max_uses is not None and not 1 <= command.max_uses <= 20:
            raise ValueError("invitation max_uses must be between 1 and 20")
        if command.expires_in_hours is not None and not 1 <= command.expires_in_hours <= 168:
            raise ValueError("invitation expiry must be between 1 and 168 hours")

        request_fingerprint = _fingerprint(
            {
                "expires_in_hours": command.expires_in_hours,
                "group_id": str(command.group_id),
                "max_uses": command.max_uses,
            }
        )
        for _ in range(self.generation_attempts):
            protected = self.code_manager.issue()
            try:
                return await self.gateway.create_atomic_invitation(
                    command=command,
                    request_fingerprint=request_fingerprint,
                    specification=AtomicCreateInvitationSpecification(
                        code=protected.code,
                        code_hash=protected.code_hash,
                        code_ciphertext=protected.code_ciphertext,
                    ),
                    now=now,
                )
            except InvitationCodeCollisionError:
                continue
        raise InvitationCodeGenerationError("unable to generate a unique invitation code")

    async def revoke(
        self,
        command: RevokeInvitationCommand,
        *,
        now: datetime,
    ) -> RevokeInvitationResult:
        _require_aware_time(now)
        return await self.gateway.revoke_atomic_invitation(
            command=command,
            request_fingerprint=_fingerprint({"invitation_id": str(command.invitation_id)}),
            now=now,
        )

    async def accept(
        self,
        command: AcceptInvitationCommand,
        *,
        now: datetime,
    ) -> AcceptInvitationResult:
        _require_aware_time(now)
        code_hash = self.code_manager.hash_code(command.code)
        return await self.gateway.accept_atomic_invitation(
            command=command,
            code_hash=code_hash,
            request_fingerprint=_fingerprint({"code_hash": code_hash}),
            now=now,
        )


def _require_aware_time(value: datetime) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("invitation operation time must be timezone-aware")
