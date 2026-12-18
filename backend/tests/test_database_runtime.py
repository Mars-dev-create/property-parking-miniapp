import os
from uuid import UUID

import pytest
from pydantic import SecretStr
from sqlalchemy import String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.config import Settings
from app.core.operational_metrics import record_operational_metric
from app.infrastructure.database import (
    DatabaseConfigurationError,
    DatabaseRole,
    DatabaseRuntime,
)
from app.models.base import (
    Base,
    CommunityScopedMixin,
    SoftDeleteMixin,
    TenantScopedMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    VersionedMixin,
)


class GovernedExample(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    CommunityScopedMixin,
    TimestampMixin,
    VersionedMixin,
    SoftDeleteMixin,
    Base,
):
    __tablename__ = "test_governed_examples"

    name: Mapped[str] = mapped_column(String(100), nullable=False)


def test_database_runtime_requires_explicit_url() -> None:
    runtime = DatabaseRuntime(Settings(database_url=None))

    with pytest.raises(DatabaseConfigurationError):
        runtime.require_url()


@pytest.mark.anyio
async def test_engine_hides_password_and_can_be_disposed_without_connecting() -> None:
    runtime = DatabaseRuntime(
        Settings(
            database_url=SecretStr(
                "postgresql+asyncpg://test_user:not-a-real-password@127.0.0.1/test_db"
            )
        )
    )

    rendered_url = runtime.engine.url.render_as_string(hide_password=True)
    assert "not-a-real-password" not in rendered_url
    assert "***" in rendered_url

    await runtime.dispose()


@pytest.mark.parametrize(
    ("role", "pool_size", "max_overflow", "statement_timeout_ms"),
    [
        ("api", 6, 6, 3_000),
        ("outbox", 2, 0, 10_000),
        ("export", 2, 0, 300_000),
        ("statistics", 2, 0, 120_000),
    ],
)
def test_database_roles_apply_independent_pool_and_server_budgets(
    monkeypatch: pytest.MonkeyPatch,
    role: DatabaseRole,
    pool_size: int,
    max_overflow: int,
    statement_timeout_ms: int,
) -> None:
    captured: dict[str, object] = {}
    fake_engine = object()

    def fake_create_async_engine(url: str, **kwargs: object) -> object:
        captured["url"] = url
        captured.update(kwargs)
        return fake_engine

    monkeypatch.setattr(
        "app.infrastructure.database.create_async_engine",
        fake_create_async_engine,
    )
    runtime = DatabaseRuntime(
        Settings(
            database_url=SecretStr(
                "postgresql+asyncpg://test_user:not-a-real-password@127.0.0.1/test_db"
            )
        ),
        role=role,
    )

    assert runtime.engine is fake_engine
    assert captured["pool_size"] == pool_size
    assert captured["max_overflow"] == max_overflow
    assert captured["pool_timeout"] == 5.0
    assert captured["connect_args"] == {
        "timeout": 5.0,
        "server_settings": {
            "application_name": f"property-parking:{role}",
            "statement_timeout": str(statement_timeout_ms),
            "lock_timeout": "2000",
            "idle_in_transaction_session_timeout": "15000",
        },
    }


def test_database_budget_rejects_unbounded_role_configuration() -> None:
    with pytest.raises(ValueError, match="DATABASE_API_POOL_SIZE"):
        Settings(database_api_pool_size=21)


def test_production_requires_operator_health_token() -> None:
    with pytest.raises(ValueError, match="OPERATOR_HEALTH_TOKEN"):
        Settings(_env_file=None, app_env="production")


def test_operational_metrics_reject_identifier_cardinality() -> None:
    with pytest.raises(ValueError, match="low-cardinality"):
        record_operational_metric(
            name="export_generation",
            outcome="failed",
            reason="tenant:5c6cbf4e-2d44-4d96-9a9f-d6be86dc2d98",
        )


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("role", "statement_timeout_seconds"),
    [
        ("api", 3),
        ("outbox", 10),
        ("export", 300),
        ("statistics", 120),
    ],
)
async def test_database_role_server_settings_are_applied_on_real_connections(
    role: DatabaseRole,
    statement_timeout_seconds: int,
) -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for database runtime integration")
    runtime = DatabaseRuntime(
        Settings(database_url=SecretStr(database_url)),
        role=role,
    )
    try:
        async with runtime.engine.connect() as connection:
            row = (
                await connection.execute(
                    text(
                        """
                        SELECT
                            current_setting('application_name'),
                            EXTRACT(EPOCH FROM current_setting('statement_timeout')::interval),
                            EXTRACT(EPOCH FROM current_setting('lock_timeout')::interval),
                            EXTRACT(
                                EPOCH FROM
                                current_setting('idle_in_transaction_session_timeout')::interval
                            )
                        """
                    )
                )
            ).one()
        assert row[0] == f"property-parking:{role}"
        assert int(row[1]) == statement_timeout_seconds
        assert int(row[2]) == 2
        assert int(row[3]) == 15
    finally:
        await runtime.dispose()


def test_governed_model_contains_required_scope_and_lifecycle_columns() -> None:
    columns = GovernedExample.__table__.columns

    assert {
        "id",
        "tenant_id",
        "community_id",
        "created_at",
        "updated_at",
        "version",
        "deleted_at",
        "name",
    } == set(columns.keys())
    assert columns["id"].type.python_type is UUID
    assert columns["tenant_id"].nullable is False
    assert columns["community_id"].nullable is False
    assert columns["deleted_at"].nullable is True
