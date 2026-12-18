from __future__ import annotations

import hashlib
import json
from typing import Any
from uuid import UUID


def build_community_action_fingerprint(
    *,
    action: str,
    community_id: UUID | None,
    payload: dict[str, Any],
) -> str:
    canonical = json.dumps(
        {
            "action": action,
            "community_id": str(community_id) if community_id else None,
            "request": payload,
            "version": 1,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
