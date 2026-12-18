import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.domains.identity.security import SecurityConfigurationError
from app.domains.organization.invitation_security import (
    InvitationCodeCiphertextError,
    InvitationCodeManager,
    build_invitation_code_manager,
)

TEST_KEY = SecretStr("phase-1j-invitation-secret-key-at-least-32-bytes")


def test_invitation_code_is_hmaced_encrypted_and_recoverable_for_replay() -> None:
    manager = InvitationCodeManager(secret_key=TEST_KEY)
    protected = manager.protect(SecretStr("a1b2c3"))

    assert protected.code.get_secret_value() == "A1B2C3"
    assert len(protected.code_hash) == 64
    assert protected.code_hash != "A1B2C3"
    assert "A1B2C3" not in protected.code_ciphertext
    assert manager.decrypt(protected.code_ciphertext).get_secret_value() == "A1B2C3"
    assert str(protected.code) == "**********"


def test_hash_is_deterministic_per_key_and_ciphertext_is_authenticated() -> None:
    manager = InvitationCodeManager(secret_key=TEST_KEY)
    second_manager = InvitationCodeManager(
        secret_key=SecretStr("another-invitation-secret-key-at-least-32-bytes")
    )

    assert manager.hash_code(SecretStr(" a1b2c3 ")) == manager.hash_code(SecretStr("A1B2C3"))
    assert manager.hash_code(SecretStr("A1B2C3")) != second_manager.hash_code(SecretStr("A1B2C3"))
    protected = manager.issue()
    assert len(protected.code.get_secret_value()) == 6
    with pytest.raises(InvitationCodeCiphertextError):
        manager.decrypt(protected.code_ciphertext[:-2] + "xx")


def test_missing_or_weak_invitation_key_is_rejected() -> None:
    with pytest.raises(SecurityConfigurationError, match="INVITATION_CODE_KEY is required"):
        build_invitation_code_manager(Settings(invitation_code_key=None))
    with pytest.raises(SecurityConfigurationError, match="at least 32"):
        build_invitation_code_manager(Settings(invitation_code_key=SecretStr("too-short")))
