from __future__ import annotations

import base64
import json

type CursorValue = str | int | bool


class InvalidCursorError(ValueError):
    pass


def encode_cursor(payload: dict[str, CursorValue]) -> str:
    raw = json.dumps(payload, ensure_ascii=True, separators=(",", ":"), sort_keys=True).encode(
        "utf-8"
    )
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_cursor(value: str) -> dict[str, CursorValue]:
    if not value or len(value) > 1024:
        raise InvalidCursorError("cursor is invalid")
    try:
        padded = value + "=" * (-len(value) % 4)
        raw = base64.b64decode(padded, altchars=b"-_", validate=True)
        decoded = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise InvalidCursorError("cursor is invalid") from error
    if not isinstance(decoded, dict) or not all(
        isinstance(key, str) and isinstance(item, (str, int, bool)) for key, item in decoded.items()
    ):
        raise InvalidCursorError("cursor is invalid")
    return decoded


__all__ = ["InvalidCursorError", "decode_cursor", "encode_cursor"]
