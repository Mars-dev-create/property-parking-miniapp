import hashlib
import json
from typing import Any
from uuid import UUID


def build_member_action_fingerprint(
    *,
    membership_id: UUID,
    payload: dict[str, Any],
) -> str:
    canonical = json.dumps(
        {
            "action": "member.update",
            "membership_id": str(membership_id),
            "request": payload,
            "version": 1,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()
