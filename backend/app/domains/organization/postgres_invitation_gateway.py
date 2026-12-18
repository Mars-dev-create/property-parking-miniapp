from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.organization.initialization_service import IdempotencyConflictError
from app.domains.organization.invitation_security import InvitationCodeManager
from app.domains.organization.invitation_service import (
    AcceptInvitationCommand,
    AcceptInvitationResult,
    AtomicCreateInvitationSpecification,
    CreateInvitationCommand,
    CreateInvitationResult,
    InvitationActorScope,
    InvitationCodeCollisionError,
    RevokeInvitationCommand,
    RevokeInvitationResult,
)
from app.models.audit_outbox import AuditLog, OutboxEvent
from app.models.identity_organization import (
    Community,
    Group,
    GroupMember,
    Role,
    RolePermission,
    Session,
    Tenant,
    UserProfile,
)
from app.models.invitations import Invitation
from app.models.workspace_persistence import IdempotencyRecord

INVITATION_CREATE_ACTION = "invitation.create"
INVITATION_REVOKE_ACTION = "invitation.revoke"
INVITATION_ACCEPT_ACTION = "invitation.accept"


class InvitationActorUnavailableError(RuntimeError):
    """Raised when the current user or session is no longer active."""


class InvitationPermissionDeniedError(PermissionError):
    """Raised when the current actor lacks member.manage for the target group."""


class InvitationTargetUnavailableError(RuntimeError):
    """Raised when a tenant, community, group or role cannot be used."""


class InvitationCommunityUnavailableError(RuntimeError):
    """Raised when a no-community group needs an accepting-session community."""


class InvitationInvalidError(RuntimeError):
    """Raised when an invitation code does not resolve to a visible record."""


class InvitationExpiredError(RuntimeError):
    """Raised when an invitation is past its server expiry."""


class InvitationRevokedError(RuntimeError):
    """Raised when an invitation was revoked."""


class InvitationConsumedError(RuntimeError):
    """Raised when an invitation reached its usage limit."""


class InvitationAlreadyMemberError(RuntimeError):
    """Raised when the accepting user already belongs to the target group."""


class InvitationIdempotencyInProgressError(RuntimeError):
    """Raised when an unfinished record owns the idempotency key."""


class InvitationPersistenceConfigurationError(RuntimeError):
    """Raised when a stored response or required seed fact is invalid."""


class PostgresInvitationGateway:
    def __init__(self, session: AsyncSession, code_manager: InvitationCodeManager) -> None:
        self.session = session
        self.code_manager = code_manager

    async def create_atomic_invitation(
        self,
        *,
        command: CreateInvitationCommand,
        request_fingerprint: str,
        specification: AtomicCreateInvitationSpecification,
        now: datetime,
    ) -> CreateInvitationResult:
        try:
            group, community = await self._require_scoped_manager(
                command.actor,
                group_id=command.group_id,
                now=now,
            )
            existing = await self._find_idempotency(
                user_id=command.actor.user_id,
                action=INVITATION_CREATE_ACTION,
                idempotency_key=command.idempotency_key,
                request_fingerprint=request_fingerprint,
            )
            if existing is not None:
                result = self._create_result_from_response(existing.response_json)
                await self.session.rollback()
                return replace(result, idempotency_replayed=True)

            default_role = await self.session.scalar(
                select(Role).where(
                    Role.id == group.default_role_id,
                    Role.deleted_at.is_(None),
                    (Role.tenant_id.is_(None) | (Role.tenant_id == group.tenant_id)),
                )
            )
            if default_role is None:
                raise InvitationPersistenceConfigurationError(
                    "default invitation role is unavailable"
                )
            if await self.session.scalar(
                select(Invitation.id).where(Invitation.code_hash == specification.code_hash)
            ):
                raise InvitationCodeCollisionError("invitation code hash already exists")

            max_uses = command.max_uses or group.invite_max_uses
            expires_in_hours = command.expires_in_hours or group.invite_expires_in_hours
            if max_uses > group.invite_max_uses or expires_in_hours > group.invite_expires_in_hours:
                raise InvitationInvalidError("invitation override cannot exceed group policy")
            invitation = Invitation(
                id=uuid4(),
                tenant_id=command.actor.tenant_id,
                group_id=group.id,
                code_hash=specification.code_hash,
                code_ciphertext=specification.code_ciphertext,
                default_role_id=default_role.id,
                created_by_user_id=command.actor.user_id,
                expires_at=now + timedelta(hours=expires_in_hours),
                max_uses=max_uses,
                used_count=0,
                status="active",
            )
            result = CreateInvitationResult(
                invitation_id=invitation.id,
                tenant_id=invitation.tenant_id,
                community_id=community.id,
                group_id=group.id,
                default_role_code=default_role.code,
                code=specification.code,
                expires_at=invitation.expires_at,
                max_uses=invitation.max_uses,
                used_count=0,
                status="active",
            )
            self.session.add(invitation)
            self.session.add(
                IdempotencyRecord(
                    id=uuid4(),
                    tenant_id=invitation.tenant_id,
                    user_id=command.actor.user_id,
                    action=INVITATION_CREATE_ACTION,
                    idempotency_key=command.idempotency_key,
                    request_fingerprint=request_fingerprint,
                    status="succeeded",
                    resource_type="invitation",
                    resource_id=invitation.id,
                    response_status=201,
                    response_json=self._create_response(
                        result,
                        code_ciphertext=specification.code_ciphertext,
                    ),
                    expires_at=invitation.expires_at,
                    completed_at=now,
                )
            )
            self._add_governance(
                tenant_id=invitation.tenant_id,
                community_id=community.id,
                actor_user_id=command.actor.user_id,
                actor_member_id=command.actor.member_id,
                request_id=command.request_id,
                action=INVITATION_CREATE_ACTION,
                idempotency_key=command.idempotency_key,
                resource_type="invitation",
                resource_id=invitation.id,
                before={},
                after={
                    "group_id": str(group.id),
                    "default_role_code": default_role.code,
                    "expires_at": invitation.expires_at.isoformat(),
                    "max_uses": invitation.max_uses,
                    "used_count": invitation.used_count,
                    "status": invitation.status,
                    "version": invitation.version,
                },
                event_type="invitation.created",
                event_payload={
                    "invitation_id": str(invitation.id),
                    "group_id": str(group.id),
                    "status": invitation.status,
                    "version": invitation.version,
                },
                now=now,
            )
            await self.session.commit()
            return result
        except IntegrityError:
            await self.session.rollback()
            replay_record = await self._find_idempotency(
                user_id=command.actor.user_id,
                action=INVITATION_CREATE_ACTION,
                idempotency_key=command.idempotency_key,
                request_fingerprint=request_fingerprint,
                lock=False,
            )
            if replay_record is not None:
                return replace(
                    self._create_result_from_response(replay_record.response_json),
                    idempotency_replayed=True,
                )
            if await self.session.scalar(
                select(Invitation.id).where(Invitation.code_hash == specification.code_hash)
            ):
                raise InvitationCodeCollisionError("invitation code hash already exists") from None
            raise
        except Exception:
            await self.session.rollback()
            raise

    async def revoke_atomic_invitation(
        self,
        *,
        command: RevokeInvitationCommand,
        request_fingerprint: str,
        now: datetime,
    ) -> RevokeInvitationResult:
        try:
            invitation = await self.session.scalar(
                select(Invitation)
                .where(
                    Invitation.id == command.invitation_id,
                    Invitation.tenant_id == command.actor.tenant_id,
                    Invitation.deleted_at.is_(None),
                )
                .with_for_update()
            )
            if invitation is None:
                raise InvitationTargetUnavailableError("invitation is unavailable")
            await self._require_scoped_manager(
                command.actor,
                group_id=invitation.group_id,
                now=now,
            )
            existing = await self._find_idempotency(
                user_id=command.actor.user_id,
                action=INVITATION_REVOKE_ACTION,
                idempotency_key=command.idempotency_key,
                request_fingerprint=request_fingerprint,
            )
            if existing is not None:
                result = self._revoke_result_from_response(existing.response_json)
                await self.session.rollback()
                return replace(result, idempotency_replayed=True)

            if invitation.expires_at <= now and invitation.status == "active":
                invitation.status = "expired"
                invitation.version += 1
                await self.session.commit()
                raise InvitationExpiredError("invitation has expired")
            if invitation.status == "consumed":
                raise InvitationConsumedError("invitation is already consumed")
            if invitation.status == "expired":
                raise InvitationExpiredError("invitation has expired")
            before = {
                "status": invitation.status,
                "revoked_at": invitation.revoked_at.isoformat() if invitation.revoked_at else None,
                "version": invitation.version,
            }
            if invitation.status == "revoked":
                if invitation.revoked_at is None:
                    raise InvitationPersistenceConfigurationError(
                        "revoked invitation is missing revoked_at"
                    )
                result = RevokeInvitationResult(
                    invitation_id=invitation.id,
                    status="revoked",
                    revoked_at=invitation.revoked_at,
                )
            else:
                invitation.status = "revoked"
                invitation.revoked_at = now
                invitation.revoked_by_user_id = command.actor.user_id
                invitation.version += 1
                result = RevokeInvitationResult(
                    invitation_id=invitation.id,
                    status="revoked",
                    revoked_at=now,
                )

            self.session.add(
                IdempotencyRecord(
                    id=uuid4(),
                    tenant_id=invitation.tenant_id,
                    user_id=command.actor.user_id,
                    action=INVITATION_REVOKE_ACTION,
                    idempotency_key=command.idempotency_key,
                    request_fingerprint=request_fingerprint,
                    status="succeeded",
                    resource_type="invitation",
                    resource_id=invitation.id,
                    response_status=200,
                    response_json=self._revoke_response(result),
                    expires_at=now + timedelta(days=1),
                    completed_at=now,
                )
            )
            self._add_governance(
                tenant_id=invitation.tenant_id,
                community_id=command.actor.community_id,
                actor_user_id=command.actor.user_id,
                actor_member_id=command.actor.member_id,
                request_id=command.request_id,
                action=INVITATION_REVOKE_ACTION,
                idempotency_key=command.idempotency_key,
                resource_type="invitation",
                resource_id=invitation.id,
                before=before,
                after={
                    "status": invitation.status,
                    "revoked_at": invitation.revoked_at.isoformat()
                    if invitation.revoked_at
                    else None,
                    "version": invitation.version,
                },
                event_type="invitation.revoked",
                event_payload={
                    "invitation_id": str(invitation.id),
                    "group_id": str(invitation.group_id),
                    "status": invitation.status,
                    "version": invitation.version,
                },
                now=now,
            )
            await self.session.commit()
            return result
        except Exception:
            await self.session.rollback()
            raise

    async def accept_atomic_invitation(
        self,
        *,
        command: AcceptInvitationCommand,
        code_hash: str,
        request_fingerprint: str,
        now: datetime,
    ) -> AcceptInvitationResult:
        try:
            user, current_session = await self._require_active_actor(
                user_id=command.user_id,
                session_id=command.session_id,
                now=now,
            )
            existing = await self._find_idempotency(
                user_id=command.user_id,
                action=INVITATION_ACCEPT_ACTION,
                idempotency_key=command.idempotency_key,
                request_fingerprint=request_fingerprint,
            )
            if existing is not None:
                result = self._accept_result_from_response(existing.response_json)
                await self.session.rollback()
                return replace(result, idempotency_replayed=True)

            invitation = await self.session.scalar(
                select(Invitation)
                .where(
                    Invitation.code_hash == code_hash,
                    Invitation.deleted_at.is_(None),
                )
                .with_for_update()
            )
            if invitation is None:
                raise InvitationInvalidError("invitation code is invalid")
            if invitation.expires_at <= now and invitation.status == "active":
                invitation.status = "expired"
                invitation.version += 1
                await self.session.commit()
                raise InvitationExpiredError("invitation has expired")
            if invitation.status == "revoked":
                raise InvitationRevokedError("invitation has been revoked")
            if invitation.status == "expired":
                raise InvitationExpiredError("invitation has expired")
            if invitation.status == "consumed":
                raise InvitationConsumedError("invitation is already consumed")
            tenant_id = invitation.tenant_id
            group_id = invitation.group_id
            invitation_id = invitation.id
            invitation_status = invitation.status
            used_count = invitation.used_count
            max_uses = invitation.max_uses

            tenant = await self.session.scalar(
                select(Tenant).where(
                    Tenant.id == tenant_id,
                    Tenant.status == "active",
                    Tenant.deleted_at.is_(None),
                )
            )
            group = await self.session.scalar(
                select(Group).where(
                    Group.id == group_id,
                    Group.tenant_id == tenant_id,
                    Group.status == "active",
                    Group.deleted_at.is_(None),
                )
            )
            role = await self.session.scalar(
                select(Role).where(
                    Role.id == invitation.default_role_id,
                    Role.deleted_at.is_(None),
                    (Role.tenant_id.is_(None) | (Role.tenant_id == tenant_id)),
                )
            )
            community = None
            if group is not None:
                # 负责人组没有 primary_community_id，退回到接受者当前会话可访问的小区。
                resolved_community_id = group.primary_community_id or current_session.community_id
                if resolved_community_id is not None:
                    community = await self.session.scalar(
                        select(Community).where(
                            Community.id == resolved_community_id,
                            Community.tenant_id == tenant_id,
                            Community.status == "active",
                            Community.deleted_at.is_(None),
                        )
                    )
            if tenant is None or group is None or role is None:
                raise InvitationTargetUnavailableError(
                    "invitation tenant, group or role is unavailable"
                )
            if community is None:
                raise InvitationCommunityUnavailableError(
                    "invitation community cannot be resolved for the accepting session"
                )

            existing_member = await self.session.scalar(
                select(GroupMember)
                .where(
                    GroupMember.group_id == group.id,
                    GroupMember.user_id == command.user_id,
                    GroupMember.status != "removed",
                    GroupMember.deleted_at.is_(None),
                )
                .with_for_update()
            )
            if existing_member is not None:
                raise InvitationAlreadyMemberError("user already belongs to invitation group")

            used_count = invitation.used_count + 1
            before = {
                "used_count": invitation.used_count,
                "status": invitation.status,
                "version": invitation.version,
            }
            invitation.used_count = used_count
            invitation.last_used_at = now
            invitation.status = "consumed" if used_count == invitation.max_uses else "active"
            invitation.version += 1
            invitation_status = invitation.status
            max_uses = invitation.max_uses
            event_type = "invitation.accepted"

            membership = GroupMember(
                id=uuid4(),
                tenant_id=tenant_id,
                group_id=group.id,
                user_id=command.user_id,
                role_id=role.id,
                data_scope_type=(
                    "TEAM_SET" if group.primary_community_id is not None else "COMMUNITY_SET"
                ),
                data_scope_json=(
                    {}
                    if group.primary_community_id is not None
                    else {"community_ids": [str(community.id)]}
                ),
                status="active",
                joined_at=now,
            )
            self.session.add(membership)

            if user.default_tenant_id is None:
                user.default_tenant_id = tenant.id
                user.default_community_id = community.id
                user.version += 1
            current_session.tenant_id = tenant.id
            current_session.community_id = community.id
            current_session.version += 1

            result = AcceptInvitationResult(
                invitation_id=invitation_id,
                membership_id=membership.id,
                tenant_id=tenant.id,
                community_id=community.id,
                group_id=group.id,
                role_code=role.code,
                used_count=used_count,
                max_uses=max_uses,
                invitation_status=invitation_status,
            )
            self.session.add(
                IdempotencyRecord(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    user_id=command.user_id,
                    action=INVITATION_ACCEPT_ACTION,
                    idempotency_key=command.idempotency_key,
                    request_fingerprint=request_fingerprint,
                    status="succeeded",
                    resource_type="group_member",
                    resource_id=membership.id,
                    response_status=200,
                    response_json=self._accept_response(result),
                    expires_at=now + timedelta(days=7),
                    completed_at=now,
                )
            )
            after = {
                "invitation_id": str(invitation.id),
                "group_id": str(group.id),
                "membership_id": str(membership.id),
                "role_code": role.code,
                "data_scope_type": membership.data_scope_type,
                "used_count": invitation.used_count,
                "invitation_status": invitation.status,
                "invitation_version": invitation.version,
            }
            event_payload = {
                "invitation_id": str(invitation.id),
                "group_id": str(group.id),
                "membership_id": str(membership.id),
                "user_id": str(command.user_id),
                "role_code": role.code,
            }
            self._add_governance(
                tenant_id=tenant.id,
                community_id=community.id,
                actor_user_id=command.user_id,
                actor_member_id=None,
                request_id=command.request_id,
                action=INVITATION_ACCEPT_ACTION,
                idempotency_key=command.idempotency_key,
                resource_type="group_member",
                resource_id=membership.id,
                before=before,
                after=after,
                event_type=event_type,
                event_payload=event_payload,
                now=now,
            )
            await self.session.commit()
            return result
        except IntegrityError:
            await self.session.rollback()
            replay_record = await self._find_idempotency(
                user_id=command.user_id,
                action=INVITATION_ACCEPT_ACTION,
                idempotency_key=command.idempotency_key,
                request_fingerprint=request_fingerprint,
                lock=False,
            )
            if replay_record is not None:
                return replace(
                    self._accept_result_from_response(replay_record.response_json),
                    idempotency_replayed=True,
                )
            raise
        except Exception:
            await self.session.rollback()
            raise

    async def _require_active_actor(
        self,
        *,
        user_id: UUID,
        session_id: UUID,
        now: datetime,
    ) -> tuple[UserProfile, Session]:
        user = await self.session.scalar(
            select(UserProfile)
            .where(
                UserProfile.id == user_id,
                UserProfile.status == "active",
                UserProfile.deleted_at.is_(None),
            )
            .with_for_update()
        )
        current_session = await self.session.scalar(
            select(Session)
            .where(
                Session.id == session_id,
                Session.user_id == user_id,
                Session.status == "active",
                Session.expires_at > now,
            )
            .with_for_update()
        )
        if user is None or current_session is None:
            raise InvitationActorUnavailableError("active user and current session are required")
        return user, current_session

    async def _require_scoped_manager(
        self,
        actor: InvitationActorScope,
        *,
        group_id: UUID,
        now: datetime,
    ) -> tuple[Group, Community]:
        _, current_session = await self._require_active_actor(
            user_id=actor.user_id,
            session_id=actor.session_id,
            now=now,
        )
        if (
            current_session.tenant_id != actor.tenant_id
            or current_session.community_id != actor.community_id
        ):
            raise InvitationActorUnavailableError(
                "current session scope does not match actor scope"
            )

        tenant = await self.session.scalar(
            select(Tenant).where(
                Tenant.id == actor.tenant_id,
                Tenant.status == "active",
                Tenant.deleted_at.is_(None),
            )
        )
        community = await self.session.scalar(
            select(Community).where(
                Community.id == actor.community_id,
                Community.tenant_id == actor.tenant_id,
                Community.status == "active",
                Community.deleted_at.is_(None),
            )
        )
        group = await self.session.scalar(
            select(Group)
            .where(
                Group.id == group_id,
                Group.tenant_id == actor.tenant_id,
                Group.primary_community_id == actor.community_id,
                Group.status == "active",
                Group.deleted_at.is_(None),
            )
            .with_for_update()
        )
        if tenant is None or community is None or group is None:
            raise InvitationTargetUnavailableError(
                "current tenant, community or group is unavailable"
            )

        if tenant.owner_user_id != actor.user_id:
            manager_membership = await self.session.scalar(
                select(GroupMember)
                .join(Role, Role.id == GroupMember.role_id)
                .join(RolePermission, RolePermission.role_id == Role.id)
                .where(
                    GroupMember.group_id == group.id,
                    GroupMember.tenant_id == actor.tenant_id,
                    GroupMember.user_id == actor.user_id,
                    GroupMember.status == "active",
                    GroupMember.deleted_at.is_(None),
                    Role.deleted_at.is_(None),
                    RolePermission.permission_code == "member.manage",
                    RolePermission.allowed.is_(True),
                )
                .with_for_update()
            )
            if manager_membership is None:
                raise InvitationPermissionDeniedError(
                    "member.manage is required for invitation management"
                )
        return group, community

    def _add_governance(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        actor_user_id: UUID,
        actor_member_id: UUID | None,
        request_id: str,
        action: str,
        idempotency_key: UUID,
        resource_type: str,
        resource_id: UUID,
        before: dict[str, object],
        after: dict[str, object],
        event_type: str,
        event_payload: dict[str, object],
        now: datetime,
    ) -> None:
        self.session.add(
            AuditLog(
                tenant_id=tenant_id,
                community_id=community_id,
                request_id=request_id,
                actor_user_id=actor_user_id,
                actor_member_id=actor_member_id,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                before_json=before,
                after_json=after,
                created_at=now,
            )
        )
        dedup_key = hashlib.sha256(
            f"{tenant_id}:{actor_user_id}:{action}:{idempotency_key}".encode()
        ).hexdigest()
        self.session.add(
            OutboxEvent(
                tenant_id=tenant_id,
                community_id=community_id,
                aggregate_type=resource_type,
                aggregate_id=resource_id,
                event_type=event_type,
                payload_json=event_payload,
                headers_json={
                    "request_id": request_id,
                    "actor_user_id": str(actor_user_id),
                },
                dedup_key=dedup_key,
                status="pending",
                available_at=now,
            )
        )

    async def _find_idempotency(
        self,
        *,
        user_id: UUID,
        action: str,
        idempotency_key: UUID,
        request_fingerprint: str,
        lock: bool = True,
    ) -> IdempotencyRecord | None:
        statement = select(IdempotencyRecord).where(
            IdempotencyRecord.user_id == user_id,
            IdempotencyRecord.action == action,
            IdempotencyRecord.idempotency_key == idempotency_key,
        )
        if lock:
            statement = statement.with_for_update()
        record = await self.session.scalar(statement)
        if record is None:
            return None
        if record.request_fingerprint != request_fingerprint:
            raise IdempotencyConflictError("idempotency key request body changed")
        if record.status == "processing":
            raise InvitationIdempotencyInProgressError("invitation operation is still processing")
        if record.status != "succeeded":
            return None
        return record

    @staticmethod
    def _create_response(
        result: CreateInvitationResult,
        *,
        code_ciphertext: str,
    ) -> dict[str, Any]:
        return {
            "invitation_id": str(result.invitation_id),
            "tenant_id": str(result.tenant_id),
            "community_id": str(result.community_id),
            "group_id": str(result.group_id),
            "default_role_code": result.default_role_code,
            "code_ciphertext": code_ciphertext,
            "expires_at": result.expires_at.isoformat(),
            "max_uses": result.max_uses,
            "used_count": result.used_count,
            "status": result.status,
        }

    def _create_result_from_response(
        self,
        response: dict[str, object],
    ) -> CreateInvitationResult:
        try:
            return CreateInvitationResult(
                invitation_id=UUID(str(response["invitation_id"])),
                tenant_id=UUID(str(response["tenant_id"])),
                community_id=UUID(str(response["community_id"])),
                group_id=UUID(str(response["group_id"])),
                default_role_code=str(response["default_role_code"]),
                code=self.code_manager.decrypt(str(response["code_ciphertext"])),
                expires_at=datetime.fromisoformat(str(response["expires_at"])),
                max_uses=int(response["max_uses"]),
                used_count=int(response["used_count"]),
                status=str(response["status"]),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise InvitationPersistenceConfigurationError(
                "stored invitation create response is invalid"
            ) from error

    @staticmethod
    def _revoke_response(result: RevokeInvitationResult) -> dict[str, Any]:
        return {
            "invitation_id": str(result.invitation_id),
            "status": result.status,
            "revoked_at": result.revoked_at.isoformat(),
        }

    @staticmethod
    def _revoke_result_from_response(
        response: dict[str, object],
    ) -> RevokeInvitationResult:
        try:
            return RevokeInvitationResult(
                invitation_id=UUID(str(response["invitation_id"])),
                status=str(response["status"]),
                revoked_at=datetime.fromisoformat(str(response["revoked_at"])),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise InvitationPersistenceConfigurationError(
                "stored invitation revoke response is invalid"
            ) from error

    @staticmethod
    def _accept_response(result: AcceptInvitationResult) -> dict[str, Any]:
        return {
            "invitation_id": str(result.invitation_id),
            "membership_id": str(result.membership_id),
            "tenant_id": str(result.tenant_id),
            "community_id": str(result.community_id),
            "group_id": str(result.group_id),
            "role_code": result.role_code,
            "used_count": result.used_count,
            "max_uses": result.max_uses,
            "invitation_status": result.invitation_status,
        }

    @staticmethod
    def _accept_result_from_response(
        response: dict[str, object],
    ) -> AcceptInvitationResult:
        try:
            return AcceptInvitationResult(
                invitation_id=UUID(str(response["invitation_id"])),
                membership_id=UUID(str(response["membership_id"])),
                tenant_id=UUID(str(response["tenant_id"])),
                community_id=UUID(str(response["community_id"])),
                group_id=UUID(str(response["group_id"])),
                role_code=str(response["role_code"]),
                used_count=int(response["used_count"]),
                max_uses=int(response["max_uses"]),
                invitation_status=str(response["invitation_status"]),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise InvitationPersistenceConfigurationError(
                "stored invitation accept response is invalid"
            ) from error
