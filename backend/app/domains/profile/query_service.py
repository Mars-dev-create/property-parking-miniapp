from __future__ import annotations

from collections.abc import Collection
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.domains.authorization_matrix import (
    SYSTEM_ROLE_NAMES,
    permission_category,
    permission_entitlement_code,
)
from app.domains.organization.invitation_security import InvitationCodeManager
from app.domains.profile.schemas import (
    ProfileAccessPlanData,
    ProfileAccessRoleData,
    ProfileAccessSummaryData,
    ProfileGroupMembershipData,
    ProfilePermissionAccessData,
)
from app.domains.subscriptions.schemas import (
    CurrentEntitlementsData,
    CurrentSubscriptionData,
)
from app.models.identity_organization import (
    Community,
    Group,
    GroupMember,
    Permission,
    Role,
    Tenant,
)
from app.models.invitations import Invitation


class ProfileQueryService:
    def __init__(
        self,
        session: AsyncSession,
        code_manager: InvitationCodeManager | None = None,
    ) -> None:
        self.session = session
        self.code_manager = code_manager

    async def list_group_memberships(
        self,
        *,
        user_id: UUID,
        tenant_id: UUID,
        community_id: UUID,
    ) -> list[ProfileGroupMembershipData]:
        community = await self.session.scalar(
            select(Community).where(
                Community.id == community_id,
                Community.tenant_id == tenant_id,
                Community.status == "active",
                Community.deleted_at.is_(None),
            )
        )
        if community is None:
            return []

        owner_membership = aliased(GroupMember)
        owner_role = aliased(Role)
        owner_exists = exists(
            select(owner_membership.id)
            .join(owner_role, owner_role.id == owner_membership.role_id)
            .where(
                owner_membership.group_id == Group.id,
                owner_membership.tenant_id == tenant_id,
                owner_membership.status == "active",
                owner_membership.deleted_at.is_(None),
                owner_role.code == "OWNER",
                owner_role.deleted_at.is_(None),
            )
        )
        rows = (
            await self.session.execute(
                select(GroupMember, Group, Role, owner_exists.label("is_owner_group"))
                .join(
                    Group,
                    (Group.id == GroupMember.group_id) & (Group.tenant_id == GroupMember.tenant_id),
                )
                .join(Role, Role.id == GroupMember.role_id)
                .where(
                    GroupMember.user_id == user_id,
                    GroupMember.tenant_id == tenant_id,
                    GroupMember.status == "active",
                    GroupMember.deleted_at.is_(None),
                    or_(
                        Group.primary_community_id == community_id,
                        Group.primary_community_id.is_(None),
                    ),
                    Group.status == "active",
                    Group.deleted_at.is_(None),
                    Role.deleted_at.is_(None),
                )
                .order_by(GroupMember.joined_at.desc(), Group.name, Group.id)
            )
        ).all()
        group_ids = [group.id for _, group, _, _ in rows]
        invitations: dict[UUID, tuple[str, datetime, int, int]] = {}
        if group_ids and self.code_manager is not None:
            code_rows = await self.session.execute(
                select(
                    Invitation.group_id,
                    Invitation.code_ciphertext,
                    Invitation.expires_at,
                    Invitation.used_count,
                    Invitation.max_uses,
                ).where(
                    Invitation.group_id.in_(group_ids),
                    Invitation.status == "active",
                    Invitation.expires_at > datetime.now(UTC),
                    Invitation.deleted_at.is_(None),
                )
            )
            for group_id, ciphertext, expires_at, used_count, max_uses in code_rows.all():
                if ciphertext is None:
                    continue
                try:
                    code = self.code_manager.decrypt(str(ciphertext)).get_secret_value()
                except Exception:
                    continue
                invitations[group_id] = (code, expires_at, used_count, max_uses)
        return [
            ProfileGroupMembershipData(
                group_id=group.id,
                group_name=group.name,
                group_status=group.status,
                community_id=community.id,
                community_name=community.name,
                role_code=role.code,
                role_name=role.name,
                data_scope_type=membership.data_scope_type,
                joined_at=membership.joined_at,
                is_owner_group=is_owner_group,
                is_group_owner=group.created_by_user_id == user_id,
                invite_code=(invitations[group.id][0] if group.id in invitations else None),
                invite_code_expires_at=(
                    invitations[group.id][1] if group.id in invitations else None
                ),
                invite_code_used_count=(invitations[group.id][2] if group.id in invitations else 0),
                invite_code_max_uses=(invitations[group.id][3] if group.id in invitations else 0),
                my_nickname=membership.nickname,
                my_remark=membership.remark,
            )
            for membership, group, role, is_owner_group in rows
        ]

    async def access_summary(
        self,
        *,
        user_id: UUID,
        tenant_id: UUID,
        role_codes: Collection[str],
        granted_permissions: Collection[str],
        subscription: CurrentSubscriptionData | None,
        entitlements: CurrentEntitlementsData | None,
    ) -> ProfileAccessSummaryData:
        normalized_role_codes = tuple(dict.fromkeys(role_codes))
        role_rows = (
            list(
                await self.session.scalars(
                    select(Role)
                    .where(
                        Role.code.in_(normalized_role_codes),
                        or_(Role.tenant_id.is_(None), Role.tenant_id == tenant_id),
                        Role.deleted_at.is_(None),
                    )
                    .order_by(Role.is_system.desc(), Role.name, Role.code)
                )
            )
            if normalized_role_codes
            else []
        )
        role_name_by_code = {role.code: role.name for role in role_rows}
        roles = [
            ProfileAccessRoleData(
                code=code,
                name=role_name_by_code.get(code, SYSTEM_ROLE_NAMES.get(code, code)),
            )
            for code in normalized_role_codes
        ]

        entitlement_by_code = (
            {item.code: item for item in entitlements.entitlements} if entitlements else {}
        )
        permissions = list(await self.session.scalars(select(Permission).order_by(Permission.code)))
        granted = set(granted_permissions)
        permission_items: list[ProfilePermissionAccessData] = []
        for permission in permissions:
            try:
                entitlement_code: str | None = permission_entitlement_code(permission.code)
            except KeyError:
                entitlement_code = None
            entitlement = entitlement_by_code.get(entitlement_code) if entitlement_code else None
            permission_items.append(
                ProfilePermissionAccessData(
                    code=permission.code,
                    name=permission.name,
                    description=permission.description or "由服务端权限矩阵控制该业务能力。",
                    category=permission_category(permission.code),
                    risk_level=permission.risk_level,
                    granted=permission.code in granted,
                    entitlement_code=entitlement_code,
                    entitlement_available=entitlement.available if entitlement else False,
                    entitlement_write_allowed=entitlement.write_allowed if entitlement else False,
                )
            )

        custom_rbac = entitlement_by_code.get("custom_rbac.enabled")
        can_manage_roles = (
            "OWNER" in normalized_role_codes
            and "member.manage" in granted
            and custom_rbac is not None
            and custom_rbac.available
            and custom_rbac.write_allowed
        )
        can_manage_groups = (
            "member.manage" in granted
            and custom_rbac is not None
            and custom_rbac.available
            and custom_rbac.write_allowed
        )
        tenant_owner_id = await self.session.scalar(
            select(Tenant.owner_user_id).where(
                Tenant.id == tenant_id,
                Tenant.status == "active",
                Tenant.deleted_at.is_(None),
            )
        )
        return ProfileAccessSummaryData(
            roles=roles,
            plan=(
                ProfileAccessPlanData(
                    code=subscription.plan.code,
                    name=subscription.plan.name,
                    status=subscription.status,
                    access_mode=subscription.access_mode,
                )
                if subscription
                else None
            ),
            permissions=permission_items,
            can_manage_roles=can_manage_roles,
            can_manage_groups=can_manage_groups,
            is_tenant_owner=tenant_owner_id == user_id,
        )
