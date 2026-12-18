from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, case, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cursor_pagination import InvalidCursorError, decode_cursor, encode_cursor
from app.domains.governance.postgres_gateway import (
    GovernedActionCommand,
    GovernedActionOutcome,
    PostgresGovernedActionGateway,
)
from app.domains.organization.member_schemas import (
    ManagedMemberData,
    MemberBuildingData,
    MemberBuildingListData,
    MemberGroupData,
    MemberGroupListData,
    MemberListData,
    MemberMetadataData,
    MemberPermissionData,
    MemberRoleData,
    MemberStatus,
    UpdateMemberData,
    UpdateMemberPermissionsRequest,
    UpdateMemberRequest,
)
from app.domains.organization.member_service import build_member_action_fingerprint
from app.domains.organization.resource_scope import (
    ResourceScope,
    building_scope_condition,
)
from app.models.buildings import Building
from app.models.identity_organization import (
    Community,
    Group,
    GroupMember,
    GroupMemberPermissionOverride,
    GroupResourceScope,
    Permission,
    Role,
    RolePermission,
    Session,
    Tenant,
    UserProfile,
    UserSubjectBinding,
)
from app.models.invitations import Invitation
from app.models.people import Subject


class MemberNotFoundError(RuntimeError):
    pass


class MemberPermissionError(PermissionError):
    pass


class MemberScopeInvalidError(ValueError):
    pass


class MemberVersionConflictError(RuntimeError):
    pass


@dataclass(frozen=True)
class MemberActorScope:
    user_id: UUID
    member_id: UUID
    tenant_id: UUID
    community_id: UUID
    permissions: frozenset[str] = frozenset()
    resource_scope: ResourceScope | None = None

    @property
    def asset_scope(self) -> ResourceScope:
        return self.resource_scope or ResourceScope.none()


def _group_in_actor_scope(actor: MemberActorScope):
    """小区群组之外，还要包含本人所在的无归属小区群组（负责人组/全域团队）。"""
    member_group_ids = select(GroupMember.group_id).where(
        GroupMember.tenant_id == actor.tenant_id,
        GroupMember.user_id == actor.user_id,
        GroupMember.status == "active",
        GroupMember.deleted_at.is_(None),
    )
    return or_(
        Group.primary_community_id == actor.community_id,
        and_(
            Group.primary_community_id.is_(None),
            Group.id.in_(member_group_ids),
        ),
    )


class PostgresMemberGateway:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def metadata(
        self,
        *,
        actor: MemberActorScope,
        now: datetime | None = None,
    ) -> MemberMetadataData:
        checked_at = now or datetime.now(UTC)
        role_rows = (
            await self.session.execute(
                select(Role, RolePermission.permission_code)
                .outerjoin(
                    RolePermission,
                    (RolePermission.role_id == Role.id) & RolePermission.allowed.is_(True),
                )
                .where(
                    Role.deleted_at.is_(None),
                    (Role.tenant_id.is_(None) | (Role.tenant_id == actor.tenant_id)),
                )
                .order_by(Role.name, Role.code, RolePermission.permission_code)
            )
        ).all()
        permissions_by_role: dict[UUID, list[str]] = {}
        roles_by_id: dict[UUID, Role] = {}
        for role, permission_code in role_rows:
            roles_by_id[role.id] = role
            if permission_code is not None:
                permissions_by_role.setdefault(role.id, []).append(permission_code)

        membership_conditions = [
            GroupMember.tenant_id == actor.tenant_id,
            _group_in_actor_scope(actor),
            GroupMember.deleted_at.is_(None),
            Group.deleted_at.is_(None),
            UserProfile.deleted_at.is_(None),
        ]
        total_members = int(
            await self.session.scalar(
                select(func.count(func.distinct(GroupMember.user_id)))
                .select_from(GroupMember)
                .join(Group, Group.id == GroupMember.group_id)
                .join(UserProfile, UserProfile.id == GroupMember.user_id)
                .where(*membership_conditions)
            )
            or 0
        )
        invitation_conditions = [
            Invitation.tenant_id == actor.tenant_id,
            _group_in_actor_scope(actor),
            Invitation.status == "active",
            Invitation.expires_at > checked_at,
            Invitation.deleted_at.is_(None),
            Group.deleted_at.is_(None),
        ]
        active_invitation_count = int(
            await self.session.scalar(
                select(func.count())
                .select_from(Invitation)
                .join(Group, Group.id == Invitation.group_id)
                .where(*invitation_conditions)
            )
            or 0
        )
        unused_invitation_count = int(
            await self.session.scalar(
                select(func.count())
                .select_from(Invitation)
                .join(Group, Group.id == Invitation.group_id)
                .where(*invitation_conditions, Invitation.used_count == 0)
            )
            or 0
        )
        return MemberMetadataData(
            roles=[
                MemberRoleData(
                    code=role.code,
                    name=role.name,
                    permissions=sorted(permissions_by_role.get(role.id, [])),
                    assignable=role.code != "OWNER",
                )
                for role in roles_by_id.values()
            ],
            total_members=total_members,
            active_invitation_count=active_invitation_count,
            unused_invitation_count=unused_invitation_count,
        )

    async def list_groups(
        self,
        *,
        actor: MemberActorScope,
        cursor: str | None,
        page_size: int,
        query: str | None,
    ) -> MemberGroupListData:
        normalized_query = (query or "").strip()
        conditions = [
            Group.tenant_id == actor.tenant_id,
            _group_in_actor_scope(actor),
            Group.status == "active",
            Group.deleted_at.is_(None),
            Role.deleted_at.is_(None),
        ]
        if normalized_query:
            escaped_query = (
                normalized_query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            )
            conditions.append(Group.name.ilike(f"%{escaped_query}%", escape="\\"))
        if cursor is not None:
            payload = decode_cursor(cursor)
            try:
                cursor_name = str(payload["name"])
                cursor_id = UUID(str(payload["id"]))
                cursor_filter = str(payload["filter"])
            except (KeyError, TypeError, ValueError) as error:
                raise InvalidCursorError("member group cursor is invalid") from error
            if cursor_filter != normalized_query:
                raise InvalidCursorError("member group cursor does not match current filters")
            conditions.append(
                or_(
                    Group.name > cursor_name,
                    and_(Group.name == cursor_name, Group.id > cursor_id),
                )
            )
        rows = list(
            (
                await self.session.execute(
                    select(Group, Role)
                    .join(Role, Role.id == Group.default_role_id)
                    .where(*conditions)
                    .order_by(Group.name, Group.id)
                    .limit(page_size + 1)
                )
            ).all()
        )
        has_more = len(rows) > page_size
        page = rows[:page_size]
        items = [
            MemberGroupData(
                id=group.id,
                name=group.name,
                community_id=group.primary_community_id,
                default_role_code=role.code,
                default_role_name=role.name,
                invite_expires_in_hours=group.invite_expires_in_hours,
                invite_max_uses=group.invite_max_uses,
            )
            for group, role in page
        ]
        next_cursor = None
        if has_more:
            group, _ = page[-1]
            next_cursor = encode_cursor(
                {"name": group.name, "id": str(group.id), "filter": normalized_query}
            )
        return MemberGroupListData(items=items, next_cursor=next_cursor, has_more=has_more)

    async def list_members(
        self,
        *,
        actor: MemberActorScope,
        cursor: str | None,
        page_size: int,
        query: str | None,
        status: MemberStatus | None,
        group_id: UUID | None = None,
        membership_id: UUID | None = None,
    ) -> MemberListData:
        normalized_query = (query or "").strip()
        filter_signature = (
            f"{normalized_query}|{status or ''}|{group_id or ''}|{membership_id or ''}"
        )
        status_rank = case(
            (GroupMember.status == "active", 0),
            (GroupMember.status == "suspended", 1),
            (GroupMember.status == "removed", 2),
            else_=3,
        )
        display_name = func.coalesce(UserProfile.nickname, "")
        conditions = [
            GroupMember.tenant_id == actor.tenant_id,
            _group_in_actor_scope(actor),
            GroupMember.deleted_at.is_(None),
            Group.deleted_at.is_(None),
            Role.deleted_at.is_(None),
            UserProfile.deleted_at.is_(None),
        ]
        if group_id is not None:
            conditions.append(GroupMember.group_id == group_id)
        if membership_id is not None:
            conditions.append(GroupMember.id == membership_id)
        if status is not None:
            conditions.append(GroupMember.status == status)
        if normalized_query:
            escaped_query = (
                normalized_query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            )
            pattern = f"%{escaped_query}%"
            conditions.append(
                or_(
                    UserProfile.nickname.ilike(pattern, escape="\\"),
                    Group.name.ilike(pattern, escape="\\"),
                    Role.name.ilike(pattern, escape="\\"),
                    Role.code.ilike(pattern, escape="\\"),
                )
            )
        if cursor is not None:
            payload = decode_cursor(cursor)
            try:
                cursor_rank = int(payload["status_rank"])
                cursor_name = str(payload["name"])
                cursor_joined_at = datetime.fromisoformat(str(payload["joined_at"]))
                cursor_id = UUID(str(payload["id"]))
                cursor_filter = str(payload["filter"])
            except (KeyError, TypeError, ValueError) as error:
                raise InvalidCursorError("member cursor is invalid") from error
            if (
                cursor_rank not in range(4)
                or cursor_joined_at.tzinfo is None
                or cursor_filter != filter_signature
            ):
                raise InvalidCursorError("member cursor does not match current filters")
            conditions.append(
                or_(
                    status_rank > cursor_rank,
                    and_(status_rank == cursor_rank, display_name > cursor_name),
                    and_(
                        status_rank == cursor_rank,
                        display_name == cursor_name,
                        GroupMember.joined_at > cursor_joined_at,
                    ),
                    and_(
                        status_rank == cursor_rank,
                        display_name == cursor_name,
                        GroupMember.joined_at == cursor_joined_at,
                        GroupMember.id > cursor_id,
                    ),
                )
            )
        rows = list(
            (
                await self.session.execute(
                    select(GroupMember, Group, Role, UserProfile, Tenant.owner_user_id)
                    .join(Group, Group.id == GroupMember.group_id)
                    .join(Role, Role.id == GroupMember.role_id)
                    .join(UserProfile, UserProfile.id == GroupMember.user_id)
                    .join(Tenant, Tenant.id == GroupMember.tenant_id)
                    .where(*conditions)
                    .order_by(
                        status_rank,
                        display_name,
                        GroupMember.joined_at,
                        GroupMember.id,
                    )
                    .limit(page_size + 1)
                )
            ).all()
        )
        has_more = len(rows) > page_size
        page = rows[:page_size]
        membership_ids = [membership.id for membership, _, _, _, _ in page]
        role_ids = list({role.id for _, _, role, _, _ in page})
        role_permissions: dict[UUID, set[str]] = {}
        if role_ids:
            for role_id, permission_code in (
                await self.session.execute(
                    select(RolePermission.role_id, RolePermission.permission_code).where(
                        RolePermission.role_id.in_(role_ids),
                        RolePermission.allowed.is_(True),
                    )
                )
            ).all():
                role_permissions.setdefault(role_id, set()).add(permission_code)
        overrides: dict[UUID, dict[str, bool]] = {}
        if membership_ids:
            for membership_id, permission_code, allowed in (
                await self.session.execute(
                    select(
                        GroupMemberPermissionOverride.membership_id,
                        GroupMemberPermissionOverride.permission_code,
                        GroupMemberPermissionOverride.allowed,
                    ).where(GroupMemberPermissionOverride.membership_id.in_(membership_ids))
                )
            ).all():
                overrides.setdefault(membership_id, {})[permission_code] = allowed
        items = [
            self._member_data(
                membership,
                group=group,
                role=role,
                user=user,
                owner_user_id=owner_user_id,
                actor_user_id=actor.user_id,
                effective_permissions=sorted(
                    {
                        code
                        for code in role_permissions.get(role.id, set())
                        if overrides.get(membership.id, {}).get(code, True)
                    }
                    | {
                        code
                        for code, allowed in overrides.get(membership.id, {}).items()
                        if allowed
                    }
                ),
            )
            for membership, group, role, user, owner_user_id in page
        ]
        next_cursor = None
        if has_more:
            membership, _, _, user, _ = page[-1]
            rank = {"active": 0, "suspended": 1, "removed": 2}.get(
                membership.status,
                3,
            )
            next_cursor = encode_cursor(
                {
                    "status_rank": rank,
                    "name": user.nickname or "",
                    "joined_at": membership.joined_at.isoformat(),
                    "id": str(membership.id),
                    "filter": filter_signature,
                }
            )
        return MemberListData(items=items, next_cursor=next_cursor, has_more=has_more)

    async def list_buildings(
        self,
        *,
        actor: MemberActorScope,
        membership_id: UUID,
        cursor: str | None,
        page_size: int,
        query: str | None,
        selected_only: bool,
    ) -> MemberBuildingListData:
        membership_row = await self.session.execute(
            select(GroupMember, Group)
            .join(Group, Group.id == GroupMember.group_id)
            .where(
                GroupMember.id == membership_id,
                GroupMember.tenant_id == actor.tenant_id,
                _group_in_actor_scope(actor),
                GroupMember.deleted_at.is_(None),
                Group.deleted_at.is_(None),
            )
        )
        result = membership_row.one_or_none()
        if result is None:
            raise MemberNotFoundError("membership is unavailable in current scope")
        membership, group = result
        if group.primary_community_id is None:
            # 无小区负责人组没有可分配的楼栋维度。
            return MemberBuildingListData(items=[], next_cursor=None, has_more=False)
        selected_ids = {
            UUID(str(item))
            for item in membership.data_scope_json.get("building_ids", [])
            if membership.data_scope_type == "BUILDING_SET"
        }
        normalized_query = (query or "").strip()
        filter_signature = f"{membership_id}|{normalized_query}|{selected_only}"
        conditions = [
            Building.tenant_id == actor.tenant_id,
            Building.community_id == group.primary_community_id,
            Building.deleted_at.is_(None),
        ]
        if not await self._is_tenant_owner(actor):
            conditions.append(
                building_scope_condition(actor.asset_scope, Building.id, require_full=True)
            )
        if selected_only:
            if not selected_ids:
                return MemberBuildingListData(items=[], next_cursor=None, has_more=False)
            conditions.append(Building.id.in_(selected_ids))
        elif selected_ids:
            conditions.append(or_(Building.status == "active", Building.id.in_(selected_ids)))
        else:
            conditions.append(Building.status == "active")
        if normalized_query:
            escaped_query = (
                normalized_query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            )
            conditions.append(Building.name.ilike(f"%{escaped_query}%", escape="\\"))
        if cursor is not None:
            payload = decode_cursor(cursor)
            try:
                cursor_name = str(payload["name"])
                cursor_id = UUID(str(payload["id"]))
                cursor_filter = str(payload["filter"])
            except (KeyError, TypeError, ValueError) as error:
                raise InvalidCursorError("member building cursor is invalid") from error
            if cursor_filter != filter_signature:
                raise InvalidCursorError("member building cursor does not match current filters")
            conditions.append(
                or_(
                    Building.name > cursor_name,
                    and_(Building.name == cursor_name, Building.id > cursor_id),
                )
            )
        rows = list(
            (
                await self.session.scalars(
                    select(Building)
                    .where(*conditions)
                    .order_by(Building.name, Building.id)
                    .limit(page_size + 1)
                )
            ).all()
        )
        has_more = len(rows) > page_size
        page = rows[:page_size]
        items = [
            MemberBuildingData(
                id=building.id,
                community_id=building.community_id,
                name=building.name,
                status=building.status,
                selected=building.id in selected_ids,
            )
            for building in page
        ]
        next_cursor = None
        if has_more:
            last = page[-1]
            next_cursor = encode_cursor(
                {"name": last.name, "id": str(last.id), "filter": filter_signature}
            )
        return MemberBuildingListData(
            items=items,
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def update_member(
        self,
        *,
        actor: MemberActorScope,
        membership_id: UUID,
        payload: UpdateMemberRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> UpdateMemberData:
        checked_at = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            row = await session.execute(
                select(GroupMember, Group, Role, UserProfile, Tenant.owner_user_id)
                .join(Group, Group.id == GroupMember.group_id)
                .join(Role, Role.id == GroupMember.role_id)
                .join(UserProfile, UserProfile.id == GroupMember.user_id)
                .join(Tenant, Tenant.id == GroupMember.tenant_id)
                .where(
                    GroupMember.id == membership_id,
                    GroupMember.tenant_id == actor.tenant_id,
                    _group_in_actor_scope(actor),
                    Group.deleted_at.is_(None),
                    GroupMember.deleted_at.is_(None),
                )
                .with_for_update()
            )
            result = row.one_or_none()
            if result is None:
                raise MemberNotFoundError("membership is unavailable in current scope")
            membership, group, current_role, user, owner_user_id = result
            if owner_user_id != actor.user_id and group.created_by_user_id != actor.user_id:
                raise MemberPermissionError("group owner or tenant owner is required")
            if membership.user_id == actor.user_id:
                raise MemberPermissionError("manager cannot modify own membership")
            if membership.user_id == group.created_by_user_id:
                raise MemberPermissionError("group owner membership cannot be modified")
            if membership.user_id == owner_user_id or current_role.code == "OWNER":
                raise MemberPermissionError("owner membership cannot be modified")
            if membership.version != payload.version:
                raise MemberVersionConflictError("membership version changed")

            next_role = await session.scalar(
                select(Role).where(
                    Role.code == payload.role_code,
                    Role.code != "OWNER",
                    Role.deleted_at.is_(None),
                    (Role.tenant_id.is_(None) | (Role.tenant_id == actor.tenant_id)),
                )
            )
            if next_role is None:
                raise MemberScopeInvalidError("selected role is unavailable")
            is_tenant_owner = owner_user_id == actor.user_id
            if not is_tenant_owner:
                sensitive_codes = set(
                    await session.scalars(
                        select(RolePermission.permission_code).where(
                            RolePermission.role_id == next_role.id,
                            RolePermission.allowed.is_(True),
                            RolePermission.permission_code.in_(
                                ("member.manage", "community.manage")
                            ),
                        )
                    )
                )
                if sensitive_codes:
                    raise MemberPermissionError(
                        "role grants permissions beyond the actor grantable range"
                    )
            if payload.data_scope_type == "TENANT_ALL" and not is_tenant_owner:
                raise MemberPermissionError("only the tenant owner can grant TENANT_ALL scope")
            scope_json: dict[str, object] = {}
            if payload.data_scope_type == "COMMUNITY_SET":
                if not is_tenant_owner and any(
                    community_id != actor.community_id for community_id in payload.community_ids
                ):
                    raise MemberPermissionError(
                        "community scope exceeds the actor visible communities"
                    )
                valid_community_ids = set(
                    await session.scalars(
                        select(Community.id).where(
                            Community.tenant_id == actor.tenant_id,
                            Community.id.in_(payload.community_ids),
                            Community.status == "active",
                            Community.deleted_at.is_(None),
                        )
                    )
                )
                if valid_community_ids != set(payload.community_ids):
                    raise MemberScopeInvalidError("community scope contains unavailable IDs")
                scope_json = {"community_ids": [str(item) for item in payload.community_ids]}
            elif payload.data_scope_type == "BUILDING_SET":
                if group.primary_community_id is None:
                    raise MemberScopeInvalidError(
                        "building scope requires a community-scoped group"
                    )
                building_conditions = [
                    Building.tenant_id == actor.tenant_id,
                    Building.community_id == group.primary_community_id,
                    Building.id.in_(payload.building_ids),
                    Building.status == "active",
                    Building.deleted_at.is_(None),
                ]
                if not is_tenant_owner:
                    building_conditions.append(
                        building_scope_condition(
                            actor.asset_scope,
                            Building.id,
                            require_full=True,
                        )
                    )
                valid_building_ids = set(
                    await session.scalars(select(Building.id).where(*building_conditions))
                )
                if valid_building_ids != set(payload.building_ids):
                    raise MemberScopeInvalidError("building scope contains unavailable IDs")
                scope_json = {"building_ids": [str(item) for item in payload.building_ids]}
            elif payload.data_scope_type == "SELF":
                if next_role.code != "RESIDENT":
                    raise MemberScopeInvalidError("SELF is only available to resident members")
                active_subject_binding = await session.scalar(
                    select(UserSubjectBinding.id).where(
                        UserSubjectBinding.tenant_id == actor.tenant_id,
                        UserSubjectBinding.user_id == membership.user_id,
                        UserSubjectBinding.status == "active",
                        UserSubjectBinding.deleted_at.is_(None),
                        UserSubjectBinding.subject_id.in_(
                            select(Subject.id).where(
                                Subject.tenant_id == actor.tenant_id,
                                Subject.status == "active",
                                Subject.deleted_at.is_(None),
                            )
                        ),
                    )
                )
                if active_subject_binding is None:
                    raise MemberScopeInvalidError(
                        "resident member has no verified subject identity"
                    )
            elif payload.data_scope_type == "TEAM_SET":
                mapped_scope_exists = await session.scalar(
                    select(GroupResourceScope.id).where(
                        GroupResourceScope.group_id == group.id,
                        GroupResourceScope.tenant_id == actor.tenant_id,
                        GroupResourceScope.community_id == actor.community_id,
                    )
                )
                if mapped_scope_exists is None:
                    raise MemberScopeInvalidError("TEAM_SET group has no server-managed assets")

            previous_community_ids = self._scope_community_ids(
                membership.data_scope_type,
                membership.data_scope_json,
            )
            before = self._snapshot(membership, current_role.code)
            related_community_ids = {
                community_id
                for community_id in (
                    group.primary_community_id,
                    actor.community_id,
                    *previous_community_ids,
                    *(payload.community_ids if payload.data_scope_type == "COMMUNITY_SET" else ()),
                )
                if community_id is not None
            }
            membership.role_id = next_role.id
            membership.data_scope_type = payload.data_scope_type
            membership.data_scope_json = scope_json
            membership.status = payload.status
            membership.left_at = checked_at if payload.status == "removed" else None
            membership.version += 1
            await session.execute(
                update(Session)
                .where(
                    Session.user_id == membership.user_id,
                    Session.tenant_id == actor.tenant_id,
                    Session.community_id.in_(related_community_ids),
                    Session.status == "active",
                )
                .values(status="revoked", revoked_at=checked_at, version=Session.version + 1)
            )
            await session.flush()
            response = self._member_data(
                membership,
                group=group,
                role=next_role,
                user=user,
                owner_user_id=owner_user_id,
                actor_user_id=actor.user_id,
                effective_permissions=await self._effective_permissions(
                    membership_id=membership.id,
                    role_id=next_role.id,
                ),
            ).model_dump(mode="json")
            return GovernedActionOutcome(
                response_status=200,
                response_data=response,
                resource_type="group_member",
                resource_id=membership.id,
                before=before,
                after=self._snapshot(membership, next_role.code),
                event_type="group_member.updated",
                event_payload={
                    "membership_id": str(membership.id),
                    "group_id": str(membership.group_id),
                    "user_id": str(membership.user_id),
                    "status": membership.status,
                    "role_code": next_role.code,
                    "version": membership.version,
                },
                reason=payload.reason,
            )

        result = await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action="member.update",
                idempotency_key=idempotency_key,
                request_fingerprint=build_member_action_fingerprint(
                    membership_id=membership_id,
                    payload=payload.model_dump(mode="json"),
                ),
                expires_at=checked_at + timedelta(days=1),
            ),
            mutation,
            now=checked_at,
        )
        return UpdateMemberData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    @staticmethod
    def _scope_community_ids(
        data_scope_type: str,
        data_scope_json: dict[str, object],
    ) -> tuple[UUID, ...]:
        if data_scope_type != "COMMUNITY_SET":
            return ()
        parsed: list[UUID] = []
        for item in data_scope_json.get("community_ids", []):
            try:
                parsed.append(UUID(str(item)))
            except (TypeError, ValueError, AttributeError):
                continue
        return tuple(parsed)

    @staticmethod
    def _snapshot(membership: GroupMember, role_code: str) -> dict[str, object]:
        return {
            "role_code": role_code,
            "data_scope_type": membership.data_scope_type,
            "data_scope_json": dict(membership.data_scope_json),
            "status": membership.status,
            "version": membership.version,
        }

    @staticmethod
    def _member_data(
        membership: GroupMember,
        *,
        group: Group,
        role: Role,
        user: UserProfile,
        owner_user_id: UUID,
        actor_user_id: UUID,
        effective_permissions: list[str] | None = None,
    ) -> ManagedMemberData:
        community_ids = []
        building_ids = []
        if membership.data_scope_type == "COMMUNITY_SET":
            community_ids = [
                UUID(str(item)) for item in membership.data_scope_json.get("community_ids", [])
            ]
        elif membership.data_scope_type == "BUILDING_SET":
            building_ids = [
                UUID(str(item)) for item in membership.data_scope_json.get("building_ids", [])
            ]
        display_name = user.nickname or f"成员 {str(user.id)[:8]}"
        return ManagedMemberData(
            membership_id=membership.id,
            group_id=group.id,
            group_name=group.name,
            community_id=group.primary_community_id,
            user_id=user.id,
            display_name=display_name,
            role_code=role.code,
            role_name=role.name,
            data_scope_type=membership.data_scope_type,
            community_ids=community_ids,
            building_ids=building_ids,
            status=membership.status,
            joined_at=membership.joined_at,
            left_at=membership.left_at,
            version=membership.version,
            is_self=user.id == actor_user_id,
            is_owner=user.id == owner_user_id,
            is_group_owner=user.id == group.created_by_user_id,
            effective_permissions=effective_permissions or [],
        )

    async def _is_tenant_owner(self, actor: MemberActorScope) -> bool:
        owner_user_id = await self.session.scalar(
            select(Tenant.owner_user_id).where(
                Tenant.id == actor.tenant_id,
                Tenant.status == "active",
                Tenant.deleted_at.is_(None),
            )
        )
        return owner_user_id == actor.user_id

    async def _permission_target(
        self,
        *,
        actor: MemberActorScope,
        membership_id: UUID,
        lock: bool,
    ):
        statement = (
            select(GroupMember, Group, Role, UserProfile, Tenant.owner_user_id)
            .join(Group, Group.id == GroupMember.group_id)
            .join(Role, Role.id == GroupMember.role_id)
            .join(UserProfile, UserProfile.id == GroupMember.user_id)
            .join(Tenant, Tenant.id == GroupMember.tenant_id)
            .where(
                GroupMember.id == membership_id,
                GroupMember.tenant_id == actor.tenant_id,
                GroupMember.status == "active",
                _group_in_actor_scope(actor),
                Group.status == "active",
                Group.deleted_at.is_(None),
                GroupMember.deleted_at.is_(None),
            )
        )
        if lock:
            statement = statement.with_for_update()
        row = await self.session.execute(statement)
        result = row.one_or_none()
        if result is None:
            raise MemberNotFoundError("membership is unavailable in current scope")
        return result

    async def _role_permission_codes(self, role_id: UUID) -> list[str]:
        return sorted(
            await self.session.scalars(
                select(RolePermission.permission_code).where(
                    RolePermission.role_id == role_id,
                    RolePermission.allowed.is_(True),
                )
            )
        )

    async def _effective_permissions(
        self,
        *,
        membership_id: UUID,
        role_id: UUID,
    ) -> list[str]:
        permissions = set(await self._role_permission_codes(role_id))
        overrides = (
            await self.session.execute(
                select(
                    GroupMemberPermissionOverride.permission_code,
                    GroupMemberPermissionOverride.allowed,
                ).where(GroupMemberPermissionOverride.membership_id == membership_id)
            )
        ).all()
        for permission_code, allowed in overrides:
            if allowed:
                permissions.add(permission_code)
            else:
                permissions.discard(permission_code)
        return sorted(permissions)

    async def get_permissions(
        self,
        *,
        actor: MemberActorScope,
        membership_id: UUID,
    ) -> MemberPermissionData:
        membership, group, role, user, owner_user_id = await self._permission_target(
            actor=actor,
            membership_id=membership_id,
            lock=False,
        )
        if owner_user_id != actor.user_id and group.created_by_user_id != actor.user_id:
            raise MemberPermissionError("group owner or tenant owner is required")
        overrides = {
            row.permission_code: row.allowed
            for row in await self.session.scalars(
                select(GroupMemberPermissionOverride).where(
                    GroupMemberPermissionOverride.membership_id == membership.id,
                )
            )
        }
        return MemberPermissionData(
            membership_id=membership.id,
            role_code=role.code,
            role_permissions=await self._role_permission_codes(role.id),
            overrides=overrides,
            version=membership.version,
        )

    async def update_permissions(
        self,
        *,
        actor: MemberActorScope,
        membership_id: UUID,
        payload: UpdateMemberPermissionsRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> MemberPermissionData:
        checked_at = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            membership, group, role, user, owner_user_id = await self._permission_target(
                actor=actor,
                membership_id=membership_id,
                lock=True,
            )
            if owner_user_id != actor.user_id and group.created_by_user_id != actor.user_id:
                raise MemberPermissionError("group owner or tenant owner is required")
            if membership.user_id == actor.user_id:
                raise MemberPermissionError("manager cannot modify own permissions")
            if membership.user_id == group.created_by_user_id:
                raise MemberPermissionError("group owner permissions cannot be modified")
            if membership.user_id == owner_user_id or role.code == "OWNER":
                raise MemberPermissionError("owner permissions cannot be modified")
            if membership.version != payload.version:
                raise MemberVersionConflictError("membership version changed")

            requested_codes = set(payload.overrides)
            if requested_codes:
                known_codes = set(
                    await session.scalars(
                        select(Permission.code).where(Permission.code.in_(requested_codes))
                    )
                )
                if known_codes != requested_codes:
                    raise MemberScopeInvalidError("permission override contains unknown codes")
                granted_codes = {code for code, allowed in payload.overrides.items() if allowed}
                if not granted_codes.issubset(actor.permissions):
                    raise MemberPermissionError("cannot grant permissions the actor does not hold")

            before_rows = {
                row.permission_code: row.allowed
                for row in await session.scalars(
                    select(GroupMemberPermissionOverride)
                    .where(GroupMemberPermissionOverride.membership_id == membership.id)
                    .with_for_update()
                )
            }
            await session.execute(
                delete(GroupMemberPermissionOverride).where(
                    GroupMemberPermissionOverride.membership_id == membership.id
                )
            )
            for permission_code, allowed in sorted(payload.overrides.items()):
                session.add(
                    GroupMemberPermissionOverride(
                        tenant_id=actor.tenant_id,
                        membership_id=membership.id,
                        permission_code=permission_code,
                        allowed=allowed,
                    )
                )
            membership.version += 1
            related_community_ids = {
                group.primary_community_id or actor.community_id,
                *self._scope_community_ids(
                    membership.data_scope_type,
                    membership.data_scope_json,
                ),
            }
            await session.execute(
                update(Session)
                .where(
                    Session.user_id == membership.user_id,
                    Session.tenant_id == actor.tenant_id,
                    Session.community_id.in_(related_community_ids),
                    Session.status == "active",
                )
                .values(status="revoked", revoked_at=checked_at, version=Session.version + 1)
            )
            await session.flush()
            data = MemberPermissionData(
                membership_id=membership.id,
                role_code=role.code,
                role_permissions=await self._role_permission_codes(role.id),
                overrides=dict(sorted(payload.overrides.items())),
                version=membership.version,
            )
            return GovernedActionOutcome(
                response_status=200,
                response_data=data.model_dump(mode="json"),
                resource_type="group_member",
                resource_id=membership.id,
                before={"overrides": before_rows},
                after={"overrides": data.overrides},
                event_type="member.permissions.updated",
                event_payload={
                    "membership_id": str(membership.id),
                    "group_id": str(group.id),
                    "user_id": str(membership.user_id),
                    "overrides": data.overrides,
                },
                reason=payload.reason,
            )

        result = await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action="member.permissions.update",
                idempotency_key=idempotency_key,
                request_fingerprint=build_member_action_fingerprint(
                    membership_id=membership_id,
                    payload={
                        "action": "member.permissions.update",
                        **payload.model_dump(mode="json"),
                    },
                ),
                expires_at=checked_at + timedelta(days=1),
            ),
            mutation,
            now=checked_at,
        )
        return MemberPermissionData.model_validate(result.response_data)
