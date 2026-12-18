import importlib.util
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from app.models.workspace_persistence import IdempotencyRecord, Plan, Subscription


def load_revision():
    revision_path = (
        Path(__file__).parents[1]
        / "alembic"
        / "versions"
        / "20260806_0002_workspace_persistence.py"
    )
    spec = importlib.util.spec_from_file_location("workspace_persistence_revision", revision_path)
    assert spec is not None and spec.loader is not None
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    return revision


def test_workspace_persistence_models_have_governed_columns_and_constraints() -> None:
    assert set(Plan.__table__.columns.keys()) == {
        "id",
        "code",
        "name",
        "status",
        "trial_days",
        "price_config_json",
        "entitlements_json",
        "created_at",
        "updated_at",
        "version",
        "deleted_at",
    }
    assert {
        "id",
        "tenant_id",
        "plan_id",
        "status",
        "source",
        "starts_at",
        "ends_at",
        "grace_ends_at",
        "source_order_id",
        "entitlement_snapshot_json",
        "created_at",
        "updated_at",
        "version",
        "deleted_at",
    } == set(Subscription.__table__.columns.keys())
    assert {
        "user_id",
        "action",
        "idempotency_key",
        "request_fingerprint",
        "status",
        "response_json",
        "expires_at",
    } <= set(IdempotencyRecord.__table__.columns.keys())

    plan_checks = {constraint.name for constraint in Plan.__table__.constraints}
    subscription_indexes = {index.name for index in Subscription.__table__.indexes}
    idempotency_constraints = {
        constraint.name for constraint in IdempotencyRecord.__table__.constraints
    }
    assert "ck_plans_plan_trial_days_nonnegative" in plan_checks
    assert "uq_subscriptions_tenant_current" in subscription_indexes
    assert "uq_idempotency_records_user_action_key" in idempotency_constraints


def test_workspace_persistence_revision_is_linear_and_seeds_trial_plan() -> None:
    revision = load_revision()

    assert revision.revision == "20260806_0002"
    assert revision.down_revision == "20260804_0001"
    assert str(revision.TRIAL_PLAN_ID) == "1d9e83d6-3b6d-5bc2-b66c-183d83c0a1a7"


@pytest.mark.anyio
async def test_migrated_workspace_schema_enforces_trial_subscription_and_idempotency() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for workspace schema integration checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    now = datetime.now(UTC)
    user_id = uuid4()
    tenant_id = uuid4()
    first_subscription_id = uuid4()
    idempotency_key = uuid4()

    try:
        async with engine.connect() as connection:
            table_names = await connection.run_sync(
                lambda sync_connection: set(inspect(sync_connection).get_table_names())
            )
            assert {"plans", "subscriptions", "idempotency_records"} <= table_names

            trial_plan = (
                await connection.execute(
                    select(Plan.id, Plan.status, Plan.trial_days).where(Plan.code == "TRIAL")
                )
            ).one()
            assert trial_plan.status == "active"
            assert trial_plan.trial_days == 30

            transaction = await connection.begin_nested()
            try:
                await connection.execute(
                    text(
                        """
                        INSERT INTO user_profiles (
                            id, wechat_openid_hash, wechat_openid_ciphertext, status
                        ) VALUES (:id, :openid_hash, :ciphertext, 'active')
                        """
                    ),
                    {
                        "id": user_id,
                        "openid_hash": "9" * 64,
                        "ciphertext": b"encrypted-phase-1i-a-openid",
                    },
                )
                await connection.execute(
                    text(
                        """
                        INSERT INTO tenants (id, name, owner_user_id, status)
                        VALUES (:id, '虚构迁移验收物业', :owner_user_id, 'active')
                        """
                    ),
                    {"id": tenant_id, "owner_user_id": user_id},
                )
                await connection.execute(
                    text(
                        """
                        INSERT INTO subscriptions (
                            id, tenant_id, plan_id, status, source,
                            starts_at, ends_at, entitlement_snapshot_json
                        ) VALUES (
                            :id, :tenant_id, :plan_id, 'trial', 'trial',
                            :starts_at, :ends_at, CAST(:snapshot AS jsonb)
                        )
                        """
                    ),
                    {
                        "id": first_subscription_id,
                        "tenant_id": tenant_id,
                        "plan_id": trial_plan.id,
                        "starts_at": now,
                        "ends_at": now + timedelta(days=30),
                        "snapshot": '{"building.enabled": true}',
                    },
                )

                savepoint = await connection.begin_nested()
                with pytest.raises(IntegrityError):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO subscriptions (
                                id, tenant_id, plan_id, status, source,
                                starts_at, ends_at, entitlement_snapshot_json
                            ) VALUES (
                                :id, :tenant_id, :plan_id, 'active', 'admin',
                                :starts_at, :ends_at, '{}'::jsonb
                            )
                            """
                        ),
                        {
                            "id": uuid4(),
                            "tenant_id": tenant_id,
                            "plan_id": trial_plan.id,
                            "starts_at": now,
                            "ends_at": now + timedelta(days=60),
                        },
                    )
                await savepoint.rollback()

                idempotency_params = {
                    "id": uuid4(),
                    "user_id": user_id,
                    "action": "workspace.initialize",
                    "idempotency_key": idempotency_key,
                    "request_fingerprint": "a" * 64,
                    "expires_at": now + timedelta(days=1),
                }
                await connection.execute(
                    text(
                        """
                        INSERT INTO idempotency_records (
                            id, user_id, action, idempotency_key,
                            request_fingerprint, status, expires_at
                        ) VALUES (
                            :id, :user_id, :action, :idempotency_key,
                            :request_fingerprint, 'processing', :expires_at
                        )
                        """
                    ),
                    idempotency_params,
                )
                savepoint = await connection.begin_nested()
                with pytest.raises(IntegrityError):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO idempotency_records (
                                id, user_id, action, idempotency_key,
                                request_fingerprint, status, expires_at
                            ) VALUES (
                                :id, :user_id, :action, :idempotency_key,
                                :request_fingerprint, 'processing', :expires_at
                            )
                            """
                        ),
                        {**idempotency_params, "id": uuid4()},
                    )
                await savepoint.rollback()
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()
