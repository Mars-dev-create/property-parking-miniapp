from pydantic import SecretStr

from app.domains.organization.community_security import CommunityDataProtector


def test_community_address_uses_authenticated_randomized_ciphertext() -> None:
    protector = CommunityDataProtector(secret_key=SecretStr("c" * 32))
    first = protector.encrypt_address(SecretStr("北京市 朝阳区 虚构路 1 号"))
    second = protector.encrypt_address(SecretStr("北京市 朝阳区 虚构路 1 号"))

    assert first != second
    assert "虚构路".encode() not in first
    assert protector.decrypt_address(first).get_secret_value() == "北京市 朝阳区 虚构路 1 号"
