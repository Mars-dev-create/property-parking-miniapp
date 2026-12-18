from __future__ import annotations

from collections.abc import Iterator

from app.main import create_app


def _operations(schema: dict[str, object]) -> Iterator[tuple[str, str, dict[str, object]]]:
    paths = schema["paths"]
    assert isinstance(paths, dict)
    for path, path_item in paths.items():
        assert isinstance(path, str)
        assert isinstance(path_item, dict)
        for method, operation in path_item.items():
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue
            assert isinstance(operation, dict)
            yield path, method, operation


def _contract(
    schema: dict[str, object],
    path: str,
    method: str,
) -> dict[str, object]:
    paths = schema["paths"]
    assert isinstance(paths, dict)
    path_item = paths[path]
    assert isinstance(path_item, dict)
    operation = path_item[method]
    assert isinstance(operation, dict)
    contract = operation["x-security-contract"]
    assert isinstance(contract, dict)
    return contract


def test_every_api_operation_has_a_machine_readable_security_contract() -> None:
    application = create_app()
    schema = application.openapi()
    operations = list(_operations(schema))

    assert len(operations) == len(application.state.security_contracts) == 255
    for path, method, operation in operations:
        contract = operation.get("x-security-contract")
        assert isinstance(contract, dict), f"missing contract: {method} {path}"
        assert contract["access_model"] in {
            "public",
            "credential_exchange",
            "operator_token",
            "authenticated",
            "self_resource",
            "scoped_rbac",
            "scoped_self_resource",
        }
        assert contract["automatic_write_replay"] is False
        if contract["access_model"] in {"scoped_rbac", "scoped_self_resource"}:
            assert contract["permissions"], f"scoped route has no permission: {method} {path}"
            assert contract["scope_requirement"] != "none"


def test_mutations_require_idempotency_and_audit_or_an_explicit_safe_exemption() -> None:
    schema = create_app().openapi()
    for path, method, operation in _operations(schema):
        contract = operation["x-security-contract"]
        assert isinstance(contract, dict)
        parameters = operation.get("parameters", [])
        assert isinstance(parameters, list)
        has_idempotency_header = any(
            isinstance(parameter, dict) and parameter.get("name") == "Idempotency-Key"
            for parameter in parameters
        )
        if contract["idempotency"] == "required":
            assert has_idempotency_header, f"contract/header drift: {method} {path}"
            assert contract["audit"] == "required"
            continue
        assert not has_idempotency_header, f"unexpected idempotency header: {method} {path}"
        if method in {"post", "put", "patch", "delete"}:
            assert contract.get("idempotency_exemption"), (
                f"mutation has no idempotency requirement or exemption: {method} {path}"
            )
            assert contract["audit"] == "none"


def test_security_contract_maps_representative_authorization_boundaries() -> None:
    schema = create_app().openapi()

    workspace_bootstrap = _contract(schema, "/api/v1/tenants/bootstrap", "post")
    assert workspace_bootstrap["access_model"] == "authenticated"
    assert workspace_bootstrap["scope_requirement"] == "none"
    assert workspace_bootstrap["idempotency"] == "required"
    assert workspace_bootstrap["audit"] == "required"

    building_create = _contract(schema, "/api/v1/buildings", "post")
    assert building_create == {
        "access_model": "scoped_rbac",
        "scope_requirement": "full_community",
        "permissions": ["building.write"],
        "permission_resolution": "fixed",
        "entitlement_codes": ["building.enabled"],
        "entitlement_mode": "write_allowed",
        "idempotency": "required",
        "audit": "required",
        "out_of_scope_visibility": "not_applicable",
        "automatic_write_replay": False,
    }

    building_get = _contract(schema, "/api/v1/buildings/{building_id}", "get")
    assert building_get["permissions"] == ["building.read"]
    assert building_get["entitlement_mode"] == "available"
    assert building_get["out_of_scope_visibility"] == "not_found"

    roles = _contract(schema, "/api/v1/roles", "get")
    assert roles["permissions"] == ["member.manage"]
    assert roles["entitlement_codes"] == ["custom_rbac.enabled"]
    assert roles["entitlement_mode"] == "write_allowed"

    community_create = _contract(schema, "/api/v1/communities", "post")
    assert community_create["permissions"] == ["community.manage"]
    assert community_create["scope_requirement"] == "full_community"
    assert community_create["entitlement_codes"] == ["building.enabled"]
    assert community_create["entitlement_mode"] == "write_allowed"
    assert community_create["idempotency"] == "required"

    utility = _contract(
        schema,
        "/api/v1/utility-records/{record_id}/payments",
        "get",
    )
    assert utility["permissions"] == ["building.read", "shop.read", "parking.read"]
    assert utility["permission_resolution"] == "resource_dependent"
    assert utility["entitlement_mode"] == "resource_dependent"

    invitation_accept = _contract(schema, "/api/v1/invites/actions/accept", "post")
    assert invitation_accept["access_model"] == "authenticated"
    assert invitation_accept["scope_requirement"] == "none"
    assert invitation_accept["idempotency"] == "required"

    room_features = _contract(schema, "/api/v1/rooms/{room_id}/features", "get")
    assert room_features["permissions"] == ["room_feature.read", "room_feature.write"]
    assert room_features["permission_resolution"] == "query_dependent"
    assert room_features["entitlement_mode"] == "available"

    room_subjects = _contract(schema, "/api/v1/rooms/{room_id}/subjects", "get")
    assert room_subjects["permissions"] == ["building.read", "building.write"]
    assert room_subjects["permission_resolution"] == "query_dependent"

    subject_get = _contract(schema, "/api/v1/subjects/{subject_id}", "get")
    assert subject_get["permissions"] == ["building.read", "building.write"]
    assert subject_get["permission_resolution"] == "query_dependent"

    room_feature_update = _contract(schema, "/api/v1/rooms/{room_id}/features", "patch")
    assert room_feature_update["permissions"] == ["room_feature.write"]
    assert room_feature_update["entitlement_mode"] == "write_allowed"
    assert room_feature_update["idempotency"] == "required"
    assert room_feature_update["audit"] == "required"

    statistics_dashboard = _contract(schema, "/api/v1/statistics/dashboard", "get")
    assert statistics_dashboard["permissions"] == ["statistics.read"]
    assert statistics_dashboard["permission_resolution"] == "fixed"

    statistics_room_features = _contract(
        schema,
        "/api/v1/statistics/room-features/{feature_code}/rooms",
        "get",
    )
    assert statistics_room_features["permissions"] == [
        "statistics.read",
        "room_feature.statistics",
        "room_feature.read",
    ]
    assert statistics_room_features["permission_resolution"] == "fixed"

    refresh = _contract(schema, "/api/v1/auth/refresh", "post")
    assert refresh["access_model"] == "credential_exchange"
    assert refresh["idempotency"] == "none"
    assert refresh["idempotency_exemption"]

    read_notification = _contract(schema, "/api/v1/notifications/read-all", "post")
    assert read_notification["access_model"] == "self_resource"
    assert read_notification["idempotency"] == "intrinsic"

    assert _contract(schema, "/api/v1/health/live", "get")["access_model"] == "public"
    assert _contract(schema, "/api/v1/health/ready", "get")["access_model"] == "public"
    assert _contract(schema, "/api/v1/health/runtime", "get")["access_model"] == "operator_token"

    subject_search = _contract(schema, "/api/v1/subjects/actions/search", "post")
    assert subject_search["permissions"] == ["building.read"]
    assert subject_search["idempotency"] == "none"
    assert subject_search["idempotency_exemption"]

    property_bill_preview = _contract(
        schema,
        "/api/v1/billing/property-bills/actions/preview",
        "post",
    )
    assert property_bill_preview["permissions"] == ["property_fee.record"]
    assert property_bill_preview["idempotency"] == "none"
    assert property_bill_preview["idempotency_exemption"]

    parking_bill_preview = _contract(
        schema,
        "/api/v1/billing/parking-bills/actions/preview",
        "post",
    )
    assert parking_bill_preview["permissions"] == ["parking_fee.record"]
    assert parking_bill_preview["idempotency"] == "none"
    assert parking_bill_preview["idempotency_exemption"]

    utility_batch_preview = _contract(
        schema,
        "/api/v1/units/{unit_id}/utility-records/actions/batch-preview",
        "post",
    )
    assert utility_batch_preview["permissions"] == ["utility_fee.write"]
    assert utility_batch_preview["entitlement_codes"] == ["building.enabled"]
    assert utility_batch_preview["idempotency"] == "none"
    assert utility_batch_preview["idempotency_exemption"]

    utility_batch_create = _contract(
        schema,
        "/api/v1/units/{unit_id}/utility-records/actions/batch-create",
        "post",
    )
    assert utility_batch_create["permissions"] == ["utility_fee.write"]
    assert utility_batch_create["entitlement_codes"] == ["building.enabled"]
    assert utility_batch_create["idempotency"] == "required"
    assert utility_batch_create["audit"] == "required"

    utility_meter_batch_preview = _contract(
        schema,
        "/api/v1/units/{unit_id}/utility-meters/actions/batch-preview",
        "post",
    )
    assert utility_meter_batch_preview["permissions"] == ["utility_fee.write"]
    assert utility_meter_batch_preview["entitlement_codes"] == ["building.enabled"]
    assert utility_meter_batch_preview["idempotency"] == "none"
    assert utility_meter_batch_preview["idempotency_exemption"]

    utility_meter_batch_create = _contract(
        schema,
        "/api/v1/units/{unit_id}/utility-meters/actions/batch-create",
        "post",
    )
    assert utility_meter_batch_create["permissions"] == ["utility_fee.write"]
    assert utility_meter_batch_create["entitlement_codes"] == ["building.enabled"]
    assert utility_meter_batch_create["idempotency"] == "required"
    assert utility_meter_batch_create["audit"] == "required"
