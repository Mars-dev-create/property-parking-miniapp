from __future__ import annotations

import base64
from datetime import UTC, datetime

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from pydantic import SecretStr

from app.core.config import Settings
from app.domains.subscriptions.payment_service import _money_to_cents
from app.infrastructure.huifu import (
    HuifuGateway,
    HuifuRequestError,
    _canonical_data,
    _sign_data,
    _verify_data,
    huifu_request_date,
)


def _keys() -> tuple[str, str]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    public = (
        key.public_key()
        .public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        .decode()
    )
    return private, public


def _sign_raw(private_key, payload: str) -> str:
    signature = private_key.sign(
        payload.encode("utf-8"),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    return base64.b64encode(signature).decode("ascii")


def _settings(private: str, public: str) -> Settings:
    return Settings(
        huifu_enabled=True,
        huifu_sys_id="6666000000000001",
        huifu_id="6666000000000001",
        huifu_product_id="MCS",
        huifu_private_key=SecretStr(private),
        huifu_public_key=SecretStr(public),
        huifu_notify_url="https://api.example.com/api/v1/payments/huifu/notify",
    )


def test_huifu_signature_uses_sorted_compact_json_and_round_trips() -> None:
    private, public = _keys()
    gateway = HuifuGateway(_settings(private, public))
    data = {"z": "last", "a": "first", "nested": {"b": 2, "a": 1}}
    signature = _sign_data(gateway.private_key, data)
    assert _canonical_data(data) == '{"a":"first","nested":{"b":2,"a":1},"z":"last"}'
    assert _verify_data(gateway.public_key, data, signature)
    assert not _verify_data(gateway.public_key, {**data, "a": "changed"}, signature)


def test_huifu_callback_verification_uses_raw_resp_data() -> None:
    private, public = _keys()
    gateway = HuifuGateway(_settings(private, public))
    # 异步通知按 resp_data 原文验签：这里故意保留空格、非排序 key 和空字段，
    # 证明服务端没有先解析再重排 JSON。
    resp_data = (
        '{ "trans_stat" : "S", "req_seq_id" : "HF20261030120000abc", '
        '"trans_amt" : "99.00", "empty" : "" }'
    )
    signature = _sign_raw(gateway.private_key, resp_data)
    assert gateway.verify_callback(resp_data, signature)
    assert not gateway.verify_callback(resp_data.replace("99.00", "0.01"), signature)


def test_huifu_sync_response_verification_keeps_empty_values() -> None:
    private, public = _keys()
    gateway = HuifuGateway(_settings(private, public))
    data = {"b": "x", "a": "", "c": []}
    canonical = _canonical_data(data, drop_empty=False)
    signature = _sign_raw(gateway.private_key, canonical)
    assert _verify_data(gateway.public_key, data, signature)
    assert not _verify_data(gateway.public_key, data, signature, drop_empty=True)


def test_payment_amount_conversion_and_request_date() -> None:
    assert _money_to_cents("0.01") == 1
    assert _money_to_cents("99.90") == 9990
    assert _money_to_cents("0") is None
    assert _money_to_cents("not-money") is None
    assert huifu_request_date(datetime(2026, 10, 30, 16, 0, tzinfo=UTC)) == "20261031"
    with pytest.raises(HuifuRequestError):
        raise HuifuRequestError("payment unavailable")
