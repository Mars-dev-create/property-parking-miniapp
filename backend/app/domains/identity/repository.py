from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from uuid import UUID

from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.authorization_matrix import DERIVED_PERMISSIONS_BY_ROLE
from app.domains.identity.schemas import PrivacyConsentCreate, WechatIdentity
from app.domains.identity.security import IdentityProtector, SessionTokenManager
from app.domains.organization.resource_scope import ResourceScope
from app.models.buildings import Room
from app.models.identity_organization import (
    Community,
    Group,
    GroupMember,
    GroupMemberPermissionOverride,
    GroupResourceScope,
    PrivacyConsent,
    Role,
    RolePermission,
    Session,
    Tenant,
    UserProfile,
    UserSubjectBinding,
)
from app.models.people import RoomSubjectBinding, Subject


@dataclass(frozen=True)
class ScopeGrant:
    tenant_id: UUID
    community_id: UUID
    community_timezone: str
    member_ids: tuple[UUID, ...]
    role_codes: tuple[str, ...]
    permissions: frozenset[str]
    permission_member_ids: Mapping[str, UUID]
    permission_resource_scopes: Mapping[str, ResourceScope]

    def member_id_for(self, permission: str) -> UUID | None:
        return self.permission_member_ids.get(permission)

    def resource_scope_for(self, permission: str) -> ResourceScope:
        return self.permission_resource_scopes.get(permission, ResourceScope.none())


@dataclass(frozen=True)
class AvailableScope:
    tenant_id: UUID
    tenant_name: str
    community_id: UUID
    community_name: str
    community_timezone: str
    role_codes: tuple[str, ...]
    permissions: frozenset[str]


class IdentityRepository:
    def __init__(self, session: AsyncSession, protector: IdentityProtector) -> None:
        self.session = session
        self.protector = protector

    async def find_by_openid(self, openid: str) -> UserProfile | None:
        openid_hash = self.protector.hash_identifier(openid)
        return await self.session.scalar(
            select(UserProfile).where(UserProfile.wechat_openid_hash == openid_hash)
        )

    async def get_or_create(self, identity: WechatIdentity) -> UserProfile:
        existing = await self.find_by_openid(identity.openid)
        if existing is not None:
            return existing

        user = UserProfile(
            wechat_openid_hash=self.protector.hash_identifier(identity.openid),
            wechat_openid_ciphertext=self.protector.encrypt_identifier(identity.openid),
            wechat_unionid_hash=(
                self.protector.hash_identifier(identity.unionid) if identity.unionid else None
            ),
            wechat_unionid_ciphertext=(
                self.protector.encrypt_identifier(identity.unionid) if identity.unionid else None
            ),
            status="active",
        )
        try:
            async with self.session.begin_nested():
                self.session.add(user)
                await self.session.flush()
        except IntegrityError:
            concurrent_user = await self.find_by_openid(identity.openid)
            if concurrent_user is None:
                raise
            return concurrent_user
        return user


class SessionRepository:
    def __init__(self, session: AsyncSession, token_manager: SessionTokenManager) -> None:
        self.session = session
        self.token_manager = token_manager

    async def create_unscoped(
        self,
        *,
        user_id: UUID,
        tokens_access: SecretStr,
        tokens_refresh: SecretStr,
        issued_at: datetime,
        expires_at: datetime,
        refresh_expires_at: datetime,
    ) -> Session:
        session_record = Session(
            user_id=user_id,
            tenant_id=None,
            community_id=None,
            access_token_hash=self.token_manager.hash_token(tokens_access),
            refresh_token_hash=self.token_manager.hash_token(tokens_refresh),
            status="active",
            issued_at=issued_at,
            expires_at=expires_at,
            refresh_expires_at=refresh_expires_at,
        )
        self.session.add(session_record)
        await self.session.flush()
        return session_record

    async def create(
        self,
        *,
        user_id: UUID,
        tokens_access: SecretStr,
        tokens_refresh: SecretStr,
        issued_at: datetime,
        expires_at: datetime,
        refresh_expires_at: datetime,
        tenant_id: UUID | None,
        community_id: UUID | None,
    ) -> Session:
        session_record = Session(
            user_id=user_id,
            tenant_id=tenant_id,
            community_id=community_id,
            access_token_hash=self.token_manager.hash_token(tokens_access),
            refresh_token_hash=self.token_manager.hash_token(tokens_refresh),
            status="active",
            issued_at=issued_at,
            expires_at=expires_at,
            refresh_expires_at=refresh_expires_at,
        )
        self.session.add(session_record)
        await self.session.flush()
        return session_record

    async def find_active_by_access_token(
        self,
        token: SecretStr,
        *,
        now: datetime,
    ) -> Session | None:
        token_hash = self.token_manager.hash_token(token)
        return await self.session.scalar(
            select(Session)
            .join(UserProfile, UserProfile.id == Session.user_id)
            .where(
                Session.access_token_hash == token_hash,
                Session.status == "active",
                Session.expires_at > now,
                UserProfile.status == "active",
                UserProfile.deleted_at.is_(None),
            )
        )

    async def find_active_by_refresh_token(
        self,
        token: SecretStr,
        *,
        now: datetime,
    ) -> Session | None:
        token_hash = self.token_manager.hash_token(token)
        return await self.session.scalar(
            select(Session)
            .join(UserProfile, UserProfile.id == Session.user_id)
            .where(
                Session.refresh_token_hash == token_hash,
                Session.status == "active",
                Session.refresh_expires_at > now,
                UserProfile.status == "active",
                UserProfile.deleted_at.is_(None),
            )
            .with_for_update()
        )

    async def bind_scope(
        self,
        session_record: Session,
        *,
        tenant_id: UUID,
        community_id: UUID,
    ) -> None:
        session_record.tenant_id = tenant_id
        session_record.community_id = community_id
        session_record.version += 1
        await self.session.flush()

    async def revoke(self, session_record: Session, *, now: datetime) -> None:
        if session_record.status != "active":
            return
        session_record.status = "revoked"
        session_record.revoked_at = now
        session_record.version += 1
        await self.session.flush()


class PrivacyConsentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_or_create(
        self,
        *,
        user_id: UUID,
        consent: PrivacyConsentCreate,
        request_id: str,
        source: str = "wechat_miniapp",
    ) -> PrivacyConsent:
        filters = (
            PrivacyConsent.user_id == user_id,
            PrivacyConsent.privacy_policy_version == consent.privacy_policy_version,
            PrivacyConsent.service_terms_version == consent.service_terms_version,
            PrivacyConsent.withdrawn_at.is_(None),
        )
        existing = await self.session.scalar(select(PrivacyConsent).where(*filters))
        if existing is not None:
            return existing

        record = PrivacyConsent(
            user_id=user_id,
            privacy_policy_version=consent.privacy_policy_version,
            service_terms_version=consent.service_terms_version,
            agreed=True,
            consented_at=consent.consented_at,
            source=source,
            request_id=request_id,
        )
        try:
            async with self.session.begin_nested():
                self.session.add(record)
                await self.session.flush()
        except IntegrityError:
            concurrent = await self.session.scalar(select(PrivacyConsent).where(*filters))
            if concurrent is None:
                raise
            return concurrent
        return record


class ScopeAccessRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def resolve(
        self,
        *,
        user_id: UUID,
        tenant_id: UUID,
        community_id: UUID,
    ) -> ScopeGrant | None:
        membership_rows = list(
            await self.session.execute(
                select(GroupMember, Group, Role, Community)
                .join(Group, Group.id == GroupMember.group_id)
                .join(Role, Role.id == GroupMember.role_id)
                .join(
                    Community,
                    (Community.id == community_id)
                    & (Community.tenant_id == tenant_id)
                    & (Community.status == "active")
                    & (Community.deleted_at.is_(None)),
                )
                .where(
                    GroupMember.user_id == user_id,
                    GroupMember.tenant_id == tenant_id,
                    GroupMember.status == "active",
                    GroupMember.deleted_at.is_(None),
                    Group.status == "active",
                    Group.deleted_at.is_(None),
                    Role.deleted_at.is_(None),
                    (Role.tenant_id.is_(None) | (Role.tenant_id == GroupMember.tenant_id)),
                )
            )
        )
        if not membership_rows:
            return None
        community = membership_rows[0][3]
        self_room_ids = set(
            await self.session.scalars(
                select(RoomSubjectBinding.room_id)
                .join(
                    UserSubjectBinding,
                    (UserSubjectBinding.tenant_id == RoomSubjectBinding.tenant_id)
                    & (UserSubjectBinding.subject_id == RoomSubjectBinding.subject_id),
                )
                .join(
                    Subject,
                    (Subject.tenant_id == UserSubjectBinding.tenant_id)
                    & (Subject.id == UserSubjectBinding.subject_id),
                )
                .where(
                    UserSubjectBinding.tenant_id == tenant_id,
                    UserSubjectBinding.user_id == user_id,
                    UserSubjectBinding.status == "active",
                    UserSubjectBinding.deleted_at.is_(None),
                    Subject.status == "active",
                    Subject.deleted_at.is_(None),
                    RoomSubjectBinding.community_id == community_id,
                    RoomSubjectBinding.status == "active",
                    RoomSubjectBinding.deleted_at.is_(None),
                )
            )
        )
        team_scopes_by_group = await self._team_scopes(
            group_ids={
                membership.group_id
                for membership, _, _, _ in membership_rows
                if membership.data_scope_type == "TEAM_SET"
            },
            tenant_id=tenant_id,
            community_id=community_id,
        )
        qualifying_roles: dict[UUID, str] = {}
        qualifying_member_ids: set[UUID] = set()
        qualifying_memberships: list[tuple[GroupMember, Role]] = []
        resource_scope_by_role: dict[UUID, ResourceScope] = {}
        for membership, group, role, _ in membership_rows:
            team_scope = team_scopes_by_group.get(group.id, ResourceScope.none())
            if self._contains_community(
                membership,
                group,
                community_id,
                team_scope=team_scope,
            ):
                qualifying_roles[role.id] = role.code
                qualifying_member_ids.add(membership.id)
                qualifying_memberships.append((membership, role))
                resource_scope_by_role[role.id] = resource_scope_by_role.get(
                    role.id, ResourceScope.none()
                ).merge(
                    ResourceScope.from_membership(
                        data_scope_type=membership.data_scope_type,
                        data_scope_json=membership.data_scope_json,
                        self_room_ids=self_room_ids,
                        team_scope=team_scope,
                    )
                )
        if not qualifying_roles:
            return None

        permission_rows = await self.session.execute(
            select(RolePermission.role_id, RolePermission.permission_code).where(
                RolePermission.role_id.in_(qualifying_roles),
                RolePermission.allowed.is_(True),
            )
        )
        role_permissions: dict[UUID, set[str]] = {}
        for role_id, permission_code in permission_rows:
            role_permissions.setdefault(role_id, set()).add(permission_code)
        override_rows = await self.session.execute(
            select(
                GroupMemberPermissionOverride.membership_id,
                GroupMemberPermissionOverride.permission_code,
                GroupMemberPermissionOverride.allowed,
            ).where(
                GroupMemberPermissionOverride.membership_id.in_(qualifying_member_ids),
            )
        )
        overrides_by_membership: dict[UUID, dict[str, bool]] = {}
        for membership_id, permission_code, allowed in override_rows:
            overrides_by_membership.setdefault(membership_id, {})[permission_code] = bool(allowed)

        permissions: set[str] = set()
        permission_member_candidates: dict[str, set[UUID]] = {}
        permission_scope_candidates: dict[str, ResourceScope] = {}
        for membership, role in qualifying_memberships:
            base_permissions = set(role_permissions.get(role.id, set()))
            base_permissions.update(DERIVED_PERMISSIONS_BY_ROLE.get(role.code, frozenset()))
            overrides = overrides_by_membership.get(membership.id, {})
            effective_permissions = {code for code in base_permissions if overrides.get(code, True)}
            effective_permissions.update(
                code
                for code, allowed in overrides.items()
                if allowed and code not in base_permissions
            )
            for permission_code in effective_permissions:
                permissions.add(permission_code)
                permission_member_candidates.setdefault(permission_code, set()).add(membership.id)
                permission_scope_candidates[permission_code] = permission_scope_candidates.get(
                    permission_code, ResourceScope.none()
                ).merge(resource_scope_by_role.get(role.id, ResourceScope.none()))

        room_ids = {
            room_id
            for resource_scope in permission_scope_candidates.values()
            for room_id in resource_scope.room_ids
        }
        room_building_by_id: dict[UUID, UUID] = {}
        if room_ids:
            room_rows = await self.session.execute(
                select(Room.id, Room.building_id).where(
                    Room.id.in_(room_ids),
                    Room.tenant_id == tenant_id,
                    Room.community_id == community_id,
                    Room.deleted_at.is_(None),
                )
            )
            room_building_by_id = dict(room_rows.all())

        hydrated_scopes = {
            permission: resource_scope.with_room_buildings(
                frozenset(
                    room_building_by_id[room_id]
                    for room_id in resource_scope.room_ids
                    if room_id in room_building_by_id
                )
            )
            for permission, resource_scope in permission_scope_candidates.items()
        }
        return ScopeGrant(
            tenant_id=tenant_id,
            community_id=community_id,
            community_timezone=community.timezone,
            member_ids=tuple(sorted(qualifying_member_ids, key=str)),
            role_codes=tuple(sorted(qualifying_roles.values())),
            permissions=frozenset(permissions),
            permission_member_ids=MappingProxyType(
                {
                    permission: min(member_ids, key=str)
                    for permission, member_ids in permission_member_candidates.items()
                    if member_ids
                }
            ),
            permission_resource_scopes=MappingProxyType(hydrated_scopes),
        )

    async def list_available(self, *, user_id: UUID) -> tuple[AvailableScope, ...]:
        membership_rows = await self.session.execute(
            select(GroupMember, Group, Role, Tenant)
            .join(Group, Group.id == GroupMember.group_id)
            .join(Role, Role.id == GroupMember.role_id)
            .join(Tenant, Tenant.id == GroupMember.tenant_id)
            .where(
                GroupMember.user_id == user_id,
                GroupMember.status == "active",
                GroupMember.deleted_at.is_(None),
                Group.status == "active",
                Group.deleted_at.is_(None),
                Role.deleted_at.is_(None),
                (Role.tenant_id.is_(None) | (Role.tenant_id == GroupMember.tenant_id)),
                Tenant.status == "active",
                Tenant.deleted_at.is_(None),
            )
        )
        memberships_by_tenant: dict[
            UUID,
            list[tuple[GroupMember, Group, Role, Tenant]],
        ] = {}
        all_role_ids: set[UUID] = set()
        for membership, group, role, tenant in membership_rows:
            memberships_by_tenant.setdefault(tenant.id, []).append(
                (membership, group, role, tenant)
            )
            all_role_ids.add(role.id)
        if not memberships_by_tenant:
            return ()

        permission_codes_by_role: dict[UUID, set[str]] = {}
        if all_role_ids:
            permission_rows = await self.session.execute(
                select(RolePermission.role_id, RolePermission.permission_code).where(
                    RolePermission.role_id.in_(all_role_ids),
                    RolePermission.allowed.is_(True),
                )
            )
            for role_id, permission_code in permission_rows:
                permission_codes_by_role.setdefault(role_id, set()).add(permission_code)

        community_rows = await self.session.scalars(
            select(Community).where(
                Community.tenant_id.in_(list(memberships_by_tenant)),
                Community.status == "active",
                Community.deleted_at.is_(None),
            )
        )
        available: list[AvailableScope] = []
        for community in community_rows:
            tenant_memberships = memberships_by_tenant.get(community.tenant_id, [])
            qualifying_roles: dict[UUID, str] = {}
            tenant: Tenant | None = None
            for membership, group, role, current_tenant in tenant_memberships:
                tenant = current_tenant
                if self._contains_community(
                    membership,
                    group,
                    community.id,
                ):
                    qualifying_roles[role.id] = role.code
            if tenant is None or not qualifying_roles:
                continue
            permissions = {
                permission_code
                for role_id in qualifying_roles
                for permission_code in permission_codes_by_role.get(role_id, set())
            }
            permissions.update(
                permission_code
                for role_id, role_code in qualifying_roles.items()
                for permission_code in DERIVED_PERMISSIONS_BY_ROLE.get(role_code, frozenset())
            )
            available.append(
                AvailableScope(
                    tenant_id=tenant.id,
                    tenant_name=tenant.name,
                    community_id=community.id,
                    community_name=community.name,
                    community_timezone=community.timezone,
                    role_codes=tuple(sorted(qualifying_roles.values())),
                    permissions=frozenset(permissions),
                )
            )
        return tuple(
            sorted(
                available,
                key=lambda item: (
                    item.tenant_name,
                    item.community_name,
                    str(item.tenant_id),
                    str(item.community_id),
                ),
            )
        )

    @staticmethod
    def _contains_community(
        membership: GroupMember,
        group: Group,
        community_id: UUID,
        *,
        team_scope: ResourceScope | None = None,
    ) -> bool:
        if membership.data_scope_type == "TENANT_ALL":
            return True
        if membership.data_scope_type == "COMMUNITY_SET":
            raw_ids = membership.data_scope_json.get("community_ids", [])
            return str(community_id) in {str(item) for item in raw_ids}
        if membership.data_scope_type == "TEAM_SET":
            return group.primary_community_id == community_id
        return group.primary_community_id == community_id

    async def _team_scopes(
        self,
        *,
        group_ids: set[UUID],
        tenant_id: UUID,
        community_id: UUID,
    ) -> dict[UUID, ResourceScope]:
        if not group_ids:
            return {}
        rows = await self.session.scalars(
            select(GroupResourceScope).where(
                GroupResourceScope.group_id.in_(group_ids),
                GroupResourceScope.tenant_id == tenant_id,
                GroupResourceScope.community_id == community_id,
            )
        )
        scopes: dict[UUID, ResourceScope] = {}
        for row in rows:
            current = scopes.get(row.group_id, ResourceScope.none())
            if row.resource_type == "community":
                scopes[row.group_id] = ResourceScope.all()
                continue
            scopes[row.group_id] = current.merge(
                ResourceScope(
                    building_ids=(frozenset({row.building_id}) if row.building_id else frozenset()),
                    shop_ids=(frozenset({row.shop_id}) if row.shop_id else frozenset()),
                    parking_ledger_ids=(
                        frozenset({row.parking_ledger_id}) if row.parking_ledger_id else frozenset()
                    ),
                )
            )
        return scopes
