from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from httpx import AsyncClient, Response

SENSITIVE_FIELDS = {
    "access_token",
    "authorization",
    "code",
    "full_plate_number",
    "full_number",
    "full_credit_code",
    "full_value",
    "note",
    "number",
    "password",
    "plate_number",
    "phone",
    "phone_number",
    "refresh_token",
    "session_key",
    "credit_code",
    "value",
}
SENSITIVE_FRAGMENTS = ("api_key", "apikey", "appsecret", "private_key", "secret")
UUID_PATTERN = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    re.IGNORECASE,
)
BEARER_PATTERN = re.compile(r"Bearer\s+\S+", re.IGNORECASE)


@dataclass(frozen=True)
class ApiInteraction:
    title: str
    method: str
    url: str
    request_headers: object
    request_body: object
    response_status: int
    response_body: object


class EvidenceRedactor:
    def __init__(self, known_uuid_labels: Mapping[str, str] | None = None) -> None:
        self._known_uuid_labels = {
            key.lower(): value for key, value in (known_uuid_labels or {}).items()
        }
        self._generated_uuid_labels: dict[str, str] = {}

    def sanitize(
        self,
        value: Any,
        *,
        field_name: str | None = None,
        redact_code: bool = True,
    ) -> Any:
        normalized_field = (field_name or "").lower().replace("-", "_")
        if self._is_sensitive_field(normalized_field, redact_code=redact_code):
            label = normalized_field or "credential"
            return f"<redacted:{label}>"
        if normalized_field == "request_id":
            return "<request-id>"
        if normalized_field in {"expires_at", "refresh_expires_at"}:
            return "<timestamp>"

        if isinstance(value, Mapping):
            return {
                str(key): self.sanitize(
                    item,
                    field_name=str(key),
                    redact_code=redact_code,
                )
                for key, item in value.items()
            }
        if isinstance(value, (list, tuple)):
            return [self.sanitize(item, redact_code=redact_code) for item in value]
        if isinstance(value, str):
            return self._sanitize_string(value)
        return value

    def _is_sensitive_field(self, field_name: str, *, redact_code: bool) -> bool:
        is_explicitly_sensitive = field_name in SENSITIVE_FIELDS and (
            field_name != "code" or redact_code
        )
        return is_explicitly_sensitive or any(
            fragment in field_name for fragment in SENSITIVE_FRAGMENTS
        )

    def _sanitize_string(self, value: str) -> str:
        if BEARER_PATTERN.search(value):
            return "<redacted:authorization>"
        if UUID_PATTERN.fullmatch(value):
            normalized = value.lower()
            known_label = self._known_uuid_labels.get(normalized)
            if known_label:
                return known_label
            if normalized not in self._generated_uuid_labels:
                index = len(self._generated_uuid_labels) + 1
                self._generated_uuid_labels[normalized] = f"<generated-uuid-{index:02d}>"
            return self._generated_uuid_labels[normalized]
        return value


class ApiEvidenceRecorder:
    def __init__(
        self,
        *,
        known_uuid_labels: Mapping[str, str] | None = None,
        heading: str = "Phase 1G-A API 自动化验收记录",
        test_file: str = "tests/test_api_acceptance_evidence.py",
    ) -> None:
        self._redactor = EvidenceRedactor(known_uuid_labels)
        self._interactions: list[ApiInteraction] = []
        self._heading = heading
        self._test_file = test_file

    async def request(
        self,
        client: AsyncClient,
        *,
        title: str,
        method: str,
        path: str,
        headers: Mapping[str, str] | None = None,
        json_body: object | None = None,
        files: Mapping[str, tuple[str, bytes, str]] | None = None,
        redact_response_data_code: bool = False,
    ) -> Response:
        response = await client.request(
            method,
            path,
            headers=headers,
            json=json_body,
            files=files,
        )
        try:
            response_body: object = response.json()
        except ValueError:
            content_type = response.headers.get("content-type", "").split(";", 1)[0]
            if (
                content_type.startswith("image/")
                or content_type == "application/pdf"
                or content_type
                == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            ):
                response_body = {
                    "content_type": content_type,
                    "size_bytes": len(response.content),
                    "sha256": hashlib.sha256(response.content).hexdigest(),
                }
            else:
                response_body = response.text

        sanitized_response = self._redactor.sanitize(response_body, redact_code=False)
        if redact_response_data_code and isinstance(sanitized_response, dict):
            data = sanitized_response.get("data")
            if isinstance(data, dict):
                for key in ("code", "invite_code"):
                    if key in data:
                        data[key] = "<redacted:invitation_code>"

        self._interactions.append(
            ApiInteraction(
                title=title,
                method=method.upper(),
                url=str(response.request.url),
                request_headers=self._redactor.sanitize(dict(headers or {})),
                request_body=self._redactor.sanitize(
                    json_body
                    if files is None
                    else {
                        name: {
                            "filename": value[0],
                            "size_bytes": len(value[1]),
                            "content_type": value[2],
                        }
                        for name, value in files.items()
                    }
                ),
                response_status=response.status_code,
                response_body=sanitized_response,
            )
        )
        return response

    def render_markdown(self) -> str:
        lines = [
            f"# {self._heading}",
            "",
            (
                "> 本文件由 `pytest` 专用验收场景生成。请求经过 FastAPI ASGI 链路和 "
                "PostgreSQL 测试事务；所有认证凭据、微信临时 code、密钥、动态 UUID "
                "与过期时间均已脱敏或稳定化。"
            ),
            "",
            "## 执行方式",
            "",
            "```bash",
            "cd backend",
            "TEST_DATABASE_URL=postgresql+asyncpg://<user>:<password>@127.0.0.1:5432/<database> \\",
            f"  uv run pytest -vv -s {self._test_file}",
            "```",
            "",
            f"共记录 **{len(self._interactions)}** 次 API 请求。",
            "",
        ]
        for index, interaction in enumerate(self._interactions, start=1):
            lines.extend(
                [
                    f"## API-{index:02d} {interaction.title}",
                    "",
                    f"- 请求方法：`{interaction.method}`",
                    f"- 接口地址：`{interaction.url}`",
                    f"- 响应状态码：`{interaction.response_status}`",
                    "",
                    "### 请求头",
                    "",
                    "```json",
                    self._as_json(interaction.request_headers),
                    "```",
                    "",
                    "### 请求内容",
                    "",
                    "```json",
                    self._as_json(interaction.request_body),
                    "```",
                    "",
                    "### 响应内容",
                    "",
                    "```json",
                    self._as_json(interaction.response_body),
                    "```",
                    "",
                ]
            )
        return "\n".join(lines)

    def write_markdown(self, output_path: Path) -> str:
        rendered = self.render_markdown()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(rendered, encoding="utf-8")
        return rendered

    @staticmethod
    def _as_json(value: object) -> str:
        return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)
