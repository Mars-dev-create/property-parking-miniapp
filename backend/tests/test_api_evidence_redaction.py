from tests.api_evidence import EvidenceRedactor


def test_api_evidence_redactor_removes_nested_credentials() -> None:
    redactor = EvidenceRedactor()
    raw = {
        "Authorization": "Bearer visible-token",
        "code": "wx-one-time-code",
        "nested": {
            "access_token": "access-secret",
            "refresh_token": "refresh-secret",
            "session_key": "session-secret",
            "api_key": "provider-secret",
        },
    }

    sanitized = redactor.sanitize(raw)

    rendered = str(sanitized)
    for forbidden in (
        "visible-token",
        "wx-one-time-code",
        "access-secret",
        "refresh-secret",
        "session-secret",
        "provider-secret",
    ):
        assert forbidden not in rendered
    assert sanitized["Authorization"] == "<redacted:authorization>"


def test_api_evidence_redactor_keeps_response_error_code() -> None:
    redactor = EvidenceRedactor()

    sanitized = redactor.sanitize(
        {"error": {"code": "AUTH_REQUIRED", "message": "会话无效"}},
        redact_code=False,
    )

    assert sanitized["error"]["code"] == "AUTH_REQUIRED"


def test_api_evidence_redactor_removes_person_phone_and_note() -> None:
    redactor = EvidenceRedactor()

    sanitized = redactor.sanitize(
        {
            "person": {
                "name": "虚构业主",
                "phones": [{"number": "13800001234", "phone_type": "mobile"}],
                "note": "虚构敏感备注",
            }
        }
    )

    rendered = str(sanitized)
    assert "13800001234" not in rendered
    assert "虚构敏感备注" not in rendered
    assert sanitized["person"]["phones"][0]["number"] == "<redacted:number>"


def test_api_evidence_redactor_removes_vehicle_plate_numbers() -> None:
    redactor = EvidenceRedactor()

    sanitized = redactor.sanitize(
        {
            "vehicle": {
                "plate_number": "粤B12345",
                "full_plate_number": "粤B12345",
                "display_plate_number": "粤B***45",
            }
        }
    )

    rendered = str(sanitized)
    assert "粤B12345" not in rendered
    assert sanitized["vehicle"]["plate_number"] == "<redacted:plate_number>"
    assert sanitized["vehicle"]["full_plate_number"] == "<redacted:full_plate_number>"
    assert sanitized["vehicle"]["display_plate_number"] == "粤B***45"
