import hashlib
import json
from typing import Any
from uuid import UUID


def build_group_action_fingerprint(
    *,
    action: str,
    group_id: UUID | None,
    payload: dict[str, Any],
) -> str:
    canonical = json.dumps(
        {
            "action": action,
            "group_id": str(group_id) if group_id else None,
            "request": payload,
            "version": 1,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()
