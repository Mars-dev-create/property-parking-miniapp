from __future__ import annotations

import hashlib
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.operational_metrics import record_operational_metric
from app.domains.organization.initialization_service import IdempotencyConflictError
from app.models.audit_outbox import AuditLog, OutboxEvent
from app.models.identity_organization import GroupMember, Tenant, UserProfile
from app.models.workspace_persistence import IdempotencyRecord

type JsonValue = str | int | bool | None | Mapping[str, JsonValue] | Sequence[JsonValue]
SENSITIVE_KEYS = {
    "access_token",
    "authorization",
    "password",
    "plate_number",
    "full_plate_number",
    "full_number",
    "note",
    "phone_number",
    "refresh_token",
    "secret",
    "session_key",
    "wechat_code",
}


class GovernedActorUnavailableError(RuntimeError):
    pass


class GovernedActionInProgressError(RuntimeError):
    pass


class GovernedVersionConflictError(RuntimeError):
    pass


class SensitiveGovernancePayloadError(ValueError):
    pass


@dataclass(frozen=True)
class GovernedActionCommand:
    tenant_id: UUID
    community_id: UUID | None
    actor_user_id: UUID
    actor_member_id: UUID | None
    request_id: str
    action: str
    idempotency_key: UUID
    request_fingerprint: str
    expires_at: datetime


@dataclass(frozen=True)
class GovernedActionOutcome:
    response_status: int
    response_data: dict[str, JsonValue]
    resource_type: str
    resource_id: UUID
    before: dict[str, JsonValue]
    after: dict[str, JsonValue]
    event_type: str
    event_payload: dict[str, JsonValue]
    reason: str | None = None


@dataclass(frozen=True)
class GovernedActionResult:
    response_status: int
    response_data: dict[str, JsonValue]
    idempotency_replayed: bool = False


type Mutation = Callable[[AsyncSession], Awaitable[GovernedActionOutcome]]


def _assert_safe_payload(value: JsonValue) -> None:
    if isinstance(value, Mapping):
        for key, item in value.items():
            if key.lower() in SENSITIVE_KEYS:
                raise SensitiveGovernancePayloadError(f"sensitive field is not allowed: {key}")
            _assert_safe_payload(item)
    elif isinstance(value, Sequence) and not isinstance(value, str):
        for item in value:
            _assert_safe_payload(item)


class PostgresGovernedActionGateway:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def execute(
        self,
        command: GovernedActionCommand,
        mutation: Mutation,
        *,
        now: datetime,
    ) -> GovernedActionResult:
        if now.tzinfo is None or command.expires_at.tzinfo is None:
            raise ValueError("governed action timestamps must be timezone-aware")
        if command.expires_at <= now:
            raise ValueError("governed action expiry must be in the future")

        if self.session.in_transaction():
            if self.session.new or self.session.dirty or self.session.deleted:
                raise RuntimeError(
                    "governed action cannot adopt a transaction with pending changes"
                )
            try:
                result = await self._execute_in_transaction(command, mutation, now=now)
                await self.session.commit()
                return result
            except Exception:
                await self.session.rollback()
                raise

        async with self.session.begin():
            return await self._execute_in_transaction(command, mutation, now=now)

    async def _execute_in_transaction(
        self,
        command: GovernedActionCommand,
        mutation: Mutation,
        *,
        now: datetime,
    ) -> GovernedActionResult:
        actor = tenant = membership = None
        if command.actor_member_id is not None:
            actor, tenant, membership = (
                await self.session.execute(
                    select(UserProfile, Tenant, GroupMember)
                    .select_from(UserProfile)
                    .join(
                        Tenant,
                        (Tenant.id == command.tenant_id)
                        & (Tenant.status == "active")
                        & (Tenant.deleted_at.is_(None)),
                    )
                    .join(
                        GroupMember,
                        (GroupMember.id == command.actor_member_id)
                        & (GroupMember.tenant_id == command.tenant_id)
                        & (GroupMember.user_id == command.actor_user_id)
                        & (GroupMember.status == "active")
                        & (GroupMember.deleted_at.is_(None)),
                    )
                    .where(
                        UserProfile.id == command.actor_user_id,
                        UserProfile.status == "active",
                        UserProfile.deleted_at.is_(None),
                    )
                    .with_for_update(of=UserProfile)
                )
            ).one_or_none() or (None, None, None)
        if actor is None or tenant is None or membership is None:
            raise GovernedActorUnavailableError("active actor, tenant and membership are required")

        existing = await self.session.scalar(
            select(IdempotencyRecord).where(
                IdempotencyRecord.user_id == command.actor_user_id,
                IdempotencyRecord.action == command.action,
                IdempotencyRecord.idempotency_key == command.idempotency_key,
            )
        )
        if existing is not None:
            if existing.request_fingerprint != command.request_fingerprint:
                raise IdempotencyConflictError("idempotency key request body changed")
            if existing.status != "succeeded":
                raise GovernedActionInProgressError("governed action is not complete")
            record_operational_metric(
                name="idempotency",
                outcome="replayed",
                reason=command.action,
            )
            return GovernedActionResult(
                response_status=existing.response_status or 200,
                response_data=dict(existing.response_json),
                idempotency_replayed=True,
            )

        record = IdempotencyRecord(
            id=uuid4(),
            tenant_id=command.tenant_id,
            user_id=command.actor_user_id,
            action=command.action,
            idempotency_key=command.idempotency_key,
            request_fingerprint=command.request_fingerprint,
            status="processing",
            expires_at=command.expires_at,
        )
        self.session.add(record)
        await self.session.flush()

        outcome = await mutation(self.session)
        for payload in (
            outcome.response_data,
            outcome.before,
            outcome.after,
            outcome.event_payload,
        ):
            _assert_safe_payload(payload)

        self.session.add(
            AuditLog(
                tenant_id=command.tenant_id,
                community_id=command.community_id,
                request_id=command.request_id,
                actor_user_id=command.actor_user_id,
                actor_member_id=command.actor_member_id,
                action=command.action,
                resource_type=outcome.resource_type,
                resource_id=outcome.resource_id,
                before_json=dict(outcome.before),
                after_json=dict(outcome.after),
                reason=outcome.reason or None,
                created_at=now,
            )
        )
        dedup_key = hashlib.sha256(
            (
                f"{command.tenant_id}:{command.actor_user_id}:{command.action}:"
                f"{command.idempotency_key}"
            ).encode()
        ).hexdigest()
        self.session.add(
            OutboxEvent(
                tenant_id=command.tenant_id,
                community_id=command.community_id,
                aggregate_type=outcome.resource_type,
                aggregate_id=outcome.resource_id,
                event_type=outcome.event_type,
                payload_json=dict(outcome.event_payload),
                headers_json={
                    "request_id": command.request_id,
                    "actor_user_id": str(command.actor_user_id),
                },
                dedup_key=dedup_key,
                status="pending",
                available_at=now,
            )
        )
        record.status = "succeeded"
        record.resource_type = outcome.resource_type
        record.resource_id = outcome.resource_id
        record.response_status = outcome.response_status
        record.response_json = dict(outcome.response_data)
        record.completed_at = now
        await self.session.flush()

        return GovernedActionResult(
            response_status=outcome.response_status,
            response_data=dict(outcome.response_data),
        )
