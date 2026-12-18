from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
from threading import Lock
from typing import NoReturn, Protocol
from uuid import UUID

from app.core.config import get_settings
from app.core.errors import AppError, ErrorCode
from app.core.request_context import get_current_request_id
from app.domains.identity.repository import ScopeGrant
from app.domains.organization.resource_scope import ResourceScope
from app.domains.subscriptions.schemas import CurrentEntitlementsData
from app.models.identity_organization import Session

logger = logging.getLogger(__name__)


class AuthorizationStage(StrEnum):
    SCOPE_BINDING = "scope_binding"
    ENTITLEMENT = "entitlement"
    PERMISSION = "permission"
    RESOURCE_SCOPE = "resource_scope"


class AuthorizationReason(StrEnum):
    ACTIVE_SCOPE_REQUIRED = "active_scope_required"
    ACTIVE_SUBSCRIPTION_REQUIRED = "active_subscription_required"
    ENTITLEMENT_REQUIRED = "entitlement_required"
    ENTITLEMENT_WRITE_REQUIRED = "entitlement_write_required"
    PERMISSION_REQUIRED = "permission_required"
    PERMISSION_ACTOR_REQUIRED = "permission_actor_required"
    FULL_COMMUNITY_SCOPE_REQUIRED = "full_community_scope_required"


@dataclass(frozen=True)
class AuthorizationRequirement:
    permission: str
    operation_name: str
    entitlement_code: str | None = None
    entitlement_available: bool | None = None
    entitlement_write_allowed: bool | None = None
    write: bool = False
    require_all_resources: bool = False


@dataclass(frozen=True)
class AuthorizedActor:
    user_id: UUID
    member_id: UUID
    tenant_id: UUID
    community_id: UUID
    resource_scope: ResourceScope


@dataclass(frozen=True)
class AuthorizationDenialMetric:
    permission_code: str
    authorization_stage: str
    reason_code: str
    count: int


class AuthenticatedAuthorizationContext(Protocol):
    session_record: Session
    grant: ScopeGrant | None
    entitlements: CurrentEntitlementsData | None


_AUTHORIZATION_DENIAL_COUNTS: Counter[tuple[str, str, str]] = Counter()
_AUTHORIZATION_DENIAL_COUNTS_LOCK = Lock()


def authorization_denial_metrics_snapshot() -> tuple[AuthorizationDenialMetric, ...]:
    with _AUTHORIZATION_DENIAL_COUNTS_LOCK:
        items = tuple(sorted(_AUTHORIZATION_DENIAL_COUNTS.items()))
    return tuple(
        AuthorizationDenialMetric(
            permission_code=permission_code,
            authorization_stage=stage,
            reason_code=reason,
            count=count,
        )
        for (permission_code, stage, reason), count in items
    )


def reset_authorization_denial_metrics() -> None:
    with _AUTHORIZATION_DENIAL_COUNTS_LOCK:
        _AUTHORIZATION_DENIAL_COUNTS.clear()


def _member_id_for_denial(grant: ScopeGrant | None, permission: str) -> UUID | None:
    if grant is None:
        return None
    permission_member_id = grant.member_id_for(permission)
    if permission_member_id is not None:
        return permission_member_id
    return grant.member_ids[0] if grant.member_ids else None


def _record_denial(
    *,
    user_id: UUID,
    member_id: UUID | None,
    stage: AuthorizationStage,
    permission: str,
    reason: AuthorizationReason,
) -> None:
    metric_key = (permission, stage.value, reason.value)
    with _AUTHORIZATION_DENIAL_COUNTS_LOCK:
        _AUTHORIZATION_DENIAL_COUNTS[metric_key] += 1
    logger.warning(
        "authorization_denied request_id=%s user_id=%s member_id=%s "
        "permission_code=%s authorization_stage=%s reason_code=%s",
        get_current_request_id() or "unavailable",
        user_id,
        member_id or "none",
        permission,
        stage.value,
        reason.value,
    )


def _details(
    *,
    stage: AuthorizationStage,
    permission: str,
    reason: AuthorizationReason,
    entitlement_code: str | None = None,
) -> dict[str, object]:
    details: dict[str, object] = {
        "authorization_stage": stage.value,
        "permission_code": permission,
        "reason": reason.value,
    }
    if entitlement_code is not None:
        details["entitlement_code"] = entitlement_code
    return details


def _deny(
    *,
    status_code: int,
    code: ErrorCode,
    message: str,
    user_id: UUID,
    grant: ScopeGrant | None,
    stage: AuthorizationStage,
    permission: str,
    reason: AuthorizationReason,
    entitlement_code: str | None = None,
) -> NoReturn:
    _record_denial(
        user_id=user_id,
        member_id=_member_id_for_denial(grant, permission),
        stage=stage,
        permission=permission,
        reason=reason,
    )
    raise AppError(
        status_code=status_code,
        code=code,
        message=message,
        details=_details(
            stage=stage,
            permission=permission,
            reason=reason,
            entitlement_code=entitlement_code,
        ),
    )


def authorize_scoped_action(
    *,
    user_id: UUID,
    tenant_id: UUID | None,
    community_id: UUID | None,
    grant: ScopeGrant | None,
    requirement: AuthorizationRequirement,
) -> AuthorizedActor:
    if tenant_id is None or community_id is None or grant is None or not grant.member_ids:
        _deny(
            status_code=403,
            code=ErrorCode.PERMISSION_DENIED,
            message="请先绑定可访问的小区",
            user_id=user_id,
            grant=grant,
            stage=AuthorizationStage.SCOPE_BINDING,
            permission=requirement.permission,
            reason=AuthorizationReason.ACTIVE_SCOPE_REQUIRED,
        )

    if requirement.entitlement_code is not None:
        entitlement_allowed = (
            requirement.entitlement_write_allowed
            if requirement.write
            else requirement.entitlement_available
        )
        if entitlement_allowed is not True:
            _deny(
                status_code=403,
                code=ErrorCode.ENTITLEMENT_REQUIRED,
                message=f"当前套餐未开放{requirement.operation_name}",
                user_id=user_id,
                grant=grant,
                stage=AuthorizationStage.ENTITLEMENT,
                permission=requirement.permission,
                reason=(
                    AuthorizationReason.ENTITLEMENT_WRITE_REQUIRED
                    if requirement.write
                    else AuthorizationReason.ENTITLEMENT_REQUIRED
                ),
                entitlement_code=requirement.entitlement_code,
            )

    if requirement.permission not in grant.permissions:
        _deny(
            status_code=403,
            code=ErrorCode.PERMISSION_DENIED,
            message=f"当前角色没有{requirement.operation_name}",
            user_id=user_id,
            grant=grant,
            stage=AuthorizationStage.PERMISSION,
            permission=requirement.permission,
            reason=AuthorizationReason.PERMISSION_REQUIRED,
            entitlement_code=requirement.entitlement_code,
        )

    member_id = grant.member_id_for(requirement.permission)
    if member_id is None:
        _deny(
            status_code=403,
            code=ErrorCode.PERMISSION_DENIED,
            message=f"当前角色没有{requirement.operation_name}",
            user_id=user_id,
            grant=grant,
            stage=AuthorizationStage.PERMISSION,
            permission=requirement.permission,
            reason=AuthorizationReason.PERMISSION_ACTOR_REQUIRED,
            entitlement_code=requirement.entitlement_code,
        )

    resource_scope = grant.resource_scope_for(requirement.permission)
    if requirement.require_all_resources and not resource_scope.all_resources:
        _deny(
            status_code=403,
            code=ErrorCode.PERMISSION_DENIED,
            message="当前数据范围不能执行该操作",
            user_id=user_id,
            grant=grant,
            stage=AuthorizationStage.RESOURCE_SCOPE,
            permission=requirement.permission,
            reason=AuthorizationReason.FULL_COMMUNITY_SCOPE_REQUIRED,
            entitlement_code=requirement.entitlement_code,
        )

    return AuthorizedActor(
        user_id=user_id,
        member_id=member_id,
        tenant_id=tenant_id,
        community_id=community_id,
        resource_scope=resource_scope,
    )


def authorize_context(
    context: AuthenticatedAuthorizationContext,
    requirement: AuthorizationRequirement,
) -> AuthorizedActor:
    entitlement_available = requirement.entitlement_available
    entitlement_write_allowed = requirement.entitlement_write_allowed
    vip_enforced = get_settings().vip_enforcement_enabled
    if not vip_enforced:
        entitlement_available = True
        entitlement_write_allowed = True
    if requirement.entitlement_code is not None and vip_enforced:
        if context.entitlements is None:
            _deny(
                status_code=403,
                code=ErrorCode.ENTITLEMENT_REQUIRED,
                message=f"当前套餐未开放{requirement.operation_name}",
                user_id=context.session_record.user_id,
                grant=context.grant,
                stage=AuthorizationStage.ENTITLEMENT,
                permission=requirement.permission,
                reason=AuthorizationReason.ACTIVE_SUBSCRIPTION_REQUIRED,
                entitlement_code=requirement.entitlement_code,
            )
        entitlement = next(
            (
                item
                for item in context.entitlements.entitlements
                if item.code == requirement.entitlement_code
            ),
            None,
        )
        if entitlement is not None:
            entitlement_available = entitlement.available
            entitlement_write_allowed = entitlement.write_allowed
    return authorize_scoped_action(
        user_id=context.session_record.user_id,
        tenant_id=context.session_record.tenant_id,
        community_id=context.session_record.community_id,
        grant=context.grant,
        requirement=AuthorizationRequirement(
            permission=requirement.permission,
            operation_name=requirement.operation_name,
            entitlement_code=requirement.entitlement_code,
            entitlement_available=entitlement_available,
            entitlement_write_allowed=entitlement_write_allowed,
            write=requirement.write,
            require_all_resources=requirement.require_all_resources,
        ),
    )
