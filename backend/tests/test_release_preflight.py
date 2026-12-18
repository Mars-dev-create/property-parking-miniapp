import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from pydantic import SecretStr

import app.release_preflight as release_preflight
from app.core.config import Settings
from app.release_preflight import validate_release_settings


def release_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "app_env": "production",
        "database_url": SecretStr(
            "postgresql+asyncpg://property_app:release-password@postgres:5432/property_parking"
        ),
        "database_echo": False,
        "log_format": "json",
        "otel_enabled": True,
        "otel_service_namespace": "property-parking",
        "otel_exporter_otlp_traces_endpoint": "https://otel.example.test/v1/traces",
        "otel_exporter_otlp_metrics_endpoint": "https://otel.example.test/v1/metrics",
        "otel_exporter_otlp_headers": SecretStr("Authorization=release-observability-token"),
        "cors_allowed_origins": ("https://wuye.example.test",),
        "operator_health_token": SecretStr("operator-health-token-32-bytes-minimum"),
        "wechat_app_id": "wx0123456789abcdef",
        "wechat_app_secret": SecretStr("wechat-app-secret-32-bytes-minimum"),
        "wechat_auth_mode": "official",
        "wechat_message_push_token": SecretStr("wechat-message-push-token-minimum"),
        "public_api_base_url": "https://api.wuye.example.test",
        "rate_limit_hash_key": SecretStr("rate-limit-hash-key-32-bytes-minimum"),
        "identity_hash_key": SecretStr("identity-hash-key-32-bytes-minimum"),
        "identity_encryption_key": SecretStr("identity-encryption-key-32-bytes-min"),
        "session_token_hash_key": SecretStr("session-token-hash-key-32-bytes-min"),
        "invitation_code_key": SecretStr("invitation-code-key-32-bytes-minimum"),
        "subject_data_key": SecretStr("subject-data-key-32-bytes-minimum"),
        "vehicle_data_key": SecretStr("vehicle-data-key-32-bytes-minimum"),
        "file_storage_dir": "/app/.data/files",
        "data_import_storage_dir": "/app/.data/import-workbooks",
        "export_storage_dir": "/app/.data/exports",
    }
    values.update(overrides)
    return Settings(**values)


def issue_codes(settings: Settings) -> set[str]:
    return {issue.code for issue in validate_release_settings(settings)}


def test_release_preflight_accepts_complete_production_settings() -> None:
    assert validate_release_settings(release_settings()) == []


def test_release_preflight_accepts_json_logs_without_otel() -> None:
    assert (
        validate_release_settings(
            release_settings(
                otel_enabled=False,
                otel_exporter_otlp_traces_endpoint=None,
                otel_exporter_otlp_metrics_endpoint=None,
                otel_exporter_otlp_headers=SecretStr("Authorization=placeholder-token"),
                otel_trace_sample_ratio=0,
            )
        )
        == []
    )


def test_release_preflight_rejects_unsafe_origins_and_loopback_database() -> None:
    codes = issue_codes(
        release_settings(
            database_url=SecretStr(
                "postgresql+asyncpg://property_app:release-password@127.0.0.1:5432/property"
            ),
            cors_allowed_origins=("http://localhost:4174", "https://*.example.test"),
        )
    )
    assert "database.loopback_forbidden" in codes
    assert "cors.invalid_origin" in codes


def test_release_preflight_rejects_missing_reused_or_placeholder_secrets() -> None:
    settings = release_settings(
        rate_limit_hash_key=SecretStr("placeholder-key-material-at-least-32-bytes"),
    )
    assert "secrets.placeholder" in issue_codes(settings)

    shared = SecretStr("shared-release-key-material-32-bytes-minimum")
    settings = release_settings(identity_hash_key=shared, identity_encryption_key=shared)
    assert "secrets.reused" in issue_codes(settings)

    settings = release_settings(vehicle_data_key=None)
    assert "secrets.required_or_weak" in issue_codes(settings)


def test_release_preflight_rejects_invalid_wechat_and_storage_contracts() -> None:
    codes = issue_codes(
        release_settings(
            wechat_app_id="not-a-mini-program-app-id",
            wechat_app_secret=SecretStr("short"),
            wechat_code2session_url="https://example.test/code2session",
            data_import_storage_dir="/app/.data/files",
        )
    )
    assert {
        "wechat.app_id_invalid",
        "wechat.app_secret_invalid",
        "wechat.endpoint_invalid",
        "storage.paths_reused",
    }.issubset(codes)


def test_release_preflight_rejects_development_and_oversized_pool_budget() -> None:
    settings = release_settings(
        app_env="development",
        wechat_auth_mode="development_persona",
        database_api_pool_size=10,
        database_api_max_overflow=10,
    )
    assert {
        "environment.invalid",
        "development_auth.forbidden",
        "database.pool_budget_exceeded",
    }.issubset(issue_codes(settings))


def test_release_preflight_requires_secure_observability_contract() -> None:
    codes = issue_codes(
        release_settings(
            log_format="console",
            otel_enabled=True,
            otel_service_namespace="INVALID_NAMESPACE",
            otel_exporter_otlp_traces_endpoint="http://127.0.0.1:4318/v1/traces",
            otel_exporter_otlp_metrics_endpoint="https://otel.example.test/not-metrics",
            otel_trace_sample_ratio=0,
            otel_exporter_otlp_headers=SecretStr("Authorization=placeholder-token"),
        )
    )
    assert {
        "observability.log_format_invalid",
        "observability.namespace_invalid",
        "observability.endpoint_invalid",
        "observability.sampling_disabled",
        "observability.headers_placeholder",
    }.issubset(codes)


def test_release_preflight_cli_never_outputs_secret_values(monkeypatch, capsys) -> None:
    settings = release_settings(cors_allowed_origins=("http://localhost:4174",))
    secret_values = [
        getattr(settings, field_name).get_secret_value()
        for field_name, _ in release_preflight.REQUIRED_SECRET_FIELDS
    ]
    secret_values.append(settings.wechat_app_secret.get_secret_value())
    secret_values.append(settings.database_url.get_secret_value())
    secret_values.append(settings.otel_exporter_otlp_headers.get_secret_value())
    monkeypatch.setattr(release_preflight, "Settings", lambda: settings)

    assert release_preflight.main() == 1
    output = capsys.readouterr().out
    payload = json.loads(output)
    assert payload["ok"] is False
    assert {item["code"] for item in payload["issues"]} == {"cors.invalid_origin"}
    assert all(secret not in output for secret in secret_values)


def test_self_hosted_release_template_covers_compose_and_security_contract() -> None:
    deploy_dir = Path(__file__).resolve().parents[2] / "deploy" / "self-hosted"
    template = (deploy_dir / ".env.example").read_text(encoding="utf-8")
    required_names = {
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "APP_ENV",
        "APP_VERSION",
        "LOG_FORMAT",
        "OTEL_ENABLED",
        "OTEL_SERVICE_NAMESPACE",
        "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT",
        "OTEL_EXPORTER_OTLP_METRICS_ENDPOINT",
        "OTEL_EXPORTER_OTLP_HEADERS",
        "DATABASE_URL",
        "CORS_ALLOWED_ORIGINS",
        "WECHAT_APP_ID",
        "WECHAT_APP_SECRET",
        *(setting_name for _, setting_name in release_preflight.REQUIRED_SECRET_FIELDS),
        "FILE_STORAGE_DIR",
        "DATA_IMPORT_STORAGE_DIR",
        "EXPORT_STORAGE_DIR",
    }
    configured_names = {
        line.split("=", 1)[0]
        for line in template.splitlines()
        if line and not line.startswith("#") and "=" in line
    }
    assert required_names.issubset(configured_names)
    assert "APP_ENV=production" in template
    assert "LOG_FORMAT=json" in template
    assert "OTEL_ENABLED=false" in template
    assert os.access(deploy_dir / "preflight.sh", os.X_OK)


def assert_preflight_checks_env_file(
    *,
    deploy_dir: Path,
    tmp_path: Path,
    env_file: Path,
    canonical_env: Path,
) -> None:
    if os.name == "nt":
        sh_path = shutil.which("sh")
        shell = str(Path(sh_path).with_name("bash.exe")) if sh_path else None
    else:
        shell = shutil.which("bash")
    assert shell is not None, "发布 preflight 测试需要 Bash 运行时"

    def bash_path(path: Path) -> str:
        value = str(path)
        if os.name == "nt" and len(value) >= 2 and value[1] == ":":
            return f"/{value[0].lower()}{value[2:].replace(chr(92), '/')}"
        return value

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    mode_check = subprocess.run(
        [shell, "-c", 'stat -L -f "%Lp" "$1"', "stat-mode", str(canonical_env)],
        check=False,
        capture_output=True,
        text=True,
    )
    stat_mode = mode_check.stdout.strip() if mode_check.returncode == 0 else ""
    bash_env: Path | None = None
    if stat_mode != "600":
        bash_env = fake_bin / "preflight-test-env.sh"
        bash_env.write_text(
            "stat() { printf '%s\\n' \"${FAKE_STAT_MODE:-600}\"; }\ndocker() { return 0; }\n",
            encoding="utf-8",
        )
    else:
        fake_docker = fake_bin / "docker"
        fake_docker.write_text("#!/usr/bin/env sh\nexit 0\n", encoding="utf-8")
        fake_docker.chmod(0o755)
    environment = {
        **os.environ,
        "PATH": f"{bash_path(fake_bin)}:{os.environ['PATH']}",
        "PROPERTY_APP_ENV_FILE": str(env_file),
        "FAKE_STAT_MODE": "600",
    }
    if bash_env:
        environment["BASH_ENV"] = bash_path(bash_env)

    accepted = subprocess.run(
        [shell, str(deploy_dir / "preflight.sh")],
        check=False,
        capture_output=True,
        text=True,
        env=environment,
    )
    assert accepted.returncode == 0
    assert "PASS release configuration preflight" in accepted.stdout

    canonical_env.chmod(0o640)
    environment["FAKE_STAT_MODE"] = "640"
    rejected = subprocess.run(
        [shell, str(deploy_dir / "preflight.sh")],
        check=False,
        capture_output=True,
        text=True,
        env=environment,
    )
    assert rejected.returncode == 1
    assert "permissions must be 600" in rejected.stderr


def test_preflight_honors_explicit_env_path(tmp_path: Path) -> None:
    deploy_dir = Path(__file__).resolve().parents[2] / "deploy" / "self-hosted"
    canonical_env = tmp_path / "canonical.env"
    canonical_env.write_text("APP_ENV=production\n", encoding="utf-8")
    canonical_env.chmod(0o600)

    assert_preflight_checks_env_file(
        deploy_dir=deploy_dir,
        tmp_path=tmp_path,
        env_file=canonical_env,
        canonical_env=canonical_env,
    )


def test_preflight_follows_release_env_symlink(tmp_path: Path) -> None:
    deploy_dir = Path(__file__).resolve().parents[2] / "deploy" / "self-hosted"
    canonical_env = tmp_path / "canonical.env"
    canonical_env.write_text("APP_ENV=production\n", encoding="utf-8")
    canonical_env.chmod(0o600)
    release_env = tmp_path / "release.env"
    try:
        release_env.symlink_to(canonical_env)
    except OSError as error:
        if os.name == "nt" and error.winerror == 1314:
            pytest.skip("当前 Windows 账户未获创建符号链接权限")
        raise

    assert_preflight_checks_env_file(
        deploy_dir=deploy_dir,
        tmp_path=tmp_path,
        env_file=release_env,
        canonical_env=canonical_env,
    )
