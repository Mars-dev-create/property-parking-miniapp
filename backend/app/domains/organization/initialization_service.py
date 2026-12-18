from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Protocol
from uuid import UUID

from app.core.business_clock import DEFAULT_BUSINESS_TIMEZONE, validate_business_timezone
from app.domains.organization.schemas import (
    WorkspaceBootstrapRequest,
    WorkspaceInitializationRequest,
)


class IdempotencyConflictError(RuntimeError):
    """Raised when one idempotency key is reused with a different request body."""


class TrialPlanUnavailableError(RuntimeError):
    """Raised when no usable server-configured trial plan exists."""


@dataclass(frozen=True)
class TrialPlanDefinition:
    plan_id: UUID
    code: str
    trial_days: int


@dataclass(frozen=True)
class WorkspaceInitializationResult:
    tenant_id: UUID
    community_id: UUID
    group_id: UUID
    membership_id: UUID
    subscription_id: UUID
    trial_plan_code: str
    trial_starts_at: datetime
    trial_ends_at: datetime
    building_id: UUID | None = None
    building_name: str | None = None
    building_unit_count: int | None = None
    building_floor_count: int | None = None
    building_room_count: int | None = None
    building_special_floor_count: int | None = None
    idempotency_replayed: bool = False


@dataclass(frozen=True)
class WorkspaceInitializationCommand:
    user_id: UUID
    session_id: UUID
    idempotency_key: UUID
    request_id: str
    request: WorkspaceInitializationRequest


@dataclass(frozen=True)
class WorkspaceBootstrapCommand:
    user_id: UUID
    session_id: UUID
    idempotency_key: UUID
    request_id: str
    request: WorkspaceBootstrapRequest


@dataclass(frozen=True)
class AtomicWorkspaceSpecification:
    user_id: UUID
    session_id: UUID
    tenant_name: str
    community_name: str
    community_timezone: str
    owner_group_name: str
    owner_role_code: str
    owner_data_scope_type: str
    trial_plan: TrialPlanDefinition
    trial_starts_at: datetime
    trial_ends_at: datetime
    set_user_default_scope: bool
    bind_current_session_scope: bool


class WorkspaceInitializationGateway(Protocol):
    async def find_idempotent_result(
        self,
        *,
        user_id: UUID,
        idempotency_key: UUID,
        request_fingerprint: str,
    ) -> WorkspaceInitializationResult | None: ...

    async def get_active_trial_plan(self) -> TrialPlanDefinition | None: ...

    async def create_atomic_workspace(
        self,
        *,
        command: WorkspaceInitializationCommand,
        request_fingerprint: str,
        specification: AtomicWorkspaceSpecification,
    ) -> WorkspaceInitializationResult: ...

    async def create_atomic_workspace_with_building(
        self,
        *,
        command: WorkspaceBootstrapCommand,
        request_fingerprint: str,
        specification: AtomicWorkspaceSpecification,
    ) -> WorkspaceInitializationResult: ...


def build_initialization_fingerprint(request: WorkspaceInitializationRequest) -> str:
    canonical = json.dumps(
        {
            "community_name": request.community_name,
            "tenant_name": request.tenant_name,
            "version": 1,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_bootstrap_fingerprint(request: WorkspaceBootstrapRequest) -> str:
    canonical = json.dumps(
        {
            "community_name": request.community_name,
            "tenant_name": request.tenant_name,
            "first_building": request.first_building.model_dump(mode="json"),
            "version": 1,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class WorkspaceInitializationService:
    def __init__(self, gateway: WorkspaceInitializationGateway) -> None:
        self.gateway = gateway

    async def initialize(
        self,
        command: WorkspaceInitializationCommand,
        *,
        now: datetime,
    ) -> WorkspaceInitializationResult:
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("workspace initialization time must be timezone-aware")

        request_fingerprint = build_initialization_fingerprint(command.request)
        existing = await self.gateway.find_idempotent_result(
            user_id=command.user_id,
            idempotency_key=command.idempotency_key,
            request_fingerprint=request_fingerprint,
        )
        if existing is not None:
            return replace(existing, idempotency_replayed=True)

        trial_plan = await self.gateway.get_active_trial_plan()
        if trial_plan is None or trial_plan.trial_days <= 0:
            raise TrialPlanUnavailableError("active trial plan is unavailable")

        trial_ends_at = now + timedelta(days=trial_plan.trial_days)
        owner_group_suffix = "负责人组"
        owner_group_name = (
            command.request.community_name[: 100 - len(owner_group_suffix)] + owner_group_suffix
        )
        specification = AtomicWorkspaceSpecification(
            user_id=command.user_id,
            session_id=command.session_id,
            tenant_name=command.request.tenant_name,
            community_name=command.request.community_name,
            community_timezone=validate_business_timezone(DEFAULT_BUSINESS_TIMEZONE),
            owner_group_name=owner_group_name,
            owner_role_code="OWNER",
            owner_data_scope_type="TENANT_ALL",
            trial_plan=trial_plan,
            trial_starts_at=now,
            trial_ends_at=trial_ends_at,
            set_user_default_scope=True,
            bind_current_session_scope=True,
        )
        return await self.gateway.create_atomic_workspace(
            command=command,
            request_fingerprint=request_fingerprint,
            specification=specification,
        )


class WorkspaceBootstrapService(WorkspaceInitializationService):
    async def initialize(
        self,
        command: WorkspaceBootstrapCommand,
        *,
        now: datetime,
    ) -> WorkspaceInitializationResult:
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("workspace initialization time must be timezone-aware")

        request_fingerprint = build_bootstrap_fingerprint(command.request)
        existing = await self.gateway.find_idempotent_result(
            user_id=command.user_id,
            idempotency_key=command.idempotency_key,
            request_fingerprint=request_fingerprint,
        )
        if existing is not None:
            return replace(existing, idempotency_replayed=True)

        trial_plan = await self.gateway.get_active_trial_plan()
        if trial_plan is None or trial_plan.trial_days <= 0:
            raise TrialPlanUnavailableError("active trial plan is unavailable")

        trial_ends_at = now + timedelta(days=trial_plan.trial_days)
        owner_group_suffix = "负责人组"
        owner_group_name = (
            command.request.community_name[: 100 - len(owner_group_suffix)] + owner_group_suffix
        )
        specification = AtomicWorkspaceSpecification(
            user_id=command.user_id,
            session_id=command.session_id,
            tenant_name=command.request.tenant_name,
            community_name=command.request.community_name,
            community_timezone=validate_business_timezone(DEFAULT_BUSINESS_TIMEZONE),
            owner_group_name=owner_group_name,
            owner_role_code="OWNER",
            owner_data_scope_type="TENANT_ALL",
            trial_plan=trial_plan,
            trial_starts_at=now,
            trial_ends_at=trial_ends_at,
            set_user_default_scope=True,
            bind_current_session_scope=True,
        )
        return await self.gateway.create_atomic_workspace_with_building(
            command=command,
            request_fingerprint=request_fingerprint,
            specification=specification,
        )
