from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

from app.core.config import Settings


class HuifuConfigurationError(RuntimeError):
    """Raised when Huifu payment settings are incomplete."""


class HuifuRequestError(RuntimeError):
    """Raised when Huifu rejects or cannot complete an API request."""


class HuifuSignatureError(RuntimeError):
    """Raised when a Huifu signature cannot be verified."""


@dataclass(frozen=True)
class HuifuPreorderResult:
    pay_params: dict[str, str]
    provider_order_id: str | None
    provider_transaction_id: str | None
    raw: dict[str, Any]


def _load_key_material(value: str, *, private: bool) -> Any:
    value = value.strip().replace("\\n", "\n")
    if not value:
        raise HuifuConfigurationError("Huifu key is empty")
    try:
        if "BEGIN " in value:
            payload = value.encode("utf-8")
            if private:
                return serialization.load_pem_private_key(payload, password=None)
            return serialization.load_pem_public_key(payload)
        payload = base64.b64decode(value, validate=True)
        if private:
            return serialization.load_der_private_key(payload, password=None)
        return serialization.load_der_public_key(payload)
    except Exception as error:
        raise HuifuConfigurationError("Huifu key material is invalid") from error


def _canonical_data(value: dict[str, Any], *, drop_empty: bool = True) -> str:
    # 汇付 SDK 的请求签名口径：去掉空值、按第一层 key 的 ASCII 顺序排序，
    # 再用紧凑 JSON 编码；不能直接复用请求体原文。
    # 同步响应验签只排序、不丢空值，必须和 SDK 的 verify_sign 保持一致。
    if drop_empty:
        filtered = {
            key: value[key]
            for key in sorted(value)
            if value[key] is not None and value[key] not in ("", {}, [])
        }
    else:
        filtered = {key: value[key] for key in sorted(value) if value[key] is not None}
    return json.dumps(filtered, ensure_ascii=False, separators=(",", ":"))


def _sign_data(private_key: Any, data: dict[str, Any]) -> str:
    payload = _canonical_data(data).encode("utf-8")
    signature = private_key.sign(payload, padding.PKCS1v15(), hashes.SHA256())
    return base64.b64encode(signature).decode("ascii")


def _verify_payload(public_key: Any, payload: str, sign: str) -> bool:
    try:
        public_key.verify(
            base64.b64decode(sign, validate=True),
            payload.encode("utf-8"),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        return True
    except (InvalidSignature, ValueError):
        return False


def _verify_data(
    public_key: Any,
    data: dict[str, Any] | str,
    sign: str,
    *,
    drop_empty: bool = False,
) -> bool:
    if isinstance(data, str):
        try:
            parsed = json.loads(data)
        except json.JSONDecodeError:
            return False
        if not isinstance(parsed, dict):
            return False
        data = parsed
    return _verify_payload(
        public_key,
        _canonical_data(data, drop_empty=drop_empty),
        sign,
    )


class HuifuGateway:
    """Thin, testable adapter over the Huifu V3 payment API.

    The gateway owns request signing, response verification and callback
    signature verification. It deliberately does not persist any credential or
    raw callback payload.
    """

    def __init__(self, settings: Settings) -> None:
        if not settings.huifu_enabled:
            raise HuifuConfigurationError("Huifu payment is not enabled")
        required = {
            "HUIFU_SYS_ID": settings.huifu_sys_id,
            "HUIFU_ID": settings.huifu_id,
            "HUIFU_PRODUCT_ID": settings.huifu_product_id,
            "HUIFU_PRIVATE_KEY": settings.huifu_private_key,
            "HUIFU_PUBLIC_KEY": settings.huifu_public_key,
            "HUIFU_NOTIFY_URL": settings.huifu_notify_url,
        }
        missing = [name for name, value in required.items() if not value]
        if missing:
            raise HuifuConfigurationError("Huifu payment is missing " + ", ".join(missing))
        self.sys_id = settings.huifu_sys_id or ""
        self.huifu_id = settings.huifu_id or ""
        self.product_id = settings.huifu_product_id or ""
        self.notify_url = (settings.huifu_notify_url or "").strip()
        self.base_url = settings.huifu_api_base_url.rstrip("/")
        self.timeout_seconds = settings.huifu_request_timeout_seconds
        self.private_key = _load_key_material(
            settings.huifu_private_key.get_secret_value(), private=True
        )
        self.public_key = _load_key_material(
            settings.huifu_public_key.get_secret_value(), private=False
        )

    def _request_body(self, data: dict[str, Any]) -> dict[str, Any]:
        return {
            "sys_id": self.sys_id,
            "product_id": self.product_id,
            "sign": _sign_data(self.private_key, data),
            "data": data,
        }

    async def _post(self, path: str, data: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            response = await client.post(
                f"{self.base_url}{path}",
                json=self._request_body(data),
                headers={"Content-Type": "application/json;charset=utf-8"},
            )
        if response.status_code != 200:
            raise HuifuRequestError(f"Huifu HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError as error:
            raise HuifuRequestError("Huifu returned non-JSON response") from error
        data_value = payload.get("data")
        sign = payload.get("sign")
        if (
            isinstance(data_value, dict)
            and isinstance(sign, str)
            and sign
            and not _verify_data(self.public_key, data_value, sign)
        ):
            raise HuifuSignatureError("Huifu response signature is invalid")
        if not isinstance(data_value, dict):
            raise HuifuRequestError("Huifu response is missing data")
        return data_value

    async def create_jspay(
        self,
        *,
        req_seq_id: str,
        amount_cents: int,
        goods_desc: str,
        openid: str,
        app_id: str,
        request_date: str,
        expires_at: datetime,
    ) -> HuifuPreorderResult:
        if amount_cents <= 0:
            raise HuifuRequestError("Huifu payment amount must be positive")
        amount = f"{Decimal(amount_cents) / Decimal(100):.2f}"
        wx_data: dict[str, str] = {
            "sub_appid": app_id,
            "sub_openid": openid,
        }
        data: dict[str, Any] = {
            "req_date": request_date,
            "req_seq_id": req_seq_id,
            "huifu_id": self.huifu_id,
            "trade_type": "T_MINIAPP",
            "trans_amt": amount,
            "goods_desc": goods_desc[:127],
            "notify_url": self.notify_url,
            "wx_data": json.dumps(wx_data, ensure_ascii=False, separators=(",", ":")),
            "time_expire": expires_at.astimezone(ZoneInfo("Asia/Shanghai")).strftime(
                "%Y%m%d%H%M%S"
            ),
        }
        result = await self._post("/v3/trade/payment/jspay", data)
        pay_info = result.get("pay_info")
        if not isinstance(pay_info, str) or not pay_info:
            raise HuifuRequestError("Huifu response is missing pay_info")
        try:
            pay_params = json.loads(pay_info)
        except json.JSONDecodeError as error:
            raise HuifuRequestError("Huifu pay_info is invalid") from error
        if not isinstance(pay_params, dict):
            raise HuifuRequestError("Huifu pay_info is not an object")
        normalized_params = {
            key: str(value) for key, value in pay_params.items() if value is not None
        }
        required = {"appId", "timeStamp", "nonceStr", "package", "signType", "paySign"}
        if not required.issubset(normalized_params):
            raise HuifuRequestError("Huifu pay_info is incomplete")
        return HuifuPreorderResult(
            pay_params=normalized_params,
            provider_order_id=result.get("party_order_id"),
            provider_transaction_id=result.get("hf_seq_id"),
            raw=result,
        )

    async def query_payment(
        self,
        *,
        req_seq_id: str,
        request_date: str,
    ) -> dict[str, Any]:
        return await self._post(
            "/v3/trade/payment/scanpay/query",
            {
                "huifu_id": self.huifu_id,
                "org_req_date": request_date,
                "org_req_seq_id": req_seq_id,
            },
        )

    async def refund(
        self,
        *,
        req_seq_id: str,
        request_date: str,
        original_req_seq_id: str,
        original_request_date: str,
        amount_cents: int,
        reason: str,
    ) -> dict[str, Any]:
        amount = f"{Decimal(amount_cents) / Decimal(100):.2f}"
        return await self._post(
            "/v3/trade/payment/scanpay/refund",
            {
                "req_date": request_date,
                "req_seq_id": req_seq_id,
                "huifu_id": self.huifu_id,
                "org_req_date": original_request_date,
                "org_req_seq_id": original_req_seq_id,
                "ord_amt": amount,
                "remark": reason[:84],
                "notify_url": self.notify_url,
            },
        )

    def verify_callback(self, resp_data: str, sign: str) -> bool:
        # 官方示例对异步通知的 resp_data 原文验签，不能先解析再重排。
        return _verify_payload(self.public_key, resp_data, sign)


def huifu_request_date(now: datetime | None = None) -> str:
    value = now or datetime.now(UTC)
    return value.astimezone(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d")


def huifu_expiry(now: datetime, ttl_minutes: int) -> datetime:
    return now + timedelta(minutes=ttl_minutes)
