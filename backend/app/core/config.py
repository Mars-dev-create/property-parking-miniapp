from functools import lru_cache
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "物业管理助手 API"
    app_version: str = "0.7.0"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"
    log_format: Literal["console", "json"] = "console"
    otel_enabled: bool = False
    otel_service_namespace: str = "property-parking"
    otel_exporter_otlp_traces_endpoint: str | None = None
    otel_exporter_otlp_metrics_endpoint: str | None = None
    otel_exporter_otlp_headers: SecretStr | None = None
    otel_exporter_otlp_timeout_seconds: float = 5.0
    otel_trace_sample_ratio: float = 0.1
    otel_metric_export_interval_seconds: int = 60
    database_url: SecretStr | None = None
    database_echo: bool = False
    database_connect_timeout_seconds: float = 5.0
    database_lock_timeout_ms: int = 2_000
    database_idle_transaction_timeout_ms: int = 15_000
    database_api_pool_size: int = 6
    database_api_max_overflow: int = 6
    database_api_pool_timeout_seconds: float = 5.0
    database_api_statement_timeout_ms: int = 3_000
    database_outbox_pool_size: int = 2
    database_outbox_max_overflow: int = 0
    database_outbox_pool_timeout_seconds: float = 5.0
    database_outbox_statement_timeout_ms: int = 10_000
    database_export_pool_size: int = 2
    database_export_max_overflow: int = 0
    database_export_pool_timeout_seconds: float = 5.0
    database_export_statement_timeout_ms: int = 300_000
    database_statistics_pool_size: int = 2
    database_statistics_max_overflow: int = 0
    database_statistics_pool_timeout_seconds: float = 5.0
    database_statistics_statement_timeout_ms: int = 120_000
    operator_health_token: SecretStr | None = None
    cors_allowed_origins: tuple[str, ...] = ()
    wechat_app_id: str | None = None
    wechat_app_secret: SecretStr | None = None
    wechat_code2session_url: str = "https://api.weixin.qq.com/sns/jscode2session"
    wechat_request_timeout_seconds: float = 5.0
    wechat_auth_mode: Literal["official", "development_persona", "test_mock"] = "official"
    wechat_content_security_enabled: bool = False
    wechat_content_security_scene: int = 2
    # 图片审核默认走微信异步 mediaCheckAsync；sync 仅作为小图/测试回退。
    wechat_content_security_image_mode: Literal["sync", "async"] = "async"
    # 微信消息推送（mediaCheckAsync 回调）Token；发布环境异步模式必填。
    wechat_message_push_token: SecretStr | None = None
    # 可选：配置后回调按 AES 加密模式处理（EncodingAESKey 固定 43 字符）。
    wechat_message_push_encoding_aes_key: SecretStr | None = None
    # 第一阶段关闭 VIP 门禁：所有已授权角色可使用全部功能；第二阶段恢复为 true。
    vip_enforcement_enabled: bool = True
    # 汇付天下会员支付。未启用时会员页仍保持只读展示。
    huifu_enabled: bool = False
    huifu_environment: Literal["production", "test"] = "production"
    huifu_merchant_mode: Literal["direct", "isv"] = "direct"
    huifu_sys_id: str | None = None
    huifu_id: str | None = None
    huifu_product_id: str | None = None
    huifu_private_key: SecretStr | None = None
    huifu_public_key: SecretStr | None = None
    huifu_notify_url: str | None = None
    huifu_api_base_url: str = "https://api.huifu.com"
    huifu_request_timeout_seconds: float = 15.0
    huifu_order_ttl_minutes: int = 10
    # 仅用于文档核对，不参与路由拼接。
    wechat_media_check_callback_path: str = "/api/v1/chat/wechat/media-check"
    # 微信服务器拉取图片需要绝对地址；发布环境异步模式必须是 HTTPS 源。
    public_api_base_url: str | None = None
    rate_limit_hash_key: SecretStr | None = None
    rate_limit_login_max: int = 10
    rate_limit_refresh_max: int = 30
    rate_limit_refresh_token_max: int = 6
    rate_limit_invitation_max: int = 20
    rate_limit_upload_max: int = 20
    identity_hash_key: SecretStr | None = None
    identity_encryption_key: SecretStr | None = None
    session_token_hash_key: SecretStr | None = None
    invitation_code_key: SecretStr | None = None
    subject_data_key: SecretStr | None = None
    vehicle_data_key: SecretStr | None = None
    file_storage_dir: str = ".data/files"
    data_import_storage_dir: str = ".data/import-workbooks"
    export_storage_dir: str = ".data/exports"
    export_batch_size: int = 1
    export_max_attempts: int = 3
    export_retry_base_seconds: int = 5
    export_retry_max_seconds: int = 300
    export_lock_timeout_seconds: int = 300
    export_fetch_batch_size: int = 1_000
    export_max_rows: int = 1_000_000
    export_max_size_bytes: int = 512 * 1024 * 1024
    export_tenant_queue_limit: int = 10
    export_poll_interval_seconds: float = 1.0
    export_retention_hours: int = 24
    export_download_token_minutes: int = 5
    outbox_batch_size: int = 20
    outbox_max_attempts: int = 5
    outbox_retry_base_seconds: int = 5
    outbox_retry_max_seconds: int = 300
    outbox_lock_timeout_seconds: int = 60
    outbox_poll_interval_seconds: float = 1.0
    outbox_heartbeat_stale_seconds: int = 30
    statistics_batch_size: int = 20
    statistics_max_attempts: int = 5
    statistics_retry_base_seconds: int = 5
    statistics_retry_max_seconds: int = 300
    statistics_lock_timeout_seconds: int = 60
    statistics_poll_interval_seconds: float = 1.0
    statistics_midnight_batch_size: int = 100
    statistics_freshness_seconds: int = 5

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @model_validator(mode="before")
    @classmethod
    def _enable_content_security_for_release_environments(cls, values: Any) -> Any:
        # 发布环境默认开启内容安全，缺少该配置时也不允许以关闭状态上线。
        if not isinstance(values, dict):
            return values
        if (
            values.get("app_env") in {"staging", "production"}
            and "wechat_content_security_enabled" not in values
        ):
            return {**values, "wechat_content_security_enabled": True}
        return values

    @model_validator(mode="after")
    def validate_wechat_auth_mode(self) -> "Settings":
        if not 1 <= self.wechat_content_security_scene <= 4:
            raise ValueError("WECHAT_CONTENT_SECURITY_SCENE must be between 1 and 4")
        if self.app_env in {"staging", "production"} and not self.wechat_content_security_enabled:
            raise ValueError(
                "WECHAT_CONTENT_SECURITY_ENABLED must be true in staging and production"
            )
        if self.wechat_message_push_encoding_aes_key is not None:
            encoding_key = self.wechat_message_push_encoding_aes_key.get_secret_value().strip()
            if encoding_key and len(encoding_key) != 43:
                raise ValueError(
                    "WECHAT_MESSAGE_PUSH_ENCODING_AES_KEY must contain exactly 43 characters"
                )
        if self.huifu_enabled:
            missing = [
                name
                for name in (
                    "huifu_sys_id",
                    "huifu_id",
                    "huifu_product_id",
                    "huifu_private_key",
                    "huifu_public_key",
                    "huifu_notify_url",
                )
                if not getattr(self, name)
            ]
            if missing:
                raise ValueError(
                    "HUIFU_ENABLED requires " + ", ".join(name.upper() for name in missing)
                )
            notify_url = (self.huifu_notify_url or "").strip()
            if not notify_url.startswith("https://"):
                raise ValueError("HUIFU_NOTIFY_URL must use HTTPS")
            if self.huifu_order_ttl_minutes < 1 or self.huifu_order_ttl_minutes > 60:
                raise ValueError("HUIFU_ORDER_TTL_MINUTES must be between 1 and 60")
        if self.wechat_auth_mode == "development_persona" and self.app_env != "development":
            raise ValueError(
                "WECHAT_AUTH_MODE=development_persona is only allowed when APP_ENV is development"
            )
        if self.wechat_auth_mode == "test_mock":
            if self.app_env != "test":
                raise ValueError("WECHAT_AUTH_MODE=test_mock is only allowed when APP_ENV is test")
            endpoint = urlsplit(self.wechat_code2session_url.strip())
            if (
                endpoint.scheme != "https"
                or not endpoint.hostname
                or endpoint.hostname.lower() == "api.weixin.qq.com"
                or endpoint.hostname.lower() in {"localhost", "127.0.0.1", "::1"}
                or endpoint.username is not None
                or endpoint.password is not None
                or endpoint.query
                or endpoint.fragment
            ):
                raise ValueError("test mock WeChat endpoint must be a non-official HTTPS URL")
            if self.wechat_app_id is None or self.wechat_app_secret is None:
                raise ValueError(
                    "WECHAT_APP_ID and WECHAT_APP_SECRET are required for test mock auth"
                )
        if self.app_env == "test" and self.wechat_auth_mode != "test_mock":
            raise ValueError("APP_ENV=test requires WECHAT_AUTH_MODE=test_mock")
        if self.app_env in {"staging", "production"} and self.wechat_auth_mode != "official":
            raise ValueError("staging and production require WECHAT_AUTH_MODE=official")
        if self.operator_health_token is not None:
            if len(self.operator_health_token.get_secret_value()) < 32:
                raise ValueError("OPERATOR_HEALTH_TOKEN must contain at least 32 characters")
        elif self.app_env in {"staging", "production"}:
            raise ValueError("OPERATOR_HEALTH_TOKEN is required in staging and production")
        if not 0 <= self.otel_trace_sample_ratio <= 1:
            raise ValueError("OTEL_TRACE_SAMPLE_RATIO must be between 0 and 1")
        if not 0.1 <= self.otel_exporter_otlp_timeout_seconds <= 30:
            raise ValueError("OTEL_EXPORTER_OTLP_TIMEOUT_SECONDS must be between 0.1 and 30")
        if not 10 <= self.otel_metric_export_interval_seconds <= 300:
            raise ValueError("OTEL_METRIC_EXPORT_INTERVAL_SECONDS must be between 10 and 300")
        if not 0.1 <= self.database_connect_timeout_seconds <= 30:
            raise ValueError("DATABASE_CONNECT_TIMEOUT_SECONDS must be between 0.1 and 30")
        if not 100 <= self.database_lock_timeout_ms <= 30_000:
            raise ValueError("DATABASE_LOCK_TIMEOUT_MS must be between 100 and 30000")
        if not 1_000 <= self.database_idle_transaction_timeout_ms <= 120_000:
            raise ValueError("DATABASE_IDLE_TRANSACTION_TIMEOUT_MS must be between 1000 and 120000")
        for role in ("api", "outbox", "export", "statistics"):
            pool_size = getattr(self, f"database_{role}_pool_size")
            max_overflow = getattr(self, f"database_{role}_max_overflow")
            pool_timeout = getattr(self, f"database_{role}_pool_timeout_seconds")
            statement_timeout = getattr(self, f"database_{role}_statement_timeout_ms")
            if not 1 <= pool_size <= 20:
                raise ValueError(f"DATABASE_{role.upper()}_POOL_SIZE must be between 1 and 20")
            if not 0 <= max_overflow <= 20:
                raise ValueError(f"DATABASE_{role.upper()}_MAX_OVERFLOW must be between 0 and 20")
            if not 0.1 <= pool_timeout <= 30:
                raise ValueError(
                    f"DATABASE_{role.upper()}_POOL_TIMEOUT_SECONDS must be between 0.1 and 30"
                )
            if not 500 <= statement_timeout <= 600_000:
                raise ValueError(
                    f"DATABASE_{role.upper()}_STATEMENT_TIMEOUT_MS must be between 500 and 600000"
                )
        if not 1 <= self.outbox_batch_size <= 100:
            raise ValueError("OUTBOX_BATCH_SIZE must be between 1 and 100")
        if not 1 <= self.outbox_max_attempts <= 20:
            raise ValueError("OUTBOX_MAX_ATTEMPTS must be between 1 and 20")
        if self.outbox_retry_base_seconds < 1:
            raise ValueError("OUTBOX_RETRY_BASE_SECONDS must be positive")
        if self.outbox_retry_max_seconds < self.outbox_retry_base_seconds:
            raise ValueError("OUTBOX_RETRY_MAX_SECONDS must not be below the base delay")
        if self.outbox_lock_timeout_seconds < 10:
            raise ValueError("OUTBOX_LOCK_TIMEOUT_SECONDS must be at least 10")
        if self.outbox_poll_interval_seconds <= 0:
            raise ValueError("OUTBOX_POLL_INTERVAL_SECONDS must be positive")
        if self.outbox_heartbeat_stale_seconds < 10:
            raise ValueError("OUTBOX_HEARTBEAT_STALE_SECONDS must be at least 10")
        if not 1 <= self.statistics_batch_size <= 100:
            raise ValueError("STATISTICS_BATCH_SIZE must be between 1 and 100")
        if not 1 <= self.statistics_max_attempts <= 20:
            raise ValueError("STATISTICS_MAX_ATTEMPTS must be between 1 and 20")
        if self.statistics_retry_base_seconds < 1:
            raise ValueError("STATISTICS_RETRY_BASE_SECONDS must be positive")
        if self.statistics_retry_max_seconds < self.statistics_retry_base_seconds:
            raise ValueError("STATISTICS_RETRY_MAX_SECONDS must not be below the base delay")
        if self.statistics_lock_timeout_seconds < 10:
            raise ValueError("STATISTICS_LOCK_TIMEOUT_SECONDS must be at least 10")
        if self.statistics_poll_interval_seconds <= 0:
            raise ValueError("STATISTICS_POLL_INTERVAL_SECONDS must be positive")
        if not 1 <= self.statistics_midnight_batch_size <= 500:
            raise ValueError("STATISTICS_MIDNIGHT_BATCH_SIZE must be between 1 and 500")
        if not 1 <= self.statistics_freshness_seconds <= 30:
            raise ValueError("STATISTICS_FRESHNESS_SECONDS must be between 1 and 30")
        if self.export_batch_size != 1:
            raise ValueError("EXPORT_BATCH_SIZE must be 1")
        if not 1 <= self.export_max_attempts <= 3:
            raise ValueError("EXPORT_MAX_ATTEMPTS must be between 1 and 3")
        if self.export_retry_base_seconds < 1:
            raise ValueError("EXPORT_RETRY_BASE_SECONDS must be positive")
        if self.export_retry_max_seconds < self.export_retry_base_seconds:
            raise ValueError("EXPORT_RETRY_MAX_SECONDS must not be below the base delay")
        if self.export_lock_timeout_seconds < 30:
            raise ValueError("EXPORT_LOCK_TIMEOUT_SECONDS must be at least 30")
        if not 100 <= self.export_fetch_batch_size <= 10_000:
            raise ValueError("EXPORT_FETCH_BATCH_SIZE must be between 100 and 10000")
        if not 1 <= self.export_max_rows <= 1_000_000:
            raise ValueError("EXPORT_MAX_ROWS must be between 1 and 1000000")
        if not 1 <= self.export_max_size_bytes <= 512 * 1024 * 1024:
            raise ValueError("EXPORT_MAX_SIZE_BYTES must be between 1 and 536870912")
        if not 1 <= self.export_tenant_queue_limit <= 10:
            raise ValueError("EXPORT_TENANT_QUEUE_LIMIT must be between 1 and 10")
        if self.export_poll_interval_seconds <= 0:
            raise ValueError("EXPORT_POLL_INTERVAL_SECONDS must be positive")
        if not 1 <= self.export_retention_hours <= 168:
            raise ValueError("EXPORT_RETENTION_HOURS must be between 1 and 168")
        if not 1 <= self.export_download_token_minutes <= 30:
            raise ValueError("EXPORT_DOWNLOAD_TOKEN_MINUTES must be between 1 and 30")
        # 释放门禁放在既有校验之后，保证原有配置错误仍然优先暴露。
        if (
            self.app_env in {"staging", "production"}
            and self.wechat_content_security_image_mode == "async"
        ):
            push_token = self.wechat_message_push_token
            if push_token is None or not push_token.get_secret_value().strip():
                raise ValueError(
                    "WECHAT_MESSAGE_PUSH_TOKEN is required for async image moderation "
                    "in staging and production"
                )
            base_url = (self.public_api_base_url or "").strip().rstrip("/")
            endpoint = urlsplit(base_url)
            if (
                endpoint.scheme != "https"
                or not endpoint.hostname
                or endpoint.query
                or endpoint.fragment
                or endpoint.path not in {"", "/"}
            ):
                raise ValueError(
                    "PUBLIC_API_BASE_URL must be an HTTPS origin for async image moderation "
                    "in staging and production"
                )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
