from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Literal

from fastapi import APIRouter
from fastapi.routing import APIRoute


class AccessModel(StrEnum):
    PUBLIC = "public"
    CREDENTIAL_EXCHANGE = "credential_exchange"
    OPERATOR_TOKEN = "operator_token"
    AUTHENTICATED = "authenticated"
    SELF_RESOURCE = "self_resource"
    SCOPED_RBAC = "scoped_rbac"
    SCOPED_SELF_RESOURCE = "scoped_self_resource"


class ScopeRequirement(StrEnum):
    NONE = "none"
    ACTIVE_SCOPE = "active_scope"
    ACTOR_SCOPE = "actor_scope"
    FULL_COMMUNITY = "full_community"
    SELF_ASSETS = "self_assets"


class EntitlementMode(StrEnum):
    NONE = "none"
    AVAILABLE = "available"
    WRITE_ALLOWED = "write_allowed"
    RESOURCE_DEPENDENT = "resource_dependent"


class IdempotencyMode(StrEnum):
    NONE = "none"
    REQUIRED = "required"
    INTRINSIC = "intrinsic"


class AuditMode(StrEnum):
    NONE = "none"
    REQUIRED = "required"


PermissionResolution = Literal["fixed", "query_dependent", "resource_dependent"]


@dataclass(frozen=True)
class SecurityContract:
    access_model: AccessModel
    scope_requirement: ScopeRequirement
    permissions: tuple[str, ...] = ()
    permission_resolution: PermissionResolution = "fixed"
    entitlement_codes: tuple[str, ...] = ()
    entitlement_mode: EntitlementMode = EntitlementMode.NONE
    idempotency: IdempotencyMode = IdempotencyMode.NONE
    idempotency_exemption: str | None = None
    audit: AuditMode = AuditMode.NONE
    out_of_scope_visibility: Literal["not_applicable", "not_found"] = "not_applicable"
    automatic_write_replay: bool = False

    def openapi_extension(self) -> dict[str, object]:
        return asdict(self)


_INTRINSIC_IDEMPOTENT_ENDPOINTS = {
    "bind_session_scope",
    "logout",
    "mark_all_notifications_read",
    "mark_notification_read",
    "mark_chat_read",
    "report_chat_message",
    "resolve_group_report",
}

_NON_BUSINESS_MUTATION_EXEMPTIONS = {
    "wechat_login": "credential exchange guarded by rate limits and one-time provider code",
    "refresh_session": "refresh-token rotation is the authentication protocol",
    "preview_building": "pure calculation without persistence",
    "preview_parking_ledger_action": "pure calculation without persistence",
    "preview_property_bills": "read-only billing calculation without persistence",
    "preview_property_fee_rule": "read-only formula calculation without persistence",
    "preview_parking_bills": "read-only parking billing calculation without persistence",
    "preview_room_utility_record_batch": (
        "read-only bounded utility reading scope calculation without persistence"
    ),
    "preview_room_utility_meter_batch": (
        "read-only bounded utility meter initialization scope without persistence"
    ),
    "preflight_import": "bounded temporary upload; confirm is the governed business mutation",
    "search_subjects": "read-only sensitive search expressed as POST to avoid query leakage",
    "search_vehicles": "read-only sensitive search expressed as POST to avoid query leakage",
    "issue_export_download_grant": "short-lived stateless credential issuance",
    "issue_chat_ws_ticket": "short-lived stateless WebSocket credential issuance",
    "wechat_media_check_callback": (
        "WeChat media check push is SHA1-signature verified and idempotent by trace_id"
    ),
    "huifu_payment_notify": (
        "Huifu payment callback is RSA-signature verified and idempotent by provider event"
    ),
    "validate_parking_map_document": (
        "read-only parking map document validation without persistence"
    ),
    "validate_bindings": "read-only parking map binding validation without persistence",
    "preview_cross_floor_copy": "read-only parking map copy preview without persistence",
}

_EXPORT_WRITE_ENTITLEMENT_ENDPOINTS = {
    "cancel_export",
    "consume_export_download_grant",
    "create_export",
    "download_export_content",
    "issue_export_download_grant",
    "retry_export",
}


def _single_method(route: APIRoute) -> str:
    methods = sorted((route.methods or set()) - {"HEAD", "OPTIONS"})
    if len(methods) != 1:
        raise RuntimeError(f"security contract requires one method: {route.path} {methods}")
    return methods[0]


def _has_idempotency_header(route: APIRoute) -> bool:
    return any(field.alias == "Idempotency-Key" for field in route.dependant.header_params)


def _mutation_contract(route: APIRoute) -> tuple[IdempotencyMode, str | None, AuditMode]:
    method = _single_method(route)
    name = route.endpoint.__name__
    if _has_idempotency_header(route):
        return IdempotencyMode.REQUIRED, None, AuditMode.REQUIRED
    if method not in {"POST", "PUT", "PATCH", "DELETE"}:
        return IdempotencyMode.NONE, None, AuditMode.NONE
    if name in _INTRINSIC_IDEMPOTENT_ENDPOINTS:
        return (
            IdempotencyMode.INTRINSIC,
            "operation is naturally repeatable and only narrows session or read state",
            AuditMode.NONE,
        )
    exemption = _NON_BUSINESS_MUTATION_EXEMPTIONS.get(name)
    if exemption is None:
        raise RuntimeError(
            f"mutating route lacks Idempotency-Key and an explicit exemption: "
            f"{method} {route.path} ({name})"
        )
    return IdempotencyMode.NONE, exemption, AuditMode.NONE


def _contract(
    route: APIRoute,
    *,
    access_model: AccessModel,
    scope_requirement: ScopeRequirement,
    permissions: tuple[str, ...] = (),
    permission_resolution: PermissionResolution = "fixed",
    entitlement_codes: tuple[str, ...] = (),
    entitlement_mode: EntitlementMode = EntitlementMode.NONE,
) -> SecurityContract:
    idempotency, exemption, audit = _mutation_contract(route)
    return SecurityContract(
        access_model=access_model,
        scope_requirement=scope_requirement,
        permissions=permissions,
        permission_resolution=permission_resolution,
        entitlement_codes=entitlement_codes,
        entitlement_mode=entitlement_mode,
        idempotency=idempotency,
        idempotency_exemption=exemption,
        audit=audit,
        out_of_scope_visibility=(
            "not_found"
            if access_model in {AccessModel.SCOPED_RBAC, AccessModel.SCOPED_SELF_RESOURCE}
            and "{" in route.path
            else "not_applicable"
        ),
    )


def _ledger_permission(name: str, prefix: str) -> str:
    if name.startswith(("list_", "get_", "download_")):
        return f"{prefix}.read"
    if name.startswith("delete_") or name.startswith(("deactivate_", "archive_")):
        return f"{prefix}.delete"
    return f"{prefix}.write"


def _billing_profile(route: APIRoute) -> tuple[str, str]:
    name = route.endpoint.__name__
    is_read = _single_method(route) == "GET"
    if "parking" in name:
        return ("parking.read" if is_read else "parking_fee.record", "parking.enabled")
    if "shop" in name:
        return ("shop.read" if is_read else "shop_fee.record", "shop.enabled")
    return ("building.read" if is_read else "property_fee.record", "building.enabled")


def _utility_profile(
    route: APIRoute,
) -> tuple[tuple[str, ...], tuple[str, ...], PermissionResolution]:
    name = route.endpoint.__name__
    method = _single_method(route)
    if method != "GET":
        if "room_utility" in name:
            return ("utility_fee.write",), ("building.enabled",), "fixed"
        if "shop_utility" in name:
            return ("utility_fee.write",), ("shop.enabled",), "fixed"
        if "parking_utility" in name:
            return ("utility_fee.write",), ("parking.enabled",), "fixed"
        return (
            ("utility_fee.write",),
            ("building.enabled", "shop.enabled", "parking.enabled"),
            "resource_dependent",
        )
    if "room_utility" in name:
        return ("building.read",), ("building.enabled",), "fixed"
    if "shop_utility" in name:
        return ("shop.read",), ("shop.enabled",), "fixed"
    if "parking_utility" in name:
        return ("parking.read",), ("parking.enabled",), "fixed"
    return (
        ("building.read", "shop.read", "parking.read"),
        ("building.enabled", "shop.enabled", "parking.enabled"),
        "resource_dependent",
    )


def security_contract_for_route(route: APIRoute) -> SecurityContract:
    module = route.endpoint.__module__.rsplit(".", maxsplit=1)[-1]
    name = route.endpoint.__name__

    if module == "health":
        return _contract(
            route,
            access_model=(
                AccessModel.OPERATOR_TOKEN
                if name in {"outbox_health", "runtime_health"}
                else AccessModel.PUBLIC
            ),
            scope_requirement=ScopeRequirement.NONE,
        )
    if module == "auth":
        return _contract(
            route,
            access_model=(
                AccessModel.CREDENTIAL_EXCHANGE
                if name in {"wechat_login", "refresh_session"}
                else AccessModel.AUTHENTICATED
            ),
            scope_requirement=ScopeRequirement.NONE,
        )
    if module == "tenants":
        return _contract(
            route,
            access_model=AccessModel.AUTHENTICATED,
            scope_requirement=ScopeRequirement.NONE,
        )
    if module == "communities":
        write = _single_method(route) != "GET"
        return _contract(
            route,
            access_model=AccessModel.SCOPED_RBAC,
            scope_requirement=ScopeRequirement.FULL_COMMUNITY,
            permissions=("community.manage",),
            entitlement_codes=("building.enabled",),
            entitlement_mode=(
                EntitlementMode.WRITE_ALLOWED if write else EntitlementMode.AVAILABLE
            ),
        )
    if module == "subscriptions":
        if name == "huifu_payment_notify":
            return _contract(
                route,
                access_model=AccessModel.PUBLIC,
                scope_requirement=ScopeRequirement.NONE,
            )
        if name in {
            "create_subscription_order_endpoint",
            "get_subscription_order_endpoint",
            "refund_subscription_order_endpoint",
        }:
            return _contract(
                route,
                access_model=AccessModel.SCOPED_RBAC,
                scope_requirement=ScopeRequirement.ACTIVE_SCOPE,
                permissions=("member.manage",),
                entitlement_codes=("building.enabled",),
                entitlement_mode=EntitlementMode.AVAILABLE,
            )
        return _contract(
            route,
            access_model=AccessModel.AUTHENTICATED,
            scope_requirement=(
                ScopeRequirement.NONE if name == "list_plans" else ScopeRequirement.ACTIVE_SCOPE
            ),
        )
    if module in {"profile", "notifications"}:
        return _contract(
            route,
            access_model=AccessModel.SELF_RESOURCE,
            scope_requirement=(
                ScopeRequirement.ACTIVE_SCOPE
                if module == "profile" and _has_idempotency_header(route)
                else ScopeRequirement.NONE
            ),
        )
    if module == "invitations" and name == "accept_invitation":
        return _contract(
            route,
            access_model=AccessModel.AUTHENTICATED,
            scope_requirement=ScopeRequirement.NONE,
        )
    if module == "resident":
        return _contract(
            route,
            access_model=AccessModel.SCOPED_SELF_RESOURCE,
            scope_requirement=ScopeRequirement.SELF_ASSETS,
            permissions=("building.read",),
            entitlement_codes=("building.enabled",),
            entitlement_mode=EntitlementMode.AVAILABLE,
        )
    if module == "buildings":
        permission = _ledger_permission(name, "building")
        permissions = (permission,)
        resolution: PermissionResolution = "fixed"
        if name == "list_unit_rooms":
            permissions = ("building.read", "room_feature.read")
            resolution = "query_dependent"
        return _contract(
            route,
            access_model=AccessModel.SCOPED_RBAC,
            scope_requirement=(
                ScopeRequirement.FULL_COMMUNITY
                if name == "create_building"
                else ScopeRequirement.ACTOR_SCOPE
            ),
            permissions=permissions,
            permission_resolution=resolution,
            entitlement_codes=("building.enabled",),
            entitlement_mode=(
                EntitlementMode.AVAILABLE
                if permission == "building.read"
                else EntitlementMode.WRITE_ALLOWED
            ),
        )
    if module == "shops":
        permission = _ledger_permission(name, "shop")
        return _contract(
            route,
            access_model=AccessModel.SCOPED_RBAC,
            scope_requirement=(
                ScopeRequirement.FULL_COMMUNITY
                if name == "create_shop"
                else ScopeRequirement.ACTOR_SCOPE
            ),
            permissions=(permission,),
            entitlement_codes=("shop.enabled",),
            entitlement_mode=(
                EntitlementMode.AVAILABLE
                if permission == "shop.read"
                else EntitlementMode.WRITE_ALLOWED
            ),
        )
    if module == "parking":
        if name == "get_parking_space":
            permissions = ("parking.read", "parking.write")
            resolution: PermissionResolution = "query_dependent"
        else:
            permissions = (_ledger_permission(name, "parking"),)
            resolution = "fixed"
        write = permissions != ("parking.read",)
        return _contract(
            route,
            access_model=AccessModel.SCOPED_RBAC,
            scope_requirement=(
                ScopeRequirement.FULL_COMMUNITY if write else ScopeRequirement.ACTOR_SCOPE
            ),
            permissions=permissions,
            permission_resolution=resolution,
            entitlement_codes=("parking.enabled",),
            entitlement_mode=(
                EntitlementMode.WRITE_ALLOWED if write else EntitlementMode.AVAILABLE
            ),
        )
    if module == "parking_maps":
        read_names = {
            "list_maps",
            "get_map",
            "validate_parking_map_document",
            "validate_bindings",
            "preview_cross_floor_copy",
            "list_versions",
            "get_published",
        }
        read = name in read_names
        return _contract(
            route,
            access_model=AccessModel.SCOPED_RBAC,
            scope_requirement=(
                ScopeRequirement.ACTOR_SCOPE if read else ScopeRequirement.FULL_COMMUNITY
            ),
            permissions=("parking.read" if read else "parking.write",),
            entitlement_codes=("parking.enabled",),
            entitlement_mode=(EntitlementMode.AVAILABLE if read else EntitlementMode.WRITE_ALLOWED),
        )
    if module == "billing":
        permission, entitlement = _billing_profile(route)
        return _contract(
            route,
            access_model=AccessModel.SCOPED_RBAC,
            scope_requirement=ScopeRequirement.ACTOR_SCOPE,
            permissions=(permission,),
            entitlement_codes=(entitlement,),
            entitlement_mode=(
                EntitlementMode.AVAILABLE
                if permission.endswith(".read")
                else EntitlementMode.WRITE_ALLOWED
            ),
        )
    if module == "utilities":
        permissions, entitlements, resolution = _utility_profile(route)
        return _contract(
            route,
            access_model=AccessModel.SCOPED_RBAC,
            scope_requirement=ScopeRequirement.ACTOR_SCOPE,
            permissions=permissions,
            permission_resolution=resolution,
            entitlement_codes=entitlements,
            entitlement_mode=(
                EntitlementMode.RESOURCE_DEPENDENT
                if resolution == "resource_dependent"
                else EntitlementMode.WRITE_ALLOWED
                if permissions == ("utility_fee.write",)
                else EntitlementMode.AVAILABLE
            ),
        )
    if module in {"people", "vehicles"}:
        read = name.startswith(("list_", "get_", "search_"))
        permission = "building.read" if read else "building.write"
        sensitive_parameter = any(
            parameter.name == "include_sensitive" for parameter in route.dependant.query_params
        )
        if module == "people" and read and sensitive_parameter:
            return _contract(
                route,
                access_model=AccessModel.SCOPED_RBAC,
                scope_requirement=ScopeRequirement.ACTOR_SCOPE,
                permissions=("building.read", "building.write"),
                permission_resolution="query_dependent",
                entitlement_codes=("building.enabled",),
                entitlement_mode=EntitlementMode.AVAILABLE,
            )
        return _contract(
            route,
            access_model=AccessModel.SCOPED_RBAC,
            scope_requirement=ScopeRequirement.ACTOR_SCOPE,
            permissions=(permission,),
            entitlement_codes=("building.enabled",),
            entitlement_mode=(EntitlementMode.AVAILABLE if read else EntitlementMode.WRITE_ALLOWED),
        )
    if module == "room_features":
        read = name.startswith("list_")
        permission = "room_feature.read" if read else "room_feature.write"
        sensitive_parameter = any(
            parameter.name == "include_sensitive" for parameter in route.dependant.query_params
        )
        if read and sensitive_parameter:
            resolution = "query_dependent"
            permissions = ("room_feature.read", "room_feature.write")
        else:
            resolution = "fixed"
            permissions = (permission,)
        return _contract(
            route,
            access_model=AccessModel.SCOPED_RBAC,
            scope_requirement=ScopeRequirement.ACTOR_SCOPE,
            permissions=permissions,
            permission_resolution=resolution,
            entitlement_codes=("building.enabled",),
            entitlement_mode=(EntitlementMode.AVAILABLE if read else EntitlementMode.WRITE_ALLOWED),
        )
    if module == "statistics":
        if name == "statistics_room_feature_rooms":
            permissions = (
                "statistics.read",
                "room_feature.statistics",
                "room_feature.read",
            )
            resolution = "fixed"
        elif any(
            parameter.name == "include_room_features" for parameter in route.dependant.query_params
        ):
            permissions = ("statistics.read", "room_feature.statistics")
            resolution = "query_dependent"
        else:
            permissions = ("statistics.read",)
            resolution = "fixed"
        return _contract(
            route,
            access_model=AccessModel.SCOPED_RBAC,
            scope_requirement=ScopeRequirement.ACTOR_SCOPE,
            permissions=permissions,
            permission_resolution=resolution,
            entitlement_codes=("building.enabled",),
            entitlement_mode=EntitlementMode.AVAILABLE,
        )
    if module == "exports":
        write = name in _EXPORT_WRITE_ENTITLEMENT_ENDPOINTS
        return _contract(
            route,
            access_model=AccessModel.SCOPED_RBAC,
            scope_requirement=ScopeRequirement.ACTOR_SCOPE,
            permissions=("export.execute",),
            entitlement_codes=("export.enabled",),
            entitlement_mode=(
                EntitlementMode.WRITE_ALLOWED if write else EntitlementMode.AVAILABLE
            ),
        )
    if module == "imports":
        return _contract(
            route,
            access_model=AccessModel.SCOPED_RBAC,
            scope_requirement=ScopeRequirement.FULL_COMMUNITY,
            permissions=("building.write",),
            entitlement_codes=("building.enabled",),
            entitlement_mode=EntitlementMode.WRITE_ALLOWED,
        )
    if module in {"members", "invitations"}:
        return _contract(
            route,
            access_model=AccessModel.SCOPED_RBAC,
            scope_requirement=ScopeRequirement.ACTIVE_SCOPE,
            permissions=("member.manage",),
            entitlement_codes=("building.enabled",),
            entitlement_mode=EntitlementMode.WRITE_ALLOWED,
        )
    if module == "groups" and name == "leave_group":
        return _contract(
            route,
            access_model=AccessModel.AUTHENTICATED,
            scope_requirement=ScopeRequirement.ACTIVE_SCOPE,
        )
    if module in {"roles", "groups"}:
        return _contract(
            route,
            access_model=AccessModel.SCOPED_RBAC,
            scope_requirement=ScopeRequirement.ACTIVE_SCOPE,
            permissions=("member.manage",),
            entitlement_codes=("custom_rbac.enabled",),
            entitlement_mode=EntitlementMode.WRITE_ALLOWED,
        )
    if module == "chat":
        if name in {
            "download_chat_image",
            "fetch_chat_media",
            "wechat_media_check_verify",
            "wechat_media_check_callback",
        }:
            return _contract(
                route,
                access_model=AccessModel.PUBLIC,
                scope_requirement=ScopeRequirement.NONE,
            )
        if name in {"list_group_reports", "resolve_group_report"}:
            return _contract(
                route,
                access_model=AccessModel.SCOPED_RBAC,
                scope_requirement=ScopeRequirement.ACTIVE_SCOPE,
                permissions=("member.manage",),
                entitlement_codes=("custom_rbac.enabled",),
                entitlement_mode=EntitlementMode.WRITE_ALLOWED,
            )
        return _contract(
            route,
            access_model=AccessModel.AUTHENTICATED,
            scope_requirement=ScopeRequirement.ACTIVE_SCOPE,
        )
    if module == "audit":
        return _contract(
            route,
            access_model=AccessModel.SCOPED_RBAC,
            scope_requirement=ScopeRequirement.ACTIVE_SCOPE,
            permissions=("member.manage",),
            entitlement_codes=("building.enabled",),
            entitlement_mode=EntitlementMode.AVAILABLE,
        )
    raise RuntimeError(
        f"route has no security contract resolver: {_single_method(route)} "
        f"{route.path} ({route.endpoint.__module__}.{name})"
    )


def attach_security_contracts(router: APIRouter) -> tuple[SecurityContract, ...]:
    contracts: list[SecurityContract] = []

    def attach(current_router: APIRouter) -> None:
        for route in current_router.routes:
            if isinstance(route, APIRoute):
                contract = security_contract_for_route(route)
                route.openapi_extra = {
                    **(route.openapi_extra or {}),
                    "x-security-contract": contract.openapi_extension(),
                }
                contracts.append(contract)
                continue
            original_router = getattr(route, "original_router", None)
            if original_router is not None:
                attach(original_router)

    attach(router)
    return tuple(contracts)
