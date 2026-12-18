from __future__ import annotations

import hashlib
import json
from uuid import UUID

from app.domains.people.security import SubjectDataProtector
from app.domains.room_features.schemas import UpdateRoomFeaturesRequest


class RoomFeatureRoomNotFoundError(RuntimeError):
    pass


class RoomFeatureStateConflictError(RuntimeError):
    pass


def build_room_feature_fingerprint(
    *,
    room_id: UUID,
    payload: UpdateRoomFeaturesRequest,
    protector: SubjectDataProtector,
) -> str:
    items: list[dict[str, object]] = []
    for item in payload.items:
        note_fingerprint = protector.fingerprint_text(item.note) if item.note is not None else None
        items.append(
            {
                "code": item.code,
                "version": item.version,
                "presence": item.presence,
                "quantity": item.quantity,
                "flag_value": item.flag_value,
                "note_fingerprint": note_fingerprint,
            }
        )
    canonical = json.dumps(
        {
            "action": "room_features.update",
            "room_id": str(room_id),
            "items": sorted(items, key=lambda value: str(value["code"])),
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


__all__ = [
    "RoomFeatureRoomNotFoundError",
    "RoomFeatureStateConflictError",
    "build_room_feature_fingerprint",
]
