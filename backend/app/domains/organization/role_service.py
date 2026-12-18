import hashlib
import json
from typing import Any
from uuid import UUID


def build_role_action_fingerprint(
    *,
    action: str,
    role_id: UUID | None,
    payload: dict[str, Any],
) -> str:
    canonical = json.dumps(
        {
            "action": action,
            "role_id": str(role_id) if role_id is not None else None,
            "request": payload,
            "version": 1,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def custom_role_code(role_id: UUID) -> str:
    return f"CUSTOM_{role_id.hex[:16].upper()}"
