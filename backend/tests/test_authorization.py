import logging
from types import MappingProxyType
from uuid import UUID

import pytest

from app.core.errors import AppError, ErrorCode
from app.domains.authorization import (
    AuthorizationDenialMetric,
    AuthorizationRequirement,
    authorization_denial_metrics_snapshot,
    authorize_scoped_action,
    reset_authorization_denial_metrics,
)
from app.domains.authorization_matrix import PERMISSION_DEFINITIONS, PermissionDefinition
from app.domains.identity.repository import ScopeGrant
from app.domains.organization.resource_scope import ResourceScope

USER_ID = UUID("10000000-0000-4000-8000-000000000001")
TENANT_ID = UUID("20000000-0000-4000-8000-000000000002")
COMMUNITY_ID = UUID("30000000-0000-4000-8000-000000000003")
MEMBER_ID = UUID("40000000-0000-4000-8000-000000000004")
BUILDING_ID = UUID("50000000-0000-4000-8000-000000000005")


def _grant(*, permissions: frozenset[str], scope: ResourceScope) -> ScopeGrant:
    return ScopeGrant(
        tenant_id=TENANT_ID,
        community_id=COMMUNITY_ID,
        community_timezone="Asia/Shanghai",
        member_ids=(MEMBER_ID,),
        role_codes=("MANAGER",),
        permissions=permissions,
        permission_member_ids=MappingProxyType(
            {permission: MEMBER_ID for permission in permissions}
        ),
        permission_resource_scopes=MappingProxyType(
            {permission: scope for permission in permissions}
        ),
    )


def _requirement(**overrides: object) -> AuthorizationRequirement:
    values: dict[str, object] = {
        "permission": "building.write",
        "operation_name": "楼栋编辑权限",
        "entitlement_code": "building.enabled",
        "entitlement_available": True,
        "entitlement_write_allowed": True,
        "write": True,
    }
    values.update(overrides)
    return AuthorizationRequirement(**values)  # type: ignore[arg-type]


def _assert_denied(
    error: AppError,
    *,
    code: ErrorCode,
    stage: str,
    reason: str,
) -> None:
    assert error.status_code == 403
    assert error.code == code
    assert error.details == {
        "authorization_stage": stage,
        "permission_code": "building.write",
        "reason": reason,
        "entitlement_code": "building.enabled",
    }


def test_authorization_allows_permission_with_full_entitlement_and_scope() -> None:
    grant = _grant(
        permissions=frozenset({"building.write"}),
        scope=ResourceScope(building_ids=frozenset({BUILDING_ID})),
    )

    actor = authorize_scoped_action(
        user_id=USER_ID,
        tenant_id=TENANT_ID,
        community_id=COMMUNITY_ID,
        grant=grant,
        requirement=_requirement(),
    )

    assert actor.user_id == USER_ID
    assert actor.member_id == MEMBER_ID
    assert actor.resource_scope.allows_building(BUILDING_ID, require_full=True)


def test_authorization_rejects_missing_scope_before_entitlement_and_permission() -> None:
    with pytest.raises(AppError) as raised:
        authorize_scoped_action(
            user_id=USER_ID,
            tenant_id=None,
            community_id=None,
            grant=None,
            requirement=_requirement(
                entitlement_available=False,
                entitlement_write_allowed=False,
            ),
        )

    error = raised.value
    assert error.code == ErrorCode.PERMISSION_DENIED
    assert error.details == {
        "authorization_stage": "scope_binding",
        "permission_code": "building.write",
        "reason": "active_scope_required",
    }


def test_authorization_rejects_entitlement_before_permission() -> None:
    grant = _grant(permissions=frozenset(), scope=ResourceScope.none())

    with pytest.raises(AppError) as raised:
        authorize_scoped_action(
            user_id=USER_ID,
            tenant_id=TENANT_ID,
            community_id=COMMUNITY_ID,
            grant=grant,
            requirement=_requirement(
                entitlement_available=False,
                entitlement_write_allowed=False,
            ),
        )

    _assert_denied(
        raised.value,
        code=ErrorCode.ENTITLEMENT_REQUIRED,
        stage="entitlement",
        reason="entitlement_write_required",
    )


def test_authorization_rejects_permission_after_entitlement() -> None:
    grant = _grant(permissions=frozenset(), scope=ResourceScope.none())

    with pytest.raises(AppError) as raised:
        authorize_scoped_action(
            user_id=USER_ID,
            tenant_id=TENANT_ID,
            community_id=COMMUNITY_ID,
            grant=grant,
            requirement=_requirement(),
        )

    _assert_denied(
        raised.value,
        code=ErrorCode.PERMISSION_DENIED,
        stage="permission",
        reason="permission_required",
    )


def test_authorization_rejects_partial_scope_for_full_community_operation() -> None:
    grant = _grant(
        permissions=frozenset({"building.write"}),
        scope=ResourceScope(building_ids=frozenset({BUILDING_ID})),
    )

    with pytest.raises(AppError) as raised:
        authorize_scoped_action(
            user_id=USER_ID,
            tenant_id=TENANT_ID,
            community_id=COMMUNITY_ID,
            grant=grant,
            requirement=_requirement(require_all_resources=True),
        )

    _assert_denied(
        raised.value,
        code=ErrorCode.PERMISSION_DENIED,
        stage="resource_scope",
        reason="full_community_scope_required",
    )


def test_read_entitlement_uses_availability_while_write_uses_write_allowed() -> None:
    grant = _grant(
        permissions=frozenset({"building.write"}),
        scope=ResourceScope.all(),
    )

    actor = authorize_scoped_action(
        user_id=USER_ID,
        tenant_id=TENANT_ID,
        community_id=COMMUNITY_ID,
        grant=grant,
        requirement=_requirement(
            entitlement_available=True,
            entitlement_write_allowed=False,
            write=False,
        ),
    )
    assert actor.member_id == MEMBER_ID

    with pytest.raises(AppError) as raised:
        authorize_scoped_action(
            user_id=USER_ID,
            tenant_id=TENANT_ID,
            community_id=COMMUNITY_ID,
            grant=grant,
            requirement=_requirement(
                entitlement_available=True,
                entitlement_write_allowed=False,
            ),
        )

    assert raised.value.code == ErrorCode.ENTITLEMENT_REQUIRED
    assert raised.value.details["reason"] == "entitlement_write_required"


@pytest.mark.parametrize(
    "permission_definition",
    PERMISSION_DEFINITIONS,
    ids=lambda item: item.code,
)
def test_each_configurable_permission_has_an_explicit_allow_case(
    permission_definition: PermissionDefinition,
) -> None:
    grant = _grant(
        permissions=frozenset({permission_definition.code}),
        scope=ResourceScope.all(),
    )

    actor = authorize_scoped_action(
        user_id=USER_ID,
        tenant_id=TENANT_ID,
        community_id=COMMUNITY_ID,
        grant=grant,
        requirement=AuthorizationRequirement(
            permission=permission_definition.code,
            operation_name=permission_definition.name,
            entitlement_code=permission_definition.entitlement_code,
            entitlement_available=True,
            entitlement_write_allowed=True,
            write=permission_definition.risk_level != "low",
        ),
    )

    assert actor.member_id == MEMBER_ID
    assert actor.resource_scope.all_resources is True


@pytest.mark.parametrize(
    "permission_definition",
    PERMISSION_DEFINITIONS,
    ids=lambda item: item.code,
)
def test_each_configurable_permission_has_an_explicit_custom_role_deny_case(
    permission_definition: PermissionDefinition,
) -> None:
    grant = _grant(permissions=frozenset(), scope=ResourceScope.none())

    with pytest.raises(AppError) as raised:
        authorize_scoped_action(
            user_id=USER_ID,
            tenant_id=TENANT_ID,
            community_id=COMMUNITY_ID,
            grant=grant,
            requirement=AuthorizationRequirement(
                permission=permission_definition.code,
                operation_name=permission_definition.name,
                entitlement_code=permission_definition.entitlement_code,
                entitlement_available=True,
                entitlement_write_allowed=True,
                write=permission_definition.risk_level != "low",
            ),
        )

    assert raised.value.code == ErrorCode.PERMISSION_DENIED
    assert raised.value.details == {
        "authorization_stage": "permission",
        "permission_code": permission_definition.code,
        "reason": "permission_required",
        "entitlement_code": permission_definition.entitlement_code,
    }


def test_authorization_denial_observability_is_safe_and_low_cardinality(caplog) -> None:
    reset_authorization_denial_metrics()
    grant = _grant(permissions=frozenset(), scope=ResourceScope.none())

    with (
        caplog.at_level(logging.WARNING, logger="app.domains.authorization"),
        pytest.raises(AppError),
    ):
        authorize_scoped_action(
            user_id=USER_ID,
            tenant_id=TENANT_ID,
            community_id=COMMUNITY_ID,
            grant=grant,
            requirement=_requirement(),
        )

    assert authorization_denial_metrics_snapshot() == (
        AuthorizationDenialMetric(
            permission_code="building.write",
            authorization_stage="permission",
            reason_code="permission_required",
            count=1,
        ),
    )
    log_text = caplog.text
    assert "request_id=unavailable" in log_text
    assert f"user_id={USER_ID}" in log_text
    assert f"member_id={MEMBER_ID}" in log_text
    assert "permission_code=building.write" in log_text
    assert "authorization_stage=permission" in log_text
    assert "reason_code=permission_required" in log_text
    for forbidden in (
        "Bearer sensitive-session-token",
        "13800000000",
        "京A12345",
        "91110000SENSITIVE",
        "sensitive-request-body",
    ):
        assert forbidden not in log_text


def test_phase1_vip_disabled_allows_feature_when_entitlement_is_missing(monkeypatch) -> None:
    from types import SimpleNamespace

    from app.domains.authorization import authorize_context

    grant = _grant(
        permissions=frozenset({"building.write"}),
        scope=ResourceScope(building_ids=frozenset({BUILDING_ID})),
    )
    context = SimpleNamespace(
        session_record=SimpleNamespace(
            user_id=USER_ID,
            tenant_id=TENANT_ID,
            community_id=COMMUNITY_ID,
        ),
        grant=grant,
        entitlements=None,
    )
    monkeypatch.setattr(
        "app.domains.authorization.get_settings",
        lambda: SimpleNamespace(vip_enforcement_enabled=False),
    )

    actor = authorize_context(
        context,
        _requirement(entitlement_available=False, entitlement_write_allowed=False),
    )

    assert actor.user_id == USER_ID
    assert actor.member_id == MEMBER_ID
