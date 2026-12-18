from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TypeVar
from uuid import UUID, uuid4

from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cursor_pagination import InvalidCursorError, decode_cursor, encode_cursor
from app.domains.governance.postgres_gateway import (
    GovernedActionCommand,
    GovernedActionOutcome,
    PostgresGovernedActionGateway,
)
from app.domains.organization.group_schemas import (
    CreateGroupRequest,
    GroupActionRequest,
    GroupAssetListData,
    GroupAssetOptionData,
    GroupAssetType,
    GroupDeletedData,
    GroupInviteCodeData,
    GroupInviteCodeRevokedData,
    GroupLeaveData,
    GroupLeaveRequest,
    GroupMutationData,
    GroupOverviewData,
    GroupResourceScopeData,
    GroupRoleOptionData,
    GroupStatus,
    GroupTransferOwnerData,
    GroupTransferOwnerRequest,
    ManagedGroupData,
    UpdateGroupRequest,
)
from app.domains.organization.group_service import build_group_action_fingerprint
from app.domains.organization.invitation_security import (
    InvitationCodeManager,
    ProtectedInvitationCode,
)
from app.domains.organization.resource_scope import (
    ResourceScope,
    building_scope_condition,
    parking_ledger_scope_condition,
    shop_scope_condition,
)
from app.models.buildings import Building
from app.models.identity_organization import (
    Community,
    Group,
    GroupMember,
    GroupMemberPermissionOverride,
    GroupResourceScope,
    Role,
    RolePermission,
    Session,
    Tenant,
    UserProfile,
)
from app.models.invitations import Invitation
from app.models.parking import ParkingLedger
from app.models.shops import Shop


@dataclass(frozen=True)
class ActiveGroupInvitation:
    code: str
    expires_at: datetime
    used_count: int
    max_uses: int


class GroupNotFoundError(LookupError):
    pass


class GroupPermissionDeniedError(PermissionError):
    pass


class GroupProtectedError(PermissionError):
    pass


class GroupDuplicateNameError(RuntimeError):
    pass


class GroupVersionConflictError(RuntimeError):
    pass


class GroupReferencedError(RuntimeError):
    pass


class GroupLeaveBlockedError(RuntimeError):
    pass


class GroupScopeInvalidError(ValueError):
    pass


@dataclass(frozen=True)
class GroupActorScope:
    user_id: UUID
    member_id: UUID
    tenant_id: UUID
    community_id: UUID
    resource_scope: ResourceScope | None = None

    @property
    def asset_scope(self) -> ResourceScope:
        return self.resource_scope or ResourceScope.none()


GroupResponse = TypeVar("GroupResponse", GroupMutationData, GroupDeletedData)


class PostgresGroupGateway:
    def __init__(
        self,
        session: AsyncSession,
        code_manager: InvitationCodeManager | None = None,
    ) -> None:
        self.session = session
        self.code_manager = code_manager

    async def overview(
        self,
        *,
        actor: GroupActorScope,
        cursor: str | None = None,
        page_size: int = 20,
        query: str | None = None,
        status: GroupStatus | None = None,
    ) -> GroupOverviewData:
        is_tenant_owner = await self._is_tenant_owner(actor)
        normalized_query = " ".join((query or "").strip().split())
        filter_signature = f"{normalized_query}|{status or ''}"
        # 统计条说的是“本小区共”，不能跟着列表的负责人范围一起收窄。
        stats_conditions = [
            Group.tenant_id == actor.tenant_id,
            Group.primary_community_id == actor.community_id,
            Group.deleted_at.is_(None),
        ]
        # 负责人组和全域团队没有 primary_community_id，只能通过本人成员关系进入当前小区的管理范围。
        member_group_ids = select(GroupMember.group_id).where(
            GroupMember.tenant_id == actor.tenant_id,
            GroupMember.user_id == actor.user_id,
            GroupMember.status == "active",
            GroupMember.deleted_at.is_(None),
        )
        base_conditions = [
            Group.tenant_id == actor.tenant_id,
            Group.deleted_at.is_(None),
            or_(
                Group.primary_community_id == actor.community_id,
                and_(
                    Group.primary_community_id.is_(None),
                    Group.id.in_(member_group_ids),
                ),
            ),
        ]
        if not is_tenant_owner:
            base_conditions.append(Group.created_by_user_id == actor.user_id)
        conditions = list(base_conditions)
        if normalized_query:
            conditions.append(Group.name.ilike(f"%{normalized_query}%"))
        if status is not None:
            conditions.append(Group.status == status)
        if cursor is not None:
            payload = decode_cursor(cursor)
            try:
                cursor_status = str(payload["status"])
                cursor_name = str(payload["name"])
                cursor_id = UUID(str(payload["id"]))
                cursor_filter = str(payload["filter"])
            except (KeyError, TypeError, ValueError) as error:
                raise InvalidCursorError("group cursor is invalid") from error
            if cursor_filter != filter_signature:
                raise InvalidCursorError("group cursor does not match current filters")
            conditions.append(
                or_(
                    Group.status > cursor_status,
                    and_(Group.status == cursor_status, Group.name > cursor_name),
                    and_(
                        Group.status == cursor_status,
                        Group.name == cursor_name,
                        Group.id > cursor_id,
                    ),
                )
            )
        rows = list(
            await self.session.scalars(
                select(Group)
                .where(*conditions)
                .order_by(Group.status, Group.name, Group.id)
                .limit(page_size + 1)
            )
        )
        has_more = len(rows) > page_size
        groups = rows[:page_size]
        roles = list(
            await self.session.scalars(
                select(Role)
                .where(
                    Role.deleted_at.is_(None),
                    Role.code != "OWNER",
                    (Role.tenant_id.is_(None) | (Role.tenant_id == actor.tenant_id)),
                )
                .order_by(Role.name, Role.code)
            )
        )
        role_by_id = {
            role.id: role
            for role in list(
                await self.session.scalars(
                    select(Role).where(
                        Role.id.in_([group.default_role_id for group in groups]),
                        Role.deleted_at.is_(None),
                    )
                )
            )
        }
        counts = await self._counts(group_ids=[group.id for group in groups])
        scopes = await self._scope_rows(group_ids=[group.id for group in groups])
        group_ids = [group.id for group in groups]
        owner_group_ids = (
            set(
                await self.session.scalars(
                    select(GroupMember.group_id)
                    .join(Role, Role.id == GroupMember.role_id)
                    .where(
                        GroupMember.group_id.in_(group_ids),
                        GroupMember.tenant_id == actor.tenant_id,
                        GroupMember.status == "active",
                        GroupMember.deleted_at.is_(None),
                        Role.code == "OWNER",
                        Role.deleted_at.is_(None),
                    )
                )
            )
            if group_ids
            else set()
        )
        community = await self.session.get(Community, actor.community_id)
        assert community is not None
        active_invitations = await self._active_invitations(group_ids)
        owner_names = await self._owner_display_names(groups)
        total_groups = int(
            await self.session.scalar(
                select(func.count()).select_from(Group).where(*stats_conditions)
            )
            or 0
        )
        active_group_count = int(
            await self.session.scalar(
                select(func.count())
                .select_from(Group)
                .where(*stats_conditions, Group.status == "active")
            )
            or 0
        )
        delete_blocked_group_ids = await self._delete_blocked_group_ids(group_ids)
        next_cursor = None
        if has_more and groups:
            last = groups[-1]
            next_cursor = encode_cursor(
                {
                    "status": last.status,
                    "name": last.name,
                    "id": str(last.id),
                    "filter": filter_signature,
                }
            )
        return GroupOverviewData(
            groups=[
                self._group_data(
                    group,
                    community_name=community.name,
                    default_role=role_by_id[group.default_role_id],
                    scope_rows=scopes.get(group.id, []),
                    active_member_count=counts.get(group.id, (0, 0))[0],
                    active_invitation_count=counts.get(group.id, (0, 0))[1],
                    is_owner_group=group.id in owner_group_ids,
                    is_group_owner=group.created_by_user_id == actor.user_id,
                    owner_display_name=owner_names.get(group.created_by_user_id),
                    invite_code=(
                        active_invitations[group.id].code
                        if group.id in active_invitations
                        else None
                    ),
                    invite_code_expires_at=(
                        active_invitations[group.id].expires_at
                        if group.id in active_invitations
                        else None
                    ),
                    invite_code_used_count=(
                        active_invitations[group.id].used_count
                        if group.id in active_invitations
                        else 0
                    ),
                    invite_code_max_uses=(
                        active_invitations[group.id].max_uses
                        if group.id in active_invitations
                        else 0
                    ),
                    can_delete=(
                        group.id not in owner_group_ids and group.id not in delete_blocked_group_ids
                    ),
                )
                for group in groups
            ],
            assignable_roles=[
                GroupRoleOptionData(
                    id=role.id,
                    code=role.code,
                    name=role.name,
                    status="active",
                )
                for role in roles
            ],
            total_groups=total_groups,
            active_group_count=active_group_count,
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def list_assets(
        self,
        *,
        actor: GroupActorScope,
        group_id: UUID,
        asset_type: GroupAssetType,
        cursor: str | None,
        page_size: int,
        query: str | None,
        selected_only: bool,
    ) -> GroupAssetListData:
        group = await self._group(actor=actor, group_id=group_id, lock=False)
        await self._require_group_manager(actor, group)
        resource_column = {
            "building": GroupResourceScope.building_id,
            "shop": GroupResourceScope.shop_id,
            "parking_ledger": GroupResourceScope.parking_ledger_id,
        }[asset_type]
        selected_ids = set(
            await self.session.scalars(
                select(resource_column).where(
                    GroupResourceScope.tenant_id == actor.tenant_id,
                    GroupResourceScope.group_id == group_id,
                    GroupResourceScope.resource_type == asset_type,
                    resource_column.is_not(None),
                )
            )
        )
        normalized_query = " ".join((query or "").strip().split())
        filter_signature = f"{asset_type}|{normalized_query}|{selected_only}"
        model, name_column = {
            "building": (Building, Building.name),
            "shop": (Shop, Shop.shop_no),
            "parking_ledger": (ParkingLedger, ParkingLedger.name),
        }[asset_type]
        conditions = [
            model.tenant_id == actor.tenant_id,
            model.community_id == actor.community_id,
            model.deleted_at.is_(None),
            self._asset_scope_condition(asset_type=asset_type, actor=actor),
        ]
        if selected_only:
            if not selected_ids:
                return GroupAssetListData(items=[], next_cursor=None, has_more=False)
            conditions.append(model.id.in_(selected_ids))
        elif selected_ids:
            conditions.append(or_(model.status != "archived", model.id.in_(selected_ids)))
        else:
            conditions.append(model.status != "archived")
        if normalized_query:
            conditions.append(name_column.ilike(f"%{normalized_query}%"))
        if cursor is not None:
            payload = decode_cursor(cursor)
            try:
                cursor_name = str(payload["name"])
                cursor_id = UUID(str(payload["id"]))
                cursor_filter = str(payload["filter"])
            except (KeyError, TypeError, ValueError) as error:
                raise InvalidCursorError("group asset cursor is invalid") from error
            if cursor_filter != filter_signature:
                raise InvalidCursorError("group asset cursor does not match current filters")
            conditions.append(
                or_(
                    name_column > cursor_name,
                    and_(name_column == cursor_name, model.id > cursor_id),
                )
            )
        rows = list(
            await self.session.scalars(
                select(model)
                .where(*conditions)
                .order_by(name_column, model.id)
                .limit(page_size + 1)
            )
        )
        has_more = len(rows) > page_size
        page = rows[:page_size]
        next_cursor = None
        if has_more and page:
            last = page[-1]
            next_cursor = encode_cursor(
                {
                    "name": str(getattr(last, name_column.key)),
                    "id": str(last.id),
                    "filter": filter_signature,
                }
            )
        return GroupAssetListData(
            items=[
                GroupAssetOptionData(
                    id=item.id,
                    name=str(getattr(item, name_column.key)),
                    status=item.status,
                    selected=item.id in selected_ids,
                )
                for item in page
            ],
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def create(
        self,
        *,
        actor: GroupActorScope,
        payload: CreateGroupRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> GroupMutationData:
        current_time = now or datetime.now(UTC)
        if self.code_manager is None:
            raise RuntimeError("invitation code manager is required")
        group_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            await self._require_unique_name(actor=actor, name=payload.name)
            default_role = await self._default_role(tenant_id=actor.tenant_id)
            group_owner_role = await self._group_owner_role(tenant_id=actor.tenant_id)
            # 群组归属小区：请求体显式指定时用它，否则落到当前会话小区。
            # 显式指定的值必须属于同一租户，禁止跨租户挂接。
            target_community_id = payload.community_id or actor.community_id
            community = await session.scalar(
                select(Community).where(
                    Community.id == target_community_id,
                    Community.tenant_id == actor.tenant_id,
                )
            )
            if community is None:
                raise GroupNotFoundError("community is unavailable")
            protected_code = await self._new_unique_code(actor)
            group = Group(
                id=group_id,
                tenant_id=actor.tenant_id,
                primary_community_id=community.id,
                name=payload.name,
                status="active",
                settings_json={},
                default_role_id=default_role.id,
                invite_expires_in_hours=24,
                invite_max_uses=20,
                created_by_user_id=actor.user_id,
            )
            session.add(group)
            await session.flush()
            invitation_expires_at = current_time + timedelta(hours=group.invite_expires_in_hours)
            session.add(
                Invitation(
                    tenant_id=actor.tenant_id,
                    group_id=group.id,
                    code_hash=protected_code.code_hash,
                    code_ciphertext=protected_code.code_ciphertext,
                    default_role_id=default_role.id,
                    created_by_user_id=actor.user_id,
                    expires_at=invitation_expires_at,
                    max_uses=group.invite_max_uses,
                    used_count=0,
                    status="active",
                )
            )
            session.add(
                GroupMember(
                    tenant_id=actor.tenant_id,
                    group_id=group.id,
                    user_id=actor.user_id,
                    role_id=group_owner_role.id,
                    data_scope_type="TEAM_SET",
                    data_scope_json={},
                    status="active",
                    joined_at=current_time,
                )
            )
            await session.flush()
            owner_name = await session.scalar(
                select(UserProfile.nickname).where(UserProfile.id == actor.user_id)
            )
            data = self._group_data(
                group,
                community_name=community.name,
                default_role=default_role,
                scope_rows=[],
                active_member_count=1,
                active_invitation_count=1,
                is_owner_group=False,
                is_group_owner=True,
                owner_display_name=owner_name,
                invite_code=protected_code.code.get_secret_value(),
                invite_code_expires_at=invitation_expires_at,
                invite_code_used_count=0,
                invite_code_max_uses=group.invite_max_uses,
                can_delete=True,
            )
            return GovernedActionOutcome(
                response_status=201,
                response_data=data.model_dump(mode="json"),
                resource_type="group",
                resource_id=group.id,
                before={},
                after=self._snapshot(group, resources=data.resources),
                event_type="group.created",
                event_payload={"group_id": str(group.id), "version": group.version},
                reason=payload.reason,
            )

        return await self._execute(
            actor=actor,
            action="group.create",
            group_id=None,
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            now=current_time,
            mutation=mutation,
            response_model=GroupMutationData,
        )

    async def update(
        self,
        *,
        actor: GroupActorScope,
        group_id: UUID,
        payload: UpdateGroupRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> GroupMutationData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            group = await self._group(actor=actor, group_id=group_id, lock=True)
            await self._require_group_manager(actor, group)
            if group.version != payload.expected_version:
                raise GroupVersionConflictError("group version changed")
            await self._require_unique_name(
                actor=actor,
                name=payload.name,
                excluding_group_id=group.id,
            )
            default_role = await session.scalar(
                select(Role).where(
                    Role.code == payload.default_role_code,
                    Role.code != "OWNER",
                    Role.deleted_at.is_(None),
                    (Role.tenant_id.is_(None) | (Role.tenant_id == actor.tenant_id)),
                )
            )
            if default_role is None:
                raise GroupScopeInvalidError("default role is unavailable")
            await self._validate_assets(actor=actor, payload=payload)
            before_rows = await self._scope_rows(group_ids=[group.id])
            before_resources = self._resource_data(before_rows.get(group.id, []))
            before = self._snapshot(group, resources=before_resources)
            group.name = payload.name
            group.default_role_id = default_role.id
            group.invite_expires_in_hours = payload.invite_expires_in_hours
            group.invite_max_uses = payload.invite_max_uses
            group.version += 1
            await session.execute(
                delete(GroupResourceScope).where(GroupResourceScope.group_id == group.id)
            )
            await self._add_scope_rows(
                group=group,
                payload=payload,
                community_id=group.primary_community_id or actor.community_id,
            )
            await self._revoke_group_sessions(
                tenant_id=group.tenant_id,
                group_id=group.id,
                now=current_time,
            )
            await session.flush()
            current_rows = await self._scope_rows(group_ids=[group.id])
            counts = await self._counts(group_ids=[group.id], now=current_time)
            owner_group = bool(
                await session.scalar(
                    select(GroupMember.id)
                    .join(Role, Role.id == GroupMember.role_id)
                    .where(
                        GroupMember.group_id == group.id,
                        GroupMember.status == "active",
                        GroupMember.deleted_at.is_(None),
                        Role.code == "OWNER",
                    )
                )
            )
            community = await session.get(Community, actor.community_id)
            assert community is not None
            active_invitations = await self._active_invitations([group.id], now=current_time)
            active_invitation = active_invitations.get(group.id)
            owner_name = await self._owner_display_name(group.created_by_user_id)
            data = self._group_data(
                group,
                community_name=community.name,
                default_role=default_role,
                scope_rows=current_rows.get(group.id, []),
                active_member_count=counts.get(group.id, (0, 0))[0],
                active_invitation_count=counts.get(group.id, (0, 0))[1],
                is_owner_group=owner_group,
                is_group_owner=group.created_by_user_id == actor.user_id,
                owner_display_name=owner_name,
                invite_code=active_invitation.code if active_invitation else None,
                invite_code_expires_at=(
                    active_invitation.expires_at if active_invitation else None
                ),
                invite_code_used_count=(active_invitation.used_count if active_invitation else 0),
                invite_code_max_uses=(active_invitation.max_uses if active_invitation else 0),
            )
            return GovernedActionOutcome(
                response_status=200,
                response_data=data.model_dump(mode="json"),
                resource_type="group",
                resource_id=group.id,
                before=before,
                after=self._snapshot(group, resources=data.resources),
                event_type="group.updated",
                event_payload={"group_id": str(group.id), "version": group.version},
                reason=payload.reason,
            )

        return await self._execute(
            actor=actor,
            action="group.update",
            group_id=group_id,
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            now=current_time,
            mutation=mutation,
            response_model=GroupMutationData,
        )

    async def transition(
        self,
        *,
        actor: GroupActorScope,
        group_id: UUID,
        action: str,
        payload: GroupActionRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> GroupMutationData:
        current_time = now or datetime.now(UTC)
        target_status = {"deactivate": "inactive", "restore": "active"}[action]

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            group = await self._group(actor=actor, group_id=group_id, lock=True)
            await self._require_group_manager(actor, group)
            if group.version != payload.expected_version:
                raise GroupVersionConflictError("group version changed")
            if group.status == target_status:
                raise GroupVersionConflictError("group is already in target status")
            if target_status == "inactive":
                await self._protect_owner_group(group.id)
            before_status = group.status
            group.status = target_status
            group.version += 1
            await self._revoke_group_sessions(
                tenant_id=group.tenant_id,
                group_id=group.id,
                now=current_time,
            )
            await session.flush()
            data = await self._current_data(actor=actor, group=group, now=current_time)
            return GovernedActionOutcome(
                response_status=200,
                response_data=data.model_dump(mode="json"),
                resource_type="group",
                resource_id=group.id,
                before={"status": before_status, "version": group.version - 1},
                after={"status": group.status, "version": group.version},
                event_type=f"group.{action}d",
                event_payload={"group_id": str(group.id), "version": group.version},
                reason=payload.reason,
            )

        return await self._execute(
            actor=actor,
            action=f"group.{action}",
            group_id=group_id,
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            now=current_time,
            mutation=mutation,
            response_model=GroupMutationData,
        )

    async def delete(
        self,
        *,
        actor: GroupActorScope,
        group_id: UUID,
        payload: GroupActionRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> GroupDeletedData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            group = await self._group(actor=actor, group_id=group_id, lock=True)
            await self._require_group_manager(actor, group)
            if group.version != payload.expected_version:
                raise GroupVersionConflictError("group version changed")
            await self._protect_owner_group(group.id)
            member_conditions = [
                GroupMember.group_id == group.id,
                GroupMember.status != "removed",
                GroupMember.deleted_at.is_(None),
            ]
            if group.created_by_user_id is not None:
                member_conditions.append(GroupMember.user_id != group.created_by_user_id)
            member_count = int(
                await session.scalar(
                    select(func.count()).select_from(GroupMember).where(*member_conditions)
                )
                or 0
            )
            if member_count:
                raise GroupReferencedError("group has other members")
            await session.execute(
                delete(GroupResourceScope).where(GroupResourceScope.group_id == group.id)
            )
            await session.delete(group)
            data = GroupDeletedData(group_id=group.id, deleted=True, idempotency_replayed=False)
            return GovernedActionOutcome(
                response_status=200,
                response_data=data.model_dump(mode="json", exclude={"idempotency_replayed"}),
                resource_type="group",
                resource_id=group.id,
                before={"name": group.name, "version": group.version},
                after={"deleted": True},
                event_type="group.deleted",
                event_payload={"group_id": str(group.id)},
                reason=payload.reason,
            )

        return await self._execute(
            actor=actor,
            action="group.delete",
            group_id=group_id,
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            now=current_time,
            mutation=mutation,
            response_model=GroupDeletedData,
        )

    async def regenerate_invite_code(
        self,
        *,
        actor: GroupActorScope,
        group_id: UUID,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> GroupInviteCodeData:
        current_time = now or datetime.now(UTC)
        if self.code_manager is None:
            raise RuntimeError("invitation code manager is required")

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            group = await self._group(actor=actor, group_id=group_id, lock=True)
            await self._require_group_manager(actor, group)
            protected = await self._new_unique_code(actor)
            old_invitations = list(
                await session.scalars(
                    select(Invitation)
                    .where(
                        Invitation.group_id == group.id,
                        Invitation.status == "active",
                        Invitation.deleted_at.is_(None),
                    )
                    .with_for_update()
                )
            )
            for old_invitation in old_invitations:
                if old_invitation.expires_at <= current_time:
                    old_invitation.status = "expired"
                else:
                    old_invitation.status = "revoked"
                    old_invitation.revoked_at = current_time
                    old_invitation.revoked_by_user_id = actor.user_id
                old_invitation.version += 1
            expires_at = current_time + timedelta(hours=group.invite_expires_in_hours)
            session.add(
                Invitation(
                    tenant_id=actor.tenant_id,
                    group_id=group.id,
                    code_hash=protected.code_hash,
                    code_ciphertext=protected.code_ciphertext,
                    default_role_id=group.default_role_id,
                    created_by_user_id=actor.user_id,
                    expires_at=expires_at,
                    max_uses=group.invite_max_uses,
                    used_count=0,
                    status="active",
                )
            )
            await session.flush()
            data = GroupInviteCodeData(
                group_id=group.id,
                code=protected.code.get_secret_value(),
                status="active",
                created_at=current_time,
                expires_at=expires_at,
                max_uses=group.invite_max_uses,
                used_count=0,
            )
            return GovernedActionOutcome(
                response_status=200,
                response_data=data.model_dump(mode="json"),
                resource_type="group",
                resource_id=group.id,
                before={"active_invitations": len(old_invitations)},
                after={"invite_code": "regenerated"},
                event_type="group.invite_code.regenerated",
                event_payload={"group_id": str(group.id)},
                reason="重新生成群组邀请码",
            )

        return await self._execute(
            actor=actor,
            action="group.invite_code.regenerate",
            group_id=group_id,
            payload={},
            idempotency_key=idempotency_key,
            request_id=request_id,
            now=current_time,
            mutation=mutation,
            response_model=GroupInviteCodeData,
        )

    async def revoke_invite_code(
        self,
        *,
        actor: GroupActorScope,
        group_id: UUID,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> GroupInviteCodeRevokedData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            group = await self._group(actor=actor, group_id=group_id, lock=True)
            await self._require_group_manager(actor, group)
            active_invitations = list(
                await session.scalars(
                    select(Invitation)
                    .where(
                        Invitation.group_id == group.id,
                        Invitation.status == "active",
                        Invitation.deleted_at.is_(None),
                    )
                    .with_for_update()
                )
            )
            for invitation in active_invitations:
                if invitation.expires_at <= current_time:
                    invitation.status = "expired"
                else:
                    invitation.status = "revoked"
                    invitation.revoked_at = current_time
                    invitation.revoked_by_user_id = actor.user_id
                invitation.version += 1
            await session.flush()
            data = GroupInviteCodeRevokedData(
                group_id=group.id,
                status="revoked",
                revoked_at=current_time,
            )
            return GovernedActionOutcome(
                response_status=200,
                response_data=data.model_dump(mode="json"),
                resource_type="group",
                resource_id=group.id,
                before={"active_invitations": len(active_invitations)},
                after={"status": "revoked"},
                event_type="group.invite_code.revoked",
                event_payload={"group_id": str(group.id)},
                reason="停用群组邀请码",
            )

        return await self._execute(
            actor=actor,
            action="group.invite_code.revoke",
            group_id=group_id,
            payload={},
            idempotency_key=idempotency_key,
            request_id=request_id,
            now=current_time,
            mutation=mutation,
            response_model=GroupInviteCodeRevokedData,
        )

    async def leave(
        self,
        *,
        actor: GroupActorScope,
        group_id: UUID,
        payload: GroupLeaveRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> GroupLeaveData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            group = await self._group(actor=actor, group_id=group_id, lock=True)
            membership = await session.scalar(
                select(GroupMember)
                .where(
                    GroupMember.group_id == group.id,
                    GroupMember.tenant_id == actor.tenant_id,
                    GroupMember.user_id == actor.user_id,
                    GroupMember.status == "active",
                    GroupMember.deleted_at.is_(None),
                )
                .with_for_update()
            )
            if membership is None:
                raise GroupNotFoundError("membership is unavailable")
            successor_user_id: UUID | None = None
            successor_membership: GroupMember | None = None
            granted_member_manage = False
            group_deleted = False
            if group.created_by_user_id == actor.user_id:
                successor_user_id = payload.successor_user_id
                if successor_user_id is not None:
                    if successor_user_id == actor.user_id:
                        raise GroupScopeInvalidError("successor must be another member")
                    successor_membership = await session.scalar(
                        select(GroupMember).where(
                            GroupMember.group_id == group.id,
                            GroupMember.user_id == successor_user_id,
                            GroupMember.status == "active",
                            GroupMember.deleted_at.is_(None),
                        )
                    )
                    if successor_membership is None:
                        raise GroupScopeInvalidError("successor is unavailable")
                else:
                    successor_membership = await session.scalar(
                        select(GroupMember)
                        .where(
                            GroupMember.group_id == group.id,
                            GroupMember.user_id != actor.user_id,
                            GroupMember.status == "active",
                            GroupMember.deleted_at.is_(None),
                        )
                        .order_by(GroupMember.joined_at, GroupMember.id)
                        .limit(1)
                    )
                    successor_user_id = (
                        successor_membership.user_id if successor_membership else None
                    )
                if successor_user_id is None:
                    other_member_count = int(
                        await session.scalar(
                            select(func.count())
                            .select_from(GroupMember)
                            .where(
                                GroupMember.group_id == group.id,
                                GroupMember.user_id != actor.user_id,
                                GroupMember.status != "removed",
                                GroupMember.deleted_at.is_(None),
                            )
                        )
                        or 0
                    )
                    if other_member_count:
                        raise GroupLeaveBlockedError(
                            "group has suspended members; handle them before leaving"
                        )
                    # 群主是最后一个成员：退出即删除空群组。
                    await self._protect_owner_group(group.id)
                    await session.execute(
                        delete(GroupResourceScope).where(GroupResourceScope.group_id == group.id)
                    )
                    await session.delete(group)
                    group_deleted = True
                else:
                    assert successor_membership is not None
                    group.created_by_user_id = successor_user_id
                    group.version += 1
                    granted_member_manage = await self._grant_group_management(
                        session=session,
                        membership=successor_membership,
                    )
                    if granted_member_manage:
                        await self._revoke_user_sessions(
                            session=session,
                            tenant_id=actor.tenant_id,
                            user_id=successor_user_id,
                            now=current_time,
                        )
            if not group_deleted:
                membership.status = "removed"
                membership.left_at = current_time
                membership.version += 1
                await session.flush()
            data = GroupLeaveData(
                group_id=group.id,
                left=True,
                successor_user_id=successor_user_id,
                group_deleted=group_deleted,
                granted_member_manage=granted_member_manage,
            )
            return GovernedActionOutcome(
                response_status=200,
                response_data=data.model_dump(mode="json"),
                resource_type="group",
                resource_id=group.id,
                before={"status": "active"},
                after={
                    "status": "deleted" if group_deleted else "removed",
                    "successor_user_id": str(successor_user_id or ""),
                    "group_deleted": group_deleted,
                    "granted_member_manage": granted_member_manage,
                },
                event_type="group.member.left",
                event_payload={
                    "group_id": str(group.id),
                    "user_id": str(actor.user_id),
                    "successor_user_id": str(successor_user_id or ""),
                    "group_deleted": group_deleted,
                    "granted_member_manage": granted_member_manage,
                },
                reason=payload.reason,
            )

        return await self._execute(
            actor=actor,
            action="group.leave",
            group_id=group_id,
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            now=current_time,
            mutation=mutation,
            response_model=GroupLeaveData,
        )

    async def transfer_owner(
        self,
        *,
        actor: GroupActorScope,
        group_id: UUID,
        payload: GroupTransferOwnerRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> GroupTransferOwnerData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            group = await self._group(actor=actor, group_id=group_id, lock=True)
            await self._require_group_manager(actor, group)
            await self._protect_owner_group(group.id)
            if group.created_by_user_id != actor.user_id:
                raise GroupPermissionDeniedError("only the group owner can transfer ownership")
            if payload.successor_user_id == group.created_by_user_id:
                raise GroupScopeInvalidError("successor is already the group owner")
            successor_membership = await session.scalar(
                select(GroupMember).where(
                    GroupMember.group_id == group.id,
                    GroupMember.user_id == payload.successor_user_id,
                    GroupMember.status == "active",
                    GroupMember.deleted_at.is_(None),
                )
            )
            if successor_membership is None:
                raise GroupScopeInvalidError("successor is unavailable")
            previous_owner_id = group.created_by_user_id
            group.created_by_user_id = payload.successor_user_id
            group.version += 1
            granted_member_manage = await self._grant_group_management(
                session=session,
                membership=successor_membership,
            )
            if granted_member_manage:
                await self._revoke_user_sessions(
                    session=session,
                    tenant_id=actor.tenant_id,
                    user_id=payload.successor_user_id,
                    now=current_time,
                )
            await session.flush()
            data = GroupTransferOwnerData(
                group_id=group.id,
                owner_user_id=payload.successor_user_id,
                granted_member_manage=granted_member_manage,
            )
            return GovernedActionOutcome(
                response_status=200,
                response_data=data.model_dump(mode="json"),
                resource_type="group",
                resource_id=group.id,
                before={"owner_user_id": str(previous_owner_id or "")},
                after={
                    "owner_user_id": str(payload.successor_user_id),
                    "granted_member_manage": granted_member_manage,
                },
                event_type="group.owner.transferred",
                event_payload={
                    "group_id": str(group.id),
                    "previous_owner_user_id": str(previous_owner_id or ""),
                    "owner_user_id": str(payload.successor_user_id),
                    "granted_member_manage": granted_member_manage,
                },
                reason=payload.reason,
            )

        return await self._execute(
            actor=actor,
            action="group.transfer_owner",
            group_id=group_id,
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            now=current_time,
            mutation=mutation,
            response_model=GroupTransferOwnerData,
        )

    async def _execute(
        self,
        *,
        actor: GroupActorScope,
        action: str,
        group_id: UUID | None,
        payload: dict[str, object],
        idempotency_key: UUID,
        request_id: str,
        now: datetime,
        mutation: Callable[[AsyncSession], Awaitable[GovernedActionOutcome]],
        response_model: type[GroupResponse],
    ) -> GroupResponse:
        result = await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action=action,
                idempotency_key=idempotency_key,
                request_fingerprint=build_group_action_fingerprint(
                    action=action,
                    group_id=group_id,
                    payload=payload,
                ),
                expires_at=now + timedelta(days=1),
            ),
            mutation,
            now=now,
        )
        return response_model.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def _is_tenant_owner(self, actor: GroupActorScope) -> bool:
        owner_user_id = await self.session.scalar(
            select(Tenant.owner_user_id).where(
                Tenant.id == actor.tenant_id,
                Tenant.status == "active",
                Tenant.deleted_at.is_(None),
            )
        )
        return owner_user_id == actor.user_id

    async def _require_group_manager(
        self,
        actor: GroupActorScope,
        group: Group | None = None,
    ) -> None:
        if await self._is_tenant_owner(actor):
            return
        if group is not None and group.created_by_user_id == actor.user_id:
            return
        raise GroupPermissionDeniedError("group owner or tenant owner is required")

    async def _owner_display_name(self, user_id: UUID | None) -> str | None:
        if user_id is None:
            return None
        return await self.session.scalar(
            select(UserProfile.nickname).where(UserProfile.id == user_id)
        )

    async def _owner_display_names(self, groups: list[Group]) -> dict[UUID, str]:
        user_ids = {
            group.created_by_user_id for group in groups if group.created_by_user_id is not None
        }
        if not user_ids:
            return {}
        rows = await self.session.execute(
            select(UserProfile.id, UserProfile.nickname).where(UserProfile.id.in_(user_ids))
        )
        return {user_id: (nickname or "群成员") for user_id, nickname in rows.all()}

    async def _active_invitations(
        self,
        group_ids: list[UUID],
        *,
        now: datetime | None = None,
    ) -> dict[UUID, ActiveGroupInvitation]:
        if not group_ids or self.code_manager is None:
            return {}
        checked_at = now or datetime.now(UTC)
        rows = await self.session.execute(
            select(
                Invitation.group_id,
                Invitation.code_ciphertext,
                Invitation.expires_at,
                Invitation.used_count,
                Invitation.max_uses,
            ).where(
                Invitation.group_id.in_(group_ids),
                Invitation.status == "active",
                Invitation.expires_at > checked_at,
                Invitation.deleted_at.is_(None),
            )
        )
        invitations: dict[UUID, ActiveGroupInvitation] = {}
        for group_id, ciphertext, expires_at, used_count, max_uses in rows.all():
            if ciphertext is None:
                continue
            try:
                code = self.code_manager.decrypt(str(ciphertext)).get_secret_value()
            except Exception:
                continue
            invitations[group_id] = ActiveGroupInvitation(
                code=code,
                expires_at=expires_at,
                used_count=used_count,
                max_uses=max_uses,
            )
        return invitations

    async def _new_unique_code(self, actor: GroupActorScope) -> ProtectedInvitationCode:
        if self.code_manager is None:
            raise RuntimeError("invitation code manager is required")
        for _ in range(5):
            protected = self.code_manager.issue()
            existing_invitation = await self.session.scalar(
                select(Invitation.id).where(Invitation.code_hash == protected.code_hash)
            )
            if existing_invitation is None:
                return protected
        raise RuntimeError("could not allocate a unique invitation code")

    async def _group(
        self,
        *,
        actor: GroupActorScope,
        group_id: UUID,
        lock: bool,
    ) -> Group:
        # 负责人组没有 primary_community_id，只能通过本人成员关系进入当前管理范围。
        member_group_ids = select(GroupMember.group_id).where(
            GroupMember.tenant_id == actor.tenant_id,
            GroupMember.user_id == actor.user_id,
            GroupMember.status == "active",
            GroupMember.deleted_at.is_(None),
        )
        statement = select(Group).where(
            Group.id == group_id,
            Group.tenant_id == actor.tenant_id,
            or_(
                Group.primary_community_id == actor.community_id,
                and_(
                    Group.primary_community_id.is_(None),
                    Group.id.in_(member_group_ids),
                ),
            ),
            Group.deleted_at.is_(None),
        )
        if lock:
            statement = statement.with_for_update()
        group = await self.session.scalar(statement)
        if group is None:
            raise GroupNotFoundError("group is unavailable")
        return group

    async def _require_unique_name(
        self,
        *,
        actor: GroupActorScope,
        name: str,
        excluding_group_id: UUID | None = None,
    ) -> None:
        conditions = [
            Group.tenant_id == actor.tenant_id,
            Group.name == name,
            Group.deleted_at.is_(None),
        ]
        if excluding_group_id is not None:
            conditions.append(Group.id != excluding_group_id)
        if await self.session.scalar(select(Group.id).where(*conditions)):
            raise GroupDuplicateNameError("group name already exists")

    async def _default_role(self, *, tenant_id: UUID) -> Role:
        role = await self.session.scalar(
            select(Role).where(
                Role.code == "SECURITY_CLEANER",
                Role.is_system.is_(True),
                Role.deleted_at.is_(None),
            )
        )
        if role is None:
            raise GroupScopeInvalidError("default role is unavailable")
        return role

    async def _group_owner_role(self, *, tenant_id: UUID) -> Role:
        role = await self.session.scalar(
            select(Role).where(
                Role.code == "MANAGER",
                Role.is_system.is_(True),
                Role.deleted_at.is_(None),
            )
        )
        if role is None:
            raise GroupScopeInvalidError("group owner role is unavailable")
        return role

    @staticmethod
    def _asset_scope_condition(*, asset_type: str, actor: GroupActorScope):
        scope = actor.asset_scope
        if asset_type == "building":
            return building_scope_condition(scope, Building.id)
        if asset_type == "shop":
            return shop_scope_condition(
                scope,
                shop_column=Shop.id,
                building_column=Shop.building_id,
            )
        return parking_ledger_scope_condition(scope, ParkingLedger.id)

    async def _validate_assets(
        self,
        *,
        actor: GroupActorScope,
        payload: UpdateGroupRequest,
    ) -> None:
        if payload.all_community:
            await self._require_community_wide_asset_scope(actor)
        scope_conditions = {
            "building": self._asset_scope_condition(asset_type="building", actor=actor),
            "shop": self._asset_scope_condition(asset_type="shop", actor=actor),
            "parking_ledger": self._asset_scope_condition(asset_type="parking_ledger", actor=actor),
        }
        checks = (
            ("building", Building, payload.building_ids),
            ("shop", Shop, payload.shop_ids),
            ("parking_ledger", ParkingLedger, payload.parking_ledger_ids),
        )
        for asset_type, model, ids in checks:
            if not ids:
                continue
            found = set(
                await self.session.scalars(
                    select(model.id).where(
                        model.id.in_(ids),
                        model.tenant_id == actor.tenant_id,
                        model.community_id == actor.community_id,
                        model.deleted_at.is_(None),
                        scope_conditions[asset_type],
                    )
                )
            )
            if found != set(ids):
                raise GroupScopeInvalidError("one or more assets are outside current scope")

    async def _require_community_wide_asset_scope(self, actor: GroupActorScope) -> None:
        """小区级资产范围仅开放给租户负责人或 TENANT_ALL 数据范围。"""
        if await self._is_tenant_owner(actor):
            return
        data_scope_type = await self.session.scalar(
            select(GroupMember.data_scope_type).where(
                GroupMember.user_id == actor.user_id,
                GroupMember.tenant_id == actor.tenant_id,
                GroupMember.data_scope_type == "TENANT_ALL",
                GroupMember.status == "active",
                GroupMember.deleted_at.is_(None),
            )
        )
        if data_scope_type != "TENANT_ALL":
            raise GroupScopeInvalidError("all-community assets require tenant-wide data scope")

    async def _add_scope_rows(
        self,
        *,
        group: Group,
        payload: UpdateGroupRequest,
        community_id: UUID,
    ) -> None:
        rows: list[GroupResourceScope] = []
        if payload.all_community:
            rows.append(
                GroupResourceScope(
                    tenant_id=group.tenant_id,
                    group_id=group.id,
                    community_id=community_id,
                    resource_type="community",
                )
            )
        else:
            rows.extend(
                GroupResourceScope(
                    tenant_id=group.tenant_id,
                    group_id=group.id,
                    community_id=community_id,
                    resource_type="building",
                    building_id=resource_id,
                )
                for resource_id in payload.building_ids
            )
            rows.extend(
                GroupResourceScope(
                    tenant_id=group.tenant_id,
                    group_id=group.id,
                    community_id=community_id,
                    resource_type="shop",
                    shop_id=resource_id,
                )
                for resource_id in payload.shop_ids
            )
            rows.extend(
                GroupResourceScope(
                    tenant_id=group.tenant_id,
                    group_id=group.id,
                    community_id=community_id,
                    resource_type="parking_ledger",
                    parking_ledger_id=resource_id,
                )
                for resource_id in payload.parking_ledger_ids
            )
        self.session.add_all(rows)

    async def _revoke_group_sessions(
        self,
        *,
        tenant_id: UUID,
        group_id: UUID,
        now: datetime,
    ) -> None:
        user_ids = list(
            await self.session.scalars(
                select(GroupMember.user_id).where(
                    GroupMember.group_id == group_id,
                    GroupMember.tenant_id == tenant_id,
                    GroupMember.status == "active",
                    GroupMember.deleted_at.is_(None),
                )
            )
        )
        if user_ids:
            await self.session.execute(
                update(Session)
                .where(
                    Session.user_id.in_(user_ids),
                    Session.tenant_id == tenant_id,
                    Session.status == "active",
                )
                .values(status="revoked", revoked_at=now, version=Session.version + 1)
            )

    async def _grant_group_management(
        self,
        *,
        session: AsyncSession,
        membership: GroupMember,
    ) -> bool:
        """确保新群主具备成员管理权限，返回是否新增了覆盖。"""
        override = await session.scalar(
            select(GroupMemberPermissionOverride).where(
                GroupMemberPermissionOverride.membership_id == membership.id,
                GroupMemberPermissionOverride.permission_code == "member.manage",
            )
        )
        if override is not None and override.allowed:
            return False
        role_allows = bool(
            await session.scalar(
                select(RolePermission.role_id).where(
                    RolePermission.role_id == membership.role_id,
                    RolePermission.permission_code == "member.manage",
                    RolePermission.allowed.is_(True),
                )
            )
        )
        if role_allows and override is None:
            return False
        if override is None:
            session.add(
                GroupMemberPermissionOverride(
                    tenant_id=membership.tenant_id,
                    membership_id=membership.id,
                    permission_code="member.manage",
                    allowed=True,
                )
            )
        else:
            override.allowed = True
            override.version += 1
        await session.flush()
        return True

    async def _revoke_user_sessions(
        self,
        *,
        session: AsyncSession,
        tenant_id: UUID,
        user_id: UUID,
        now: datetime,
    ) -> None:
        await session.execute(
            update(Session)
            .where(
                Session.user_id == user_id,
                Session.tenant_id == tenant_id,
                Session.status == "active",
            )
            .values(status="revoked", revoked_at=now, version=Session.version + 1)
        )

    async def _protect_owner_group(self, group_id: UUID) -> None:
        owner_member = await self.session.scalar(
            select(GroupMember.id)
            .join(Role, Role.id == GroupMember.role_id)
            .where(
                GroupMember.group_id == group_id,
                GroupMember.status == "active",
                GroupMember.deleted_at.is_(None),
                Role.code == "OWNER",
                Role.deleted_at.is_(None),
            )
        )
        if owner_member is not None:
            raise GroupProtectedError("owner group cannot be deactivated or deleted")

    async def _delete_blocked_group_ids(self, group_ids: list[UUID]) -> set[UUID]:
        """与 delete() 使用同一套条件，避免列表显示可删但提交被拒。"""
        if not group_ids:
            return set()
        member_rows = await self.session.scalars(
            select(GroupMember.group_id)
            .join(Group, Group.id == GroupMember.group_id)
            .where(
                GroupMember.group_id.in_(group_ids),
                GroupMember.status != "removed",
                GroupMember.deleted_at.is_(None),
                or_(
                    Group.created_by_user_id.is_(None),
                    GroupMember.user_id != Group.created_by_user_id,
                ),
            )
            .distinct()
        )
        return set(member_rows)

    async def _counts(
        self,
        *,
        group_ids: list[UUID],
        now: datetime | None = None,
    ) -> dict[UUID, tuple[int, int]]:
        if not group_ids:
            return {}
        checked_at = now or datetime.now(UTC)
        member_rows = await self.session.execute(
            select(GroupMember.group_id, func.count())
            .where(
                GroupMember.group_id.in_(group_ids),
                GroupMember.status == "active",
                GroupMember.deleted_at.is_(None),
            )
            .group_by(GroupMember.group_id)
        )
        invitation_rows = await self.session.execute(
            select(Invitation.group_id, func.count())
            .where(
                Invitation.group_id.in_(group_ids),
                Invitation.status == "active",
                Invitation.expires_at > checked_at,
                Invitation.deleted_at.is_(None),
            )
            .group_by(Invitation.group_id)
        )
        members = dict(member_rows.all())
        invitations = dict(invitation_rows.all())
        return {
            group_id: (int(members.get(group_id, 0)), int(invitations.get(group_id, 0)))
            for group_id in group_ids
        }

    async def _scope_rows(self, *, group_ids: list[UUID]) -> dict[UUID, list[GroupResourceScope]]:
        if not group_ids:
            return {}
        rows = await self.session.scalars(
            select(GroupResourceScope)
            .where(GroupResourceScope.group_id.in_(group_ids))
            .order_by(GroupResourceScope.resource_type, GroupResourceScope.id)
        )
        grouped: dict[UUID, list[GroupResourceScope]] = {}
        for row in rows:
            grouped.setdefault(row.group_id, []).append(row)
        return grouped

    async def _current_data(
        self,
        *,
        actor: GroupActorScope,
        group: Group,
        now: datetime | None = None,
    ) -> ManagedGroupData:
        role = await self.session.get(Role, group.default_role_id)
        community = await self.session.get(
            Community,
            group.primary_community_id or actor.community_id,
        )
        assert role is not None and community is not None
        counts = await self._counts(group_ids=[group.id], now=now)
        scopes = await self._scope_rows(group_ids=[group.id])
        is_owner_group = bool(
            await self.session.scalar(
                select(GroupMember.id)
                .join(Role, Role.id == GroupMember.role_id)
                .where(
                    GroupMember.group_id == group.id,
                    GroupMember.status == "active",
                    GroupMember.deleted_at.is_(None),
                    Role.code == "OWNER",
                )
            )
        )
        active_invitations = await self._active_invitations([group.id], now=now)
        active_invitation = active_invitations.get(group.id)
        owner_name = await self._owner_display_name(group.created_by_user_id)
        delete_blocked = group.id in await self._delete_blocked_group_ids([group.id])
        return self._group_data(
            group,
            community_name=community.name,
            default_role=role,
            scope_rows=scopes.get(group.id, []),
            active_member_count=counts.get(group.id, (0, 0))[0],
            active_invitation_count=counts.get(group.id, (0, 0))[1],
            is_owner_group=is_owner_group,
            is_group_owner=group.created_by_user_id == actor.user_id,
            owner_display_name=owner_name,
            invite_code=active_invitation.code if active_invitation else None,
            invite_code_expires_at=(active_invitation.expires_at if active_invitation else None),
            invite_code_used_count=(active_invitation.used_count if active_invitation else 0),
            invite_code_max_uses=(active_invitation.max_uses if active_invitation else 0),
            can_delete=not is_owner_group and not delete_blocked,
        )

    @staticmethod
    def _resource_data(rows: list[GroupResourceScope]) -> GroupResourceScopeData:
        return GroupResourceScopeData(
            all_community=any(row.resource_type == "community" for row in rows),
            building_ids=sorted([row.building_id for row in rows if row.building_id], key=str),
            shop_ids=sorted([row.shop_id for row in rows if row.shop_id], key=str),
            parking_ledger_ids=sorted(
                [row.parking_ledger_id for row in rows if row.parking_ledger_id], key=str
            ),
        )

    @classmethod
    def _group_data(
        cls,
        group: Group,
        *,
        community_name: str,
        default_role: Role,
        scope_rows: list[GroupResourceScope],
        active_member_count: int,
        active_invitation_count: int,
        is_owner_group: bool,
        is_group_owner: bool = False,
        owner_display_name: str | None = None,
        invite_code: str | None = None,
        invite_code_expires_at: datetime | None = None,
        invite_code_used_count: int = 0,
        invite_code_max_uses: int = 0,
        can_delete: bool | None = None,
    ) -> ManagedGroupData:
        return ManagedGroupData(
            group_id=group.id,
            name=group.name,
            community_id=group.primary_community_id,
            community_name=community_name,
            status=group.status,
            default_role_code=default_role.code,
            default_role_name=default_role.name,
            invite_expires_in_hours=group.invite_expires_in_hours,
            invite_max_uses=group.invite_max_uses,
            active_member_count=active_member_count,
            active_invitation_count=active_invitation_count,
            resources=cls._resource_data(scope_rows),
            version=group.version,
            is_owner_group=is_owner_group,
            is_group_owner=is_group_owner,
            owner_display_name=owner_display_name,
            invite_code=invite_code,
            invite_code_expires_at=invite_code_expires_at,
            invite_code_used_count=invite_code_used_count,
            invite_code_max_uses=invite_code_max_uses,
            can_delete=(
                can_delete
                if can_delete is not None
                else not is_owner_group and not active_member_count and not active_invitation_count
            ),
        )

    @staticmethod
    def _snapshot(
        group: Group,
        *,
        resources: GroupResourceScopeData,
    ) -> dict[str, object]:
        return {
            "name": group.name,
            "status": group.status,
            "default_role_id": str(group.default_role_id),
            "invite_expires_in_hours": group.invite_expires_in_hours,
            "invite_max_uses": group.invite_max_uses,
            "resources": resources.model_dump(mode="json"),
            "version": group.version,
        }
