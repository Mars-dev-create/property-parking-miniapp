from pydantic import SecretStr
from pytest import raises

from app.domains.shops.security import ShopCiphertextError, ShopDataProtector


def build_protector(
    key: str = "shop-data-key-for-tests-at-least-32-bytes",
) -> ShopDataProtector:
    return ShopDataProtector(secret_key=SecretStr(key))


def test_shop_remark_uses_randomized_ciphertext_and_stable_fingerprint() -> None:
    protector = build_protector()
    remark = SecretStr("临街商铺，交付前复核消防通道")

    first = protector.encrypt_remark(remark)
    second = protector.encrypt_remark(remark)

    assert first != second
    assert protector.decrypt_remark(first).get_secret_value() == remark.get_secret_value()
    assert protector.fingerprint_remark(remark) == protector.fingerprint_remark(remark)


def test_shop_remark_is_key_scoped_and_authenticated() -> None:
    first = build_protector()
    second = build_protector("different-shop-data-key-for-tests-at-least-32-bytes")
    ciphertext = first.encrypt_remark(SecretStr("虚构商铺备注"))

    with raises(ShopCiphertextError):
        second.decrypt_remark(ciphertext)
