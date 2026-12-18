import pytest

from app.core.cursor_pagination import InvalidCursorError, decode_cursor, encode_cursor


def test_cursor_round_trip_is_opaque_and_stable() -> None:
    payload = {
        "created_at": "2026-08-14T12:00:00+00:00",
        "id": "11111111-1111-1111-1111-111111111111",
        "filter": "active",
    }

    cursor = encode_cursor(payload)

    assert "/" not in cursor
    assert decode_cursor(cursor) == payload


@pytest.mark.parametrize("cursor", ["", "not-base64!", "e30.bad"])
def test_invalid_cursor_is_rejected(cursor: str) -> None:
    with pytest.raises(InvalidCursorError):
        decode_cursor(cursor)
