from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TypeVar
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.authorization_matrix import permission_category
from app.domains.governance.postgres_gateway import (
    GovernedActionCommand,
    GovernedActionOutcome,
    PostgresGovernedActionGateway,
)
from app.domains.organization.role_schemas import (
    CopyRoleRequest,
    CreateRoleRequest,
    DeactivatedRoleData,
    DeactivateRoleRequest,
    ManagedRoleData,
    PermissionCatalogItemData,
    RoleMutationData,
    RoleOverviewData,
    UpdateRoleRequest,
)
from app.domains.organization.role_service import (
    build_role_action_fingerprint,
    custom_role_code,
)
from app.domains.subscriptions.service import (
    CurrentSubscriptionNotFoundError,
    SubscriptionQueryService,
)
from app.models.identity_organization import (
    GroupMember,
    Permission,
    Role,
    RolePermission,
    Session,
    Tenant,
)


class RoleNotFoundError(LookupError):
    pass


class RolePermissionDeniedError(PermissionError):
    pass


class RoleEntitlementRequiredError(PermissionError):
    pass


class RoleProtectedError(PermissionError):
    pass


class RoleDuplicateNameError(RuntimeError):
    pass


class RoleVersionConflictError(RuntimeError):
    pass


class RoleReferencedError(RuntimeError):
    pass


class RolePermissionCatalogError(ValueError):
    pass


RoleResponse = TypeVar("RoleResponse", RoleMutationData, DeactivatedRoleData)


@dataclass(frozen=True)
class RoleActorScope:
    user_id: UUID
    member_id: UUID
    tenant_id: UUID
    community_id: UUID


class PostgresRoleGateway:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def overview(
        self,
        *,
        actor: RoleActorScope,
        now: datetime | None = None,
    ) -> RoleOverviewData:
        checked_at = now or datetime.now(UTC)
        await self._require_owner_and_entitlement(actor=actor, now=checked_at)
        permissions = list(await self.session.scalars(select(Permission).order_by(Permission.code)))
        roles = await self._role_rows(tenant_id=actor.tenant_id)
        system_roles = [item for item in roles if item.is_system]
        custom_roles = [item for item in roles if not item.is_system]
        return RoleOverviewData(
            permissions=[
                PermissionCatalogItemData(
                    code=permission.code,
                    name=permission.name,
                    description=permission.description or "由服务端权限矩阵控制该业务能力。",
                    risk_level=permission.risk_level,
                    category=permission_category(permission.code),
                )
                for permission in permissions
            ],
            system_roles=system_roles,
            custom_roles=custom_roles,
        )

    async def create(
        self,
        *,
        actor: RoleActorScope,
        payload: CreateRoleRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> RoleMutationData:
        checked_at = now or datetime.now(UTC)
        await self._require_owner_and_entitlement(actor=actor, now=checked_at)
        permission_codes = await self._validated_permission_codes(payload.permissions)
        role_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            await self._require_unique_name(
                tenant_id=actor.tenant_id,
                name=payload.name,
            )
            role = Role(
                id=role_id,
                tenant_id=actor.tenant_id,
                code=custom_role_code(role_id),
                name=payload.name,
                is_system=False,
            )
            session.add(role)
            await session.flush()
            await self._replace_permissions(role_id=role.id, permission_codes=permission_codes)
            data = self._role_data(role, permission_codes=permission_codes, member_count=0)
            return GovernedActionOutcome(
                response_status=201,
                response_data=data.model_dump(mode="json"),
                resource_type="role",
                resource_id=role.id,
                before={},
                after=self._snapshot(role, permission_codes),
                event_type="role.created",
                event_payload={
                    "role_id": str(role.id),
                    "code": role.code,
                    "permission_count": len(permission_codes),
                    "version": role.version,
                },
                reason=payload.reason,
            )

        return await self._execute_mutation(
            actor=actor,
            action="role.create",
            role_id=None,
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            checked_at=checked_at,
            mutation=mutation,
            response_model=RoleMutationData,
        )

    async def copy(
        self,
        *,
        actor: RoleActorScope,
        source_role_id: UUID,
        payload: CopyRoleRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> RoleMutationData:
        checked_at = now or datetime.now(UTC)
        await self._require_owner_and_entitlement(actor=actor, now=checked_at)
        role_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            source = await self._find_role(
                tenant_id=actor.tenant_id,
                role_id=source_role_id,
                lock=True,
            )
            if source.code == "OWNER":
                raise RoleProtectedError("OWNER cannot be copied")
            permission_codes = set(
                await session.scalars(
                    select(RolePermission.permission_code).where(
                        RolePermission.role_id == source.id,
                        RolePermission.allowed.is_(True),
                    )
                )
            )
            await self._require_unique_name(tenant_id=actor.tenant_id, name=payload.name)
            role = Role(
                id=role_id,
                tenant_id=actor.tenant_id,
                code=custom_role_code(role_id),
                name=payload.name,
                is_system=False,
            )
            session.add(role)
            await session.flush()
            await self._replace_permissions(role_id=role.id, permission_codes=permission_codes)
            data = self._role_data(role, permission_codes=permission_codes, member_count=0)
            return GovernedActionOutcome(
                response_status=201,
                response_data=data.model_dump(mode="json"),
                resource_type="role",
                resource_id=role.id,
                before={"copied_from_role_id": str(source.id)},
                after=self._snapshot(role, permission_codes),
                event_type="role.copied",
                event_payload={
                    "role_id": str(role.id),
                    "source_role_id": str(source.id),
                    "permission_count": len(permission_codes),
                    "version": role.version,
                },
                reason=payload.reason,
            )

        return await self._execute_mutation(
            actor=actor,
            action="role.copy",
            role_id=source_role_id,
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            checked_at=checked_at,
            mutation=mutation,
            response_model=RoleMutationData,
        )

    async def update(
        self,
        *,
        actor: RoleActorScope,
        role_id: UUID,
        payload: UpdateRoleRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> RoleMutationData:
        checked_at = now or datetime.now(UTC)
        await self._require_owner_and_entitlement(actor=actor, now=checked_at)
        permission_codes = await self._validated_permission_codes(payload.permissions)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            role = await self._find_role(
                tenant_id=actor.tenant_id,
                role_id=role_id,
                lock=True,
            )
            if role.is_system:
                raise RoleProtectedError("system roles are read-only")
            if role.version != payload.expected_version:
                raise RoleVersionConflictError("role version changed")
            await self._require_unique_name(
                tenant_id=actor.tenant_id,
                name=payload.name,
                excluding_role_id=role.id,
            )
            before_permissions = set(
                await session.scalars(
                    select(RolePermission.permission_code).where(
                        RolePermission.role_id == role.id,
                        RolePermission.allowed.is_(True),
                    )
                )
            )
            before = self._snapshot(role, before_permissions)
            role.name = payload.name
            role.version += 1
            await self._replace_permissions(role_id=role.id, permission_codes=permission_codes)
            affected_user_ids = list(
                await session.scalars(
                    select(GroupMember.user_id).where(
                        GroupMember.tenant_id == actor.tenant_id,
                        GroupMember.role_id == role.id,
                        GroupMember.status == "active",
                        GroupMember.deleted_at.is_(None),
                    )
                )
            )
            if affected_user_ids:
                await session.execute(
                    update(Session)
                    .where(
                        Session.tenant_id == actor.tenant_id,
                        Session.user_id.in_(affected_user_ids),
                        Session.status == "active",
                    )
                    .values(
                        status="revoked",
                        revoked_at=checked_at,
                        version=Session.version + 1,
                    )
                )
            await session.flush()
            data = self._role_data(
                role,
                permission_codes=permission_codes,
                member_count=len(affected_user_ids),
            )
            return GovernedActionOutcome(
                response_status=200,
                response_data=data.model_dump(mode="json"),
                resource_type="role",
                resource_id=role.id,
                before=before,
                after=self._snapshot(role, permission_codes),
                event_type="role.updated",
                event_payload={
                    "role_id": str(role.id),
                    "permission_count": len(permission_codes),
                    "affected_user_count": len(set(affected_user_ids)),
                    "version": role.version,
                },
                reason=payload.reason,
            )

        return await self._execute_mutation(
            actor=actor,
            action="role.update",
            role_id=role_id,
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            checked_at=checked_at,
            mutation=mutation,
            response_model=RoleMutationData,
        )

    async def deactivate(
        self,
        *,
        actor: RoleActorScope,
        role_id: UUID,
        payload: DeactivateRoleRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> DeactivatedRoleData:
        checked_at = now or datetime.now(UTC)
        await self._require_owner_and_entitlement(actor=actor, now=checked_at)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            role = await self._find_role(
                tenant_id=actor.tenant_id,
                role_id=role_id,
                lock=True,
            )
            if role.is_system:
                raise RoleProtectedError("system roles cannot be deactivated")
            if role.version != payload.expected_version:
                raise RoleVersionConflictError("role version changed")
            active_member_count = await session.scalar(
                select(func.count())
                .select_from(GroupMember)
                .where(
                    GroupMember.tenant_id == actor.tenant_id,
                    GroupMember.role_id == role.id,
                    GroupMember.status == "active",
                    GroupMember.deleted_at.is_(None),
                )
            )
            if active_member_count:
                raise RoleReferencedError("role is assigned to active members")
            before_permissions = set(
                await session.scalars(
                    select(RolePermission.permission_code).where(
                        RolePermission.role_id == role.id,
                        RolePermission.allowed.is_(True),
                    )
                )
            )
            before = self._snapshot(role, before_permissions)
            role.deleted_at = checked_at
            role.version += 1
            await session.flush()
            data = DeactivatedRoleData(
                role_id=role.id,
                code=role.code,
                name=role.name,
                version=role.version,
                deactivated=True,
                idempotency_replayed=False,
            )
            return GovernedActionOutcome(
                response_status=200,
                response_data=data.model_dump(mode="json", exclude={"idempotency_replayed"}),
                resource_type="role",
                resource_id=role.id,
                before=before,
                after={"deactivated": True, "version": role.version},
                event_type="role.deactivated",
                event_payload={
                    "role_id": str(role.id),
                    "code": role.code,
                    "version": role.version,
                },
                reason=payload.reason,
            )

        return await self._execute_mutation(
            actor=actor,
            action="role.deactivate",
            role_id=role_id,
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            checked_at=checked_at,
            mutation=mutation,
            response_model=DeactivatedRoleData,
        )

    async def _require_owner_and_entitlement(
        self,
        *,
        actor: RoleActorScope,
        now: datetime,
    ) -> None:
        owner_user_id = await self.session.scalar(
            select(Tenant.owner_user_id).where(
                Tenant.id == actor.tenant_id,
                Tenant.status == "active",
                Tenant.deleted_at.is_(None),
            )
        )
        if owner_user_id != actor.user_id:
            raise RolePermissionDeniedError("tenant owner is required")
        try:
            snapshot = await SubscriptionQueryService(self.session).current_entitlements(
                tenant_id=actor.tenant_id,
                now=now,
            )
        except CurrentSubscriptionNotFoundError as error:
            raise RoleEntitlementRequiredError("custom RBAC entitlement is unavailable") from error
        entitlement = next(
            (item for item in snapshot.entitlements if item.code == "custom_rbac.enabled"),
            None,
        )
        if entitlement is None or not entitlement.write_allowed:
            raise RoleEntitlementRequiredError("custom RBAC entitlement is unavailable")

    async def _validated_permission_codes(
        self,
        permissions: dict[str, bool],
    ) -> set[str]:
        catalog = set(await self.session.scalars(select(Permission.code)))
        if not catalog or set(permissions) != catalog:
            raise RolePermissionCatalogError("the complete server permission catalog is required")
        return {code for code, allowed in permissions.items() if allowed}

    async def _find_role(
        self,
        *,
        tenant_id: UUID,
        role_id: UUID,
        lock: bool = False,
    ) -> Role:
        statement = select(Role).where(
            Role.id == role_id,
            Role.deleted_at.is_(None),
            (Role.tenant_id.is_(None) | (Role.tenant_id == tenant_id)),
        )
        if lock:
            statement = statement.with_for_update()
        role = await self.session.scalar(statement)
        if role is None:
            raise RoleNotFoundError("role is unavailable")
        return role

    async def _require_unique_name(
        self,
        *,
        tenant_id: UUID,
        name: str,
        excluding_role_id: UUID | None = None,
    ) -> None:
        statement = select(Role.id).where(
            Role.tenant_id == tenant_id,
            Role.name == name,
            Role.deleted_at.is_(None),
        )
        if excluding_role_id is not None:
            statement = statement.where(Role.id != excluding_role_id)
        if await self.session.scalar(statement) is not None:
            raise RoleDuplicateNameError("active role name already exists")

    async def _replace_permissions(
        self,
        *,
        role_id: UUID,
        permission_codes: set[str],
    ) -> None:
        await self.session.execute(delete(RolePermission).where(RolePermission.role_id == role_id))
        self.session.add_all(
            [
                RolePermission(
                    role_id=role_id,
                    permission_code=permission.code,
                    allowed=permission.code in permission_codes,
                )
                for permission in await self.session.scalars(
                    select(Permission).order_by(Permission.code)
                )
            ]
        )
        await self.session.flush()

    async def _role_rows(self, *, tenant_id: UUID) -> list[ManagedRoleData]:
        rows = (
            await self.session.execute(
                select(
                    Role,
                    RolePermission.permission_code,
                    func.count(func.distinct(GroupMember.id)).filter(
                        GroupMember.status == "active",
                        GroupMember.deleted_at.is_(None),
                    ),
                )
                .outerjoin(
                    RolePermission,
                    (RolePermission.role_id == Role.id) & RolePermission.allowed.is_(True),
                )
                .outerjoin(
                    GroupMember,
                    (GroupMember.role_id == Role.id) & (GroupMember.tenant_id == tenant_id),
                )
                .where(
                    Role.deleted_at.is_(None),
                    (Role.tenant_id.is_(None) | (Role.tenant_id == tenant_id)),
                )
                .group_by(Role.id, RolePermission.permission_code)
                .order_by(Role.is_system.desc(), Role.name, Role.code)
            )
        ).all()
        roles: dict[UUID, Role] = {}
        permissions_by_role: dict[UUID, set[str]] = {}
        member_counts: dict[UUID, int] = {}
        for role, permission_code, member_count in rows:
            roles[role.id] = role
            if permission_code is not None:
                permissions_by_role.setdefault(role.id, set()).add(permission_code)
            member_counts[role.id] = max(member_counts.get(role.id, 0), int(member_count))
        return [
            self._role_data(
                role,
                permission_codes=permissions_by_role.get(role.id, set()),
                member_count=member_counts.get(role.id, 0),
            )
            for role in roles.values()
        ]

    @staticmethod
    def _role_data(
        role: Role,
        *,
        permission_codes: set[str],
        member_count: int,
    ) -> ManagedRoleData:
        protected = role.is_system
        return ManagedRoleData(
            role_id=role.id,
            code=role.code,
            name=role.name,
            is_system=role.is_system,
            permissions=sorted(permission_codes),
            permission_count=len(permission_codes),
            active_member_count=member_count,
            version=role.version,
            can_copy=not (role.is_system and role.code == "OWNER"),
            can_edit=not protected,
            can_deactivate=not protected and member_count == 0,
        )

    @staticmethod
    def _snapshot(role: Role, permission_codes: set[str]) -> dict[str, object]:
        return {
            "code": role.code,
            "name": role.name,
            "is_system": role.is_system,
            "permissions": sorted(permission_codes),
            "version": role.version,
        }

    async def _execute_mutation(
        self,
        *,
        actor: RoleActorScope,
        action: str,
        role_id: UUID | None,
        payload: dict[str, object],
        idempotency_key: UUID,
        request_id: str,
        checked_at: datetime,
        mutation: Callable[[AsyncSession], Awaitable[GovernedActionOutcome]],
        response_model: type[RoleResponse],
    ) -> RoleResponse:
        try:
            result = await PostgresGovernedActionGateway(self.session).execute(
                GovernedActionCommand(
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    actor_user_id=actor.user_id,
                    actor_member_id=actor.member_id,
                    request_id=request_id,
                    action=action,
                    idempotency_key=idempotency_key,
                    request_fingerprint=build_role_action_fingerprint(
                        action=action,
                        role_id=role_id,
                        payload=payload,
                    ),
                    expires_at=checked_at + timedelta(days=1),
                ),
                mutation,
                now=checked_at,
            )
        except IntegrityError as error:
            raise RoleDuplicateNameError("active role name already exists") from error
        return response_model.model_validate(
            {
                **result.response_data,
                "idempotency_replayed": result.idempotency_replayed,
            }
        )
