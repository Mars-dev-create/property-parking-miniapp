from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import SecretStr

from app.core.config import Settings
from app.domains.identity.security import SecurityConfigurationError, require_key

WECHAT_APP_ID_PATTERN = re.compile(r"^wx[0-9a-fA-F]{16}$")
OTEL_NAMESPACE_PATTERN = re.compile(r"^[a-z][a-z0-9.-]{2,62}$")
OFFICIAL_CODE2SESSION_URL = "https://api.weixin.qq.com/sns/jscode2session"
PLACEHOLDER_MARKERS = ("<replace", "changeme", "example-secret", "placeholder")
REQUIRED_SECRET_FIELDS = (
    ("operator_health_token", "OPERATOR_HEALTH_TOKEN"),
    ("rate_limit_hash_key", "RATE_LIMIT_HASH_KEY"),
    ("identity_hash_key", "IDENTITY_HASH_KEY"),
    ("identity_encryption_key", "IDENTITY_ENCRYPTION_KEY"),
    ("session_token_hash_key", "SESSION_TOKEN_HASH_KEY"),
    ("invitation_code_key", "INVITATION_CODE_KEY"),
    ("subject_data_key", "SUBJECT_DATA_KEY"),
    ("vehicle_data_key", "VEHICLE_DATA_KEY"),
)


@dataclass(frozen=True)
class ReleasePreflightIssue:
    code: str
    message: str


def _contains_placeholder(value: str) -> bool:
    normalized = value.strip().lower()
    return any(marker in normalized for marker in PLACEHOLDER_MARKERS)


def _secret_value(secret: SecretStr | None) -> str | None:
    return None if secret is None else secret.get_secret_value()


def _validate_database(settings: Settings, issues: list[ReleasePreflightIssue]) -> None:
    database_url = _secret_value(settings.database_url)
    if not database_url:
        issues.append(
            ReleasePreflightIssue("database.required", "DATABASE_URL is required for release.")
        )
        return
    try:
        parsed = urlsplit(database_url)
        hostname = parsed.hostname
    except ValueError:
        parsed = None
        hostname = None
    if parsed is None or parsed.scheme != "postgresql+asyncpg" or not hostname:
        issues.append(
            ReleasePreflightIssue(
                "database.invalid_url",
                "DATABASE_URL must be a postgresql+asyncpg URL with a hostname.",
            )
        )
        return
    if hostname.lower() in {"localhost", "127.0.0.1", "::1"}:
        issues.append(
            ReleasePreflightIssue(
                "database.loopback_forbidden",
                "Release DATABASE_URL must not target loopback from the application container.",
            )
        )
    if not parsed.username or parsed.password is None or _contains_placeholder(database_url):
        issues.append(
            ReleasePreflightIssue(
                "database.credentials_invalid",
                "DATABASE_URL must contain non-placeholder credentials.",
            )
        )
    if settings.database_echo:
        issues.append(
            ReleasePreflightIssue(
                "database.echo_forbidden",
                "DATABASE_ECHO must be false in a release environment.",
            )
        )


def _validate_cors(settings: Settings, issues: list[ReleasePreflightIssue]) -> None:
    if not settings.cors_allowed_origins:
        issues.append(
            ReleasePreflightIssue(
                "cors.required",
                "At least one exact HTTPS CORS origin is required for release.",
            )
        )
        return
    if len(set(settings.cors_allowed_origins)) != len(settings.cors_allowed_origins):
        issues.append(ReleasePreflightIssue("cors.duplicate", "CORS origins must be unique."))
    for origin in settings.cors_allowed_origins:
        try:
            parsed = urlsplit(origin)
        except ValueError:
            parsed = None
        if (
            parsed is None
            or parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
            or parsed.path not in {"", "/"}
            or "*" in origin
            or parsed.hostname.lower() in {"localhost", "127.0.0.1", "::1"}
        ):
            issues.append(
                ReleasePreflightIssue(
                    "cors.invalid_origin",
                    "Every CORS origin must be one exact non-loopback HTTPS origin.",
                )
            )
            break


def _validate_secrets(settings: Settings, issues: list[ReleasePreflightIssue]) -> None:
    values: list[str] = []
    for field_name, setting_name in REQUIRED_SECRET_FIELDS:
        secret = getattr(settings, field_name)
        try:
            value = require_key(secret, setting_name).decode("utf-8")
        except (SecurityConfigurationError, UnicodeDecodeError):
            issues.append(
                ReleasePreflightIssue(
                    "secrets.required_or_weak",
                    "All release security keys must be present and contain at least "
                    "32 UTF-8 bytes.",
                )
            )
            return
        if _contains_placeholder(value):
            issues.append(
                ReleasePreflightIssue(
                    "secrets.placeholder",
                    "Release security keys must not contain placeholder values.",
                )
            )
            return
        values.append(value)
    if len(set(values)) != len(values):
        issues.append(
            ReleasePreflightIssue(
                "secrets.reused",
                "Each release security purpose must use distinct key material.",
            )
        )


def _validate_wechat(settings: Settings, issues: list[ReleasePreflightIssue]) -> None:
    if not settings.wechat_app_id or not WECHAT_APP_ID_PATTERN.fullmatch(
        settings.wechat_app_id.strip()
    ):
        issues.append(
            ReleasePreflightIssue(
                "wechat.app_id_invalid",
                "WECHAT_APP_ID must match the reviewed Mini Program AppID format.",
            )
        )
    app_secret = _secret_value(settings.wechat_app_secret)
    if not app_secret or len(app_secret.encode("utf-8")) < 32 or _contains_placeholder(app_secret):
        issues.append(
            ReleasePreflightIssue(
                "wechat.app_secret_invalid",
                "WECHAT_APP_SECRET must be injected securely and must not be a placeholder.",
            )
        )
    if settings.wechat_code2session_url.strip() != OFFICIAL_CODE2SESSION_URL:
        issues.append(
            ReleasePreflightIssue(
                "wechat.endpoint_invalid",
                "WECHAT_CODE2SESSION_URL must use the official HTTPS endpoint.",
            )
        )


def _validate_storage(settings: Settings, issues: list[ReleasePreflightIssue]) -> None:
    storage_paths = (
        Path(settings.file_storage_dir).resolve(),
        Path(settings.data_import_storage_dir).resolve(),
        Path(settings.export_storage_dir).resolve(),
    )
    if len(set(storage_paths)) != len(storage_paths):
        issues.append(
            ReleasePreflightIssue(
                "storage.paths_reused",
                "File, import, and export storage must use distinct mounted directories.",
            )
        )
    unsafe_paths = {Path("/").resolve(), Path(".").resolve()}
    if any(path in unsafe_paths for path in storage_paths):
        issues.append(
            ReleasePreflightIssue(
                "storage.path_unsafe",
                "Release storage directories must not resolve to the filesystem root or workdir.",
            )
        )


def _validate_pool_budget(settings: Settings, issues: list[ReleasePreflightIssue]) -> None:
    total_connections = sum(
        getattr(settings, f"database_{role}_pool_size")
        + getattr(settings, f"database_{role}_max_overflow")
        for role in ("api", "outbox", "export")
    )
    if total_connections > 16:
        issues.append(
            ReleasePreflightIssue(
                "database.pool_budget_exceeded",
                "One application instance must not exceed the documented 16-connection budget.",
            )
        )


def _valid_otlp_endpoint(value: str | None, *, suffix: str) -> bool:
    if not value or _contains_placeholder(value):
        return False
    try:
        parsed = urlsplit(value)
    except ValueError:
        return False
    return bool(
        parsed.scheme == "https"
        and parsed.hostname
        and parsed.hostname.lower() not in {"localhost", "127.0.0.1", "::1"}
        and parsed.username is None
        and parsed.password is None
        and not parsed.query
        and not parsed.fragment
        and parsed.path.endswith(suffix)
        and "*" not in value
    )


def _validate_observability(settings: Settings, issues: list[ReleasePreflightIssue]) -> None:
    if settings.log_format != "json":
        issues.append(
            ReleasePreflightIssue(
                "observability.log_format_invalid",
                "LOG_FORMAT must be json for release log aggregation.",
            )
        )
    if not OTEL_NAMESPACE_PATTERN.fullmatch(settings.otel_service_namespace):
        issues.append(
            ReleasePreflightIssue(
                "observability.namespace_invalid",
                "OTEL_SERVICE_NAMESPACE must be a stable low-cardinality name.",
            )
        )
    if not settings.otel_enabled:
        return
    if not _valid_otlp_endpoint(
        settings.otel_exporter_otlp_traces_endpoint,
        suffix="/v1/traces",
    ) or not _valid_otlp_endpoint(
        settings.otel_exporter_otlp_metrics_endpoint,
        suffix="/v1/metrics",
    ):
        issues.append(
            ReleasePreflightIssue(
                "observability.endpoint_invalid",
                "OTLP traces and metrics endpoints must be explicit non-loopback HTTPS URLs.",
            )
        )
    if settings.otel_trace_sample_ratio <= 0:
        issues.append(
            ReleasePreflightIssue(
                "observability.sampling_disabled",
                "OTEL_TRACE_SAMPLE_RATIO must be greater than zero for release.",
            )
        )
    otlp_headers = _secret_value(settings.otel_exporter_otlp_headers)
    if otlp_headers is not None and _contains_placeholder(otlp_headers):
        issues.append(
            ReleasePreflightIssue(
                "observability.headers_placeholder",
                "OTLP authentication headers must be injected without placeholders.",
            )
        )


def validate_release_settings(settings: Settings) -> list[ReleasePreflightIssue]:
    issues: list[ReleasePreflightIssue] = []
    if settings.app_env not in {"staging", "production"}:
        issues.append(
            ReleasePreflightIssue(
                "environment.invalid",
                "APP_ENV must be staging or production for release preflight.",
            )
        )
    if settings.wechat_auth_mode != "official":
        issues.append(
            ReleasePreflightIssue(
                "development_auth.forbidden",
                "WECHAT_AUTH_MODE must be official for release.",
            )
        )
    _validate_database(settings, issues)
    _validate_cors(settings, issues)
    _validate_secrets(settings, issues)
    _validate_wechat(settings, issues)
    _validate_storage(settings, issues)
    _validate_pool_budget(settings, issues)
    _validate_observability(settings, issues)
    return issues


def main() -> int:
    try:
        settings = Settings()
    except Exception:
        payload = {
            "ok": False,
            "issues": [
                {
                    "code": "settings.invalid",
                    "message": (
                        "Environment variables do not satisfy the application Settings contract."
                    ),
                }
            ],
        }
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
        return 1

    issues = validate_release_settings(settings)
    payload = {
        "ok": not issues,
        "environment": settings.app_env,
        "issues": [asdict(issue) for issue in issues],
    }
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if not issues else 1


if __name__ == "__main__":
    raise SystemExit(main())
