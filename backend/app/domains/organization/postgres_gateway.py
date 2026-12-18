from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.buildings.persistence import persist_generated_building
from app.domains.buildings.schemas import BuildingPlanInput
from app.domains.organization.initialization_service import (
    AtomicWorkspaceSpecification,
    IdempotencyConflictError,
    TrialPlanDefinition,
    WorkspaceBootstrapCommand,
    WorkspaceInitializationCommand,
    WorkspaceInitializationResult,
)
from app.models.audit_outbox import AuditLog, OutboxEvent
from app.models.identity_organization import (
    Community,
    Group,
    GroupMember,
    GroupResourceScope,
    Role,
    Session,
    Tenant,
    UserProfile,
)
from app.models.workspace_persistence import IdempotencyRecord, Plan, Subscription

WORKSPACE_INITIALIZATION_ACTION = "workspace.initialize"


class WorkspaceActorUnavailableError(RuntimeError):
    """Raised when the current user or session cannot initialize a workspace."""


class WorkspaceAlreadyInitializedError(RuntimeError):
    """Raised when a user already has a default workspace."""


class WorkspaceInitializationInProgressError(RuntimeError):
    """Raised when an unfinished record owns the same idempotency key."""


class WorkspacePersistenceConfigurationError(RuntimeError):
    """Raised when required seed data or invariants are missing."""


class PostgresWorkspaceInitializationGateway:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def find_idempotent_result(
        self,
        *,
        user_id: UUID,
        idempotency_key: UUID,
        request_fingerprint: str,
    ) -> WorkspaceInitializationResult | None:
        record = await self.session.scalar(
            select(IdempotencyRecord)
            .where(
                IdempotencyRecord.user_id == user_id,
                IdempotencyRecord.action == WORKSPACE_INITIALIZATION_ACTION,
                IdempotencyRecord.idempotency_key == idempotency_key,
            )
            .with_for_update()
        )
        if record is None:
            return None
        if record.request_fingerprint != request_fingerprint:
            raise IdempotencyConflictError("idempotency key request body changed")
        if record.status == "processing":
            raise WorkspaceInitializationInProgressError(
                "workspace initialization is still processing"
            )
        if record.status != "succeeded":
            return None
        return _result_from_response(record.response_json)

    async def get_active_trial_plan(self) -> TrialPlanDefinition | None:
        plan = await self.session.scalar(
            select(Plan)
            .where(
                Plan.code == "TRIAL",
                Plan.status == "active",
                Plan.trial_days > 0,
                Plan.deleted_at.is_(None),
            )
            .with_for_update()
        )
        if plan is None:
            return None
        return TrialPlanDefinition(plan_id=plan.id, code=plan.code, trial_days=plan.trial_days)

    async def create_atomic_workspace(
        self,
        *,
        command: WorkspaceInitializationCommand,
        request_fingerprint: str,
        specification: AtomicWorkspaceSpecification,
    ) -> WorkspaceInitializationResult:
        return await self._create_atomic_workspace(
            command=command,
            request_fingerprint=request_fingerprint,
            specification=specification,
            building_payload=None,
        )

    async def create_atomic_workspace_with_building(
        self,
        *,
        command: WorkspaceBootstrapCommand,
        request_fingerprint: str,
        specification: AtomicWorkspaceSpecification,
    ) -> WorkspaceInitializationResult:
        return await self._create_atomic_workspace(
            command=command,
            request_fingerprint=request_fingerprint,
            specification=specification,
            building_payload=command.request.first_building,
        )

    async def _create_atomic_workspace(
        self,
        *,
        command: WorkspaceInitializationCommand | WorkspaceBootstrapCommand,
        request_fingerprint: str,
        specification: AtomicWorkspaceSpecification,
        building_payload: BuildingPlanInput | None,
    ) -> WorkspaceInitializationResult:
        try:
            existing = await self.find_idempotent_result(
                user_id=command.user_id,
                idempotency_key=command.idempotency_key,
                request_fingerprint=request_fingerprint,
            )
            if existing is not None:
                await self.session.rollback()
                return replace(existing, idempotency_replayed=True)

            user = await self.session.scalar(
                select(UserProfile)
                .where(
                    UserProfile.id == command.user_id,
                    UserProfile.status == "active",
                    UserProfile.deleted_at.is_(None),
                )
                .with_for_update()
            )
            current_session = await self.session.scalar(
                select(Session)
                .where(
                    Session.id == command.session_id,
                    Session.user_id == command.user_id,
                    Session.status == "active",
                )
                .with_for_update()
            )
            if user is None or current_session is None:
                raise WorkspaceActorUnavailableError("active user and current session are required")
            if user.default_tenant_id is not None or user.default_community_id is not None:
                raise WorkspaceAlreadyInitializedError("user already has a default workspace")

            owner_role = await self.session.scalar(
                select(Role).where(
                    Role.code == specification.owner_role_code,
                    Role.is_system.is_(True),
                    Role.deleted_at.is_(None),
                )
            )
            plan = await self.session.scalar(
                select(Plan).where(
                    Plan.id == specification.trial_plan.plan_id,
                    Plan.code == specification.trial_plan.code,
                    Plan.status == "active",
                    Plan.deleted_at.is_(None),
                )
            )
            if owner_role is None or plan is None:
                raise WorkspacePersistenceConfigurationError(
                    "owner role and active trial plan are required"
                )

            tenant_id = uuid4()
            community_id = uuid4()
            group_id = uuid4()
            membership_id = uuid4()
            subscription_id = uuid4()

            self.session.add(
                Tenant(
                    id=tenant_id,
                    name=specification.tenant_name,
                    owner_user_id=command.user_id,
                    status="active",
                )
            )
            await self.session.flush()
            self.session.add(
                Community(
                    id=community_id,
                    tenant_id=tenant_id,
                    name=specification.community_name,
                    timezone=specification.community_timezone,
                    status="active",
                )
            )
            await self.session.flush()
            self.session.add(
                Group(
                    id=group_id,
                    tenant_id=tenant_id,
                    primary_community_id=community_id,
                    name=specification.owner_group_name,
                    status="active",
                )
            )
            await self.session.flush()
            self.session.add_all(
                [
                    GroupResourceScope(
                        tenant_id=tenant_id,
                        group_id=group_id,
                        community_id=community_id,
                        resource_type="community",
                    ),
                    GroupMember(
                        id=membership_id,
                        tenant_id=tenant_id,
                        group_id=group_id,
                        user_id=command.user_id,
                        role_id=owner_role.id,
                        data_scope_type=specification.owner_data_scope_type,
                        data_scope_json={},
                        status="active",
                    ),
                    Subscription(
                        id=subscription_id,
                        tenant_id=tenant_id,
                        plan_id=plan.id,
                        status="trial",
                        source="trial",
                        starts_at=specification.trial_starts_at,
                        ends_at=specification.trial_ends_at,
                        entitlement_snapshot_json=dict(plan.entitlements_json),
                    ),
                ]
            )
            await self.session.flush()

            persisted_building = None
            if building_payload is not None:
                persisted_building = await persist_generated_building(
                    self.session,
                    tenant_id=tenant_id,
                    community_id=community_id,
                    payload=building_payload,
                )

            if specification.set_user_default_scope:
                user.default_tenant_id = tenant_id
                user.default_community_id = community_id
                user.version += 1
            if specification.bind_current_session_scope:
                current_session.tenant_id = tenant_id
                current_session.community_id = community_id
                current_session.version += 1

            result = WorkspaceInitializationResult(
                tenant_id=tenant_id,
                community_id=community_id,
                group_id=group_id,
                membership_id=membership_id,
                subscription_id=subscription_id,
                trial_plan_code=plan.code,
                trial_starts_at=specification.trial_starts_at,
                trial_ends_at=specification.trial_ends_at,
                building_id=persisted_building.building_id if persisted_building else None,
                building_name=persisted_building.name if persisted_building else None,
                building_unit_count=(persisted_building.unit_count if persisted_building else None),
                building_floor_count=(
                    persisted_building.floor_count if persisted_building else None
                ),
                building_room_count=(persisted_building.room_count if persisted_building else None),
                building_special_floor_count=(
                    persisted_building.special_floor_count if persisted_building else None
                ),
            )
            self.session.add(
                IdempotencyRecord(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    user_id=command.user_id,
                    action=WORKSPACE_INITIALIZATION_ACTION,
                    idempotency_key=command.idempotency_key,
                    request_fingerprint=request_fingerprint,
                    status="succeeded",
                    resource_type="tenant",
                    resource_id=tenant_id,
                    response_status=201,
                    response_json=_response_from_result(result),
                    expires_at=specification.trial_ends_at,
                    completed_at=specification.trial_starts_at,
                )
            )
            self.session.add(
                AuditLog(
                    tenant_id=tenant_id,
                    community_id=community_id,
                    request_id=command.request_id,
                    actor_user_id=command.user_id,
                    actor_member_id=membership_id,
                    action=WORKSPACE_INITIALIZATION_ACTION,
                    resource_type="tenant",
                    resource_id=tenant_id,
                    before_json={},
                    after_json={
                        "tenant_id": str(tenant_id),
                        "community_id": str(community_id),
                        "subscription_id": str(subscription_id),
                        **(
                            {
                                "building_id": str(persisted_building.building_id),
                                "building_name": persisted_building.name,
                                "building_unit_count": persisted_building.unit_count,
                                "building_floor_count": persisted_building.floor_count,
                                "building_room_count": persisted_building.room_count,
                                "building_special_floor_count": (
                                    persisted_building.special_floor_count
                                ),
                            }
                            if persisted_building
                            else {}
                        ),
                    },
                    reason=None,
                    created_at=specification.trial_starts_at,
                )
            )
            self.session.add(
                OutboxEvent(
                    tenant_id=tenant_id,
                    community_id=community_id,
                    aggregate_type="tenant",
                    aggregate_id=tenant_id,
                    event_type="workspace.initialized",
                    payload_json={
                        "tenant_id": str(tenant_id),
                        "community_id": str(community_id),
                        **(
                            {"building_id": str(persisted_building.building_id)}
                            if persisted_building
                            else {}
                        ),
                    },
                    headers_json={
                        "request_id": command.request_id,
                        "actor_user_id": str(command.user_id),
                    },
                    dedup_key=hashlib.sha256(
                        (
                            f"{tenant_id}:{command.user_id}:"
                            f"{WORKSPACE_INITIALIZATION_ACTION}:{command.idempotency_key}"
                        ).encode()
                    ).hexdigest(),
                    status="pending",
                    available_at=specification.trial_starts_at,
                )
            )
            await self.session.commit()
            return result
        except IntegrityError:
            await self.session.rollback()
            existing = await self.find_idempotent_result(
                user_id=command.user_id,
                idempotency_key=command.idempotency_key,
                request_fingerprint=request_fingerprint,
            )
            if existing is not None:
                await self.session.rollback()
                return replace(existing, idempotency_replayed=True)
            raise
        except Exception:
            await self.session.rollback()
            raise


def _response_from_result(result: WorkspaceInitializationResult) -> dict[str, Any]:
    response: dict[str, Any] = {
        "tenant_id": str(result.tenant_id),
        "community_id": str(result.community_id),
        "group_id": str(result.group_id),
        "membership_id": str(result.membership_id),
        "subscription_id": str(result.subscription_id),
        "trial_plan_code": result.trial_plan_code,
        "trial_starts_at": result.trial_starts_at.isoformat(),
        "trial_ends_at": result.trial_ends_at.isoformat(),
    }
    if result.building_id is not None:
        response.update(
            {
                "building_id": str(result.building_id),
                "building_name": result.building_name,
                "building_unit_count": result.building_unit_count,
                "building_floor_count": result.building_floor_count,
                "building_room_count": result.building_room_count,
                "building_special_floor_count": result.building_special_floor_count,
            }
        )
    return response


def _result_from_response(response: dict[str, object]) -> WorkspaceInitializationResult:
    try:
        return WorkspaceInitializationResult(
            tenant_id=UUID(str(response["tenant_id"])),
            community_id=UUID(str(response["community_id"])),
            group_id=UUID(str(response["group_id"])),
            membership_id=UUID(str(response["membership_id"])),
            subscription_id=UUID(str(response["subscription_id"])),
            trial_plan_code=str(response["trial_plan_code"]),
            trial_starts_at=datetime.fromisoformat(str(response["trial_starts_at"])),
            trial_ends_at=datetime.fromisoformat(str(response["trial_ends_at"])),
            building_id=(
                UUID(str(response["building_id"])) if response.get("building_id") else None
            ),
            building_name=(
                str(response["building_name"]) if response.get("building_name") else None
            ),
            building_unit_count=(
                int(response["building_unit_count"])
                if response.get("building_unit_count") is not None
                else None
            ),
            building_floor_count=(
                int(response["building_floor_count"])
                if response.get("building_floor_count") is not None
                else None
            ),
            building_room_count=(
                int(response["building_room_count"])
                if response.get("building_room_count") is not None
                else None
            ),
            building_special_floor_count=(
                int(response["building_special_floor_count"])
                if response.get("building_special_floor_count") is not None
                else None
            ),
        )
    except (KeyError, TypeError, ValueError) as error:
        raise WorkspacePersistenceConfigurationError(
            "stored workspace initialization response is invalid"
        ) from error
