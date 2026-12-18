from __future__ import annotations

import hashlib
import json
from typing import Any
from uuid import UUID


class ShopDuplicateError(RuntimeError):
    pass


class ShopNotFoundError(RuntimeError):
    pass


class ShopStateConflictError(RuntimeError):
    pass


class ShopSubjectBindingNotFoundError(RuntimeError):
    pass


class ShopSubjectDuplicateError(RuntimeError):
    pass


def assert_shop_operation_relationships(
    operation_status: str,
    relation_types: set[str],
) -> None:
    if operation_status == "unverified":
        raise ShopStateConflictError("shop operation status must be verified before activation")
    if operation_status == "self_operated" and not relation_types.intersection(
        {"owner", "operator"}
    ):
        raise ShopStateConflictError("self-operated shop requires an owner or operator")
    if operation_status == "leased" and "tenant" not in relation_types:
        raise ShopStateConflictError("leased shop requires a tenant")
    if operation_status == "vacant" and relation_types.intersection({"tenant", "operator"}):
        raise ShopStateConflictError("vacant shop cannot have an active tenant or operator")


def build_shop_action_fingerprint(
    *,
    resource_id: UUID | None,
    action: str,
    payload: dict[str, Any],
) -> str:
    canonical = json.dumps(
        {
            "action": action,
            "resource_id": str(resource_id) if resource_id is not None else None,
            "request": payload,
            "version": 1,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
