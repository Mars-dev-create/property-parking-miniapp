from __future__ import annotations

import hashlib
import json
from typing import Any
from uuid import UUID


class VehicleNotFoundError(RuntimeError):
    pass


class RoomVehicleBindingNotFoundError(RuntimeError):
    pass


class VehicleDuplicateError(RuntimeError):
    pass


class RoomVehicleDuplicateError(RuntimeError):
    pass


class VehicleMetadataConflictError(RuntimeError):
    pass


class VehicleStateConflictError(RuntimeError):
    pass


def build_vehicle_action_fingerprint(
    *,
    resource_id: UUID,
    action: str,
    payload: dict[str, Any],
) -> str:
    canonical = json.dumps(
        {
            "action": action,
            "resource_id": str(resource_id),
            "request": payload,
            "version": 1,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
