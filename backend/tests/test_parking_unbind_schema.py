from app.domains.parking.schemas import UnbindParkingRelationshipRequest


def test_parking_unbind_reason_is_optional() -> None:
    payload = UnbindParkingRelationshipRequest(version=1)
    assert payload.reason == ""

    blank = UnbindParkingRelationshipRequest(version=1, reason="   ")
    assert blank.reason == ""

    normalized = UnbindParkingRelationshipRequest(version=1, reason="  租户  退租 ")
    assert normalized.reason == "租户 退租"
