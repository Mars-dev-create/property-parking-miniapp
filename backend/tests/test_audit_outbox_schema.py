import importlib.util
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from app.models.audit_outbox import AuditLog, OutboxEvent
from app.models.workspace_persistence import IdempotencyRecord

SECURITY_CLEANER_ROLE_ID = UUID("ef439689-460c-5374-afe9-9e1fecba8ba2")


def load_revision():
    revision_path = (
        Path(__file__).parents[1] / "alembic" / "versions" / "20260806_0004_audit_outbox.py"
    )
    spec = importlib.util.spec_from_file_location("audit_outbox_revision", revision_path)
    assert spec is not None and spec.loader is not None
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    return revision


def test_audit_outbox_models_have_governed_columns_and_constraints() -> None:
    assert set(AuditLog.__table__.columns.keys()) == {
        "id",
        "tenant_id",
        "community_id",
        "request_id",
        "trace_id",
        "actor_user_id",
        "actor_member_id",
        "action",
        "resource_type",
        "resource_id",
        "before_json",
        "after_json",
        "reason",
        "ip_hash",
        "device_hash",
        "created_at",
    }
    assert {
        "id",
        "tenant_id",
        "community_id",
        "aggregate_type",
        "aggregate_id",
        "event_type",
        "schema_version",
        "payload_json",
        "headers_json",
        "dedup_key",
        "status",
        "attempt_count",
        "available_at",
        "locked_at",
        "locked_by",
        "published_at",
        "last_error_code",
        "last_error_summary",
        "created_at",
        "updated_at",
        "version",
    } == set(OutboxEvent.__table__.columns.keys())

    audit_constraints = {constraint.name for constraint in AuditLog.__table__.constraints}
    outbox_constraints = {constraint.name for constraint in OutboxEvent.__table__.constraints}
    idempotency_constraints = {
        constraint.name for constraint in IdempotencyRecord.__table__.constraints
    }
    outbox_indexes = {index.name for index in OutboxEvent.__table__.indexes}

    assert {
        "ck_audit_logs_audit_log_action",
        "ck_audit_logs_audit_log_snapshots",
        "fk_audit_logs_scope_communities",
    } <= audit_constraints
    assert {
        "uq_outbox_events_tenant_type_dedup",
        "ck_outbox_events_outbox_event_status",
        "ck_outbox_events_outbox_event_lock",
        "ck_outbox_events_outbox_event_publication",
        "ck_outbox_events_outbox_event_error_detail",
    } <= outbox_constraints
    assert {
        "ck_idempotency_records_idempotency_record_request_fingerprint",
        "ck_idempotency_records_idempotency_record_expiry",
        "ck_idempotency_records_idempotency_record_resource_reference",
    } <= idempotency_constraints
    assert "ix_outbox_events_dispatchable" in outbox_indexes


def test_audit_outbox_revision_is_linear() -> None:
    revision = load_revision()
    assert revision.revision == "20260806_0004"
    assert revision.down_revision == "20260806_0003"


@pytest.mark.anyio
async def test_migrated_audit_outbox_schema_enforces_governance_constraints() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for audit/outbox schema checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    now = datetime.now(UTC)
    actor_id = uuid4()
    tenant_id = uuid4()
    second_tenant_id = uuid4()
    community_id = uuid4()
    second_community_id = uuid4()
    group_id = uuid4()
    member_id = uuid4()
    resource_id = uuid4()
    audit_id = uuid4()
    event_id = uuid4()
    idempotency_key = uuid4()

    try:
        async with engine.connect() as connection:
            table_names = await connection.run_sync(
                lambda sync_connection: set(inspect(sync_connection).get_table_names())
            )
            assert {"audit_logs", "outbox_events", "idempotency_records"} <= table_names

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
                        "id": actor_id,
                        "openid_hash": "7" * 64,
                        "ciphertext": b"encrypted-phase-1k-a-openid",
                    },
                )
                for current_tenant_id, name in (
                    (tenant_id, "虚构审计验收物业"),
                    (second_tenant_id, "虚构跨租户审计物业"),
                ):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO tenants (id, name, owner_user_id, status)
                            VALUES (:id, :name, :owner_user_id, 'active')
                            """
                        ),
                        {
                            "id": current_tenant_id,
                            "name": name,
                            "owner_user_id": actor_id,
                        },
                    )
                for current_community_id, current_tenant_id, name in (
                    (community_id, tenant_id, "虚构审计验收小区"),
                    (second_community_id, second_tenant_id, "虚构跨租户小区"),
                ):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO communities (id, tenant_id, name, status)
                            VALUES (:id, :tenant_id, :name, 'active')
                            """
                        ),
                        {
                            "id": current_community_id,
                            "tenant_id": current_tenant_id,
                            "name": name,
                        },
                    )
                await connection.execute(
                    text(
                        """
                        INSERT INTO groups (id, tenant_id, primary_community_id, name, status)
                        VALUES (:id, :tenant_id, :community_id, '虚构审计验收群组', 'active')
                        """
                    ),
                    {
                        "id": group_id,
                        "tenant_id": tenant_id,
                        "community_id": community_id,
                    },
                )
                await connection.execute(
                    text(
                        """
                        INSERT INTO group_members (
                            id, tenant_id, group_id, user_id, role_id,
                            data_scope_type, status
                        ) VALUES (
                            :id, :tenant_id, :group_id, :user_id, :role_id,
                            'TENANT_ALL', 'active'
                        )
                        """
                    ),
                    {
                        "id": member_id,
                        "tenant_id": tenant_id,
                        "group_id": group_id,
                        "user_id": actor_id,
                        "role_id": SECURITY_CLEANER_ROLE_ID,
                    },
                )

                await connection.execute(
                    text(
                        """
                        INSERT INTO audit_logs (
                            id, tenant_id, community_id, request_id, actor_user_id,
                            actor_member_id, action, resource_type, resource_id,
                            before_json, after_json, reason
                        ) VALUES (
                            :id, :tenant_id, :community_id, 'req_phase_1k_a', :actor_user_id,
                            :actor_member_id, 'invitation.revoked', 'invitation', :resource_id,
                            '{}'::jsonb, '{"status": "revoked"}'::jsonb, '测试撤销原因'
                        )
                        """
                    ),
                    {
                        "id": audit_id,
                        "tenant_id": tenant_id,
                        "community_id": community_id,
                        "actor_user_id": actor_id,
                        "actor_member_id": member_id,
                        "resource_id": resource_id,
                    },
                )
                await connection.execute(
                    text(
                        """
                        INSERT INTO idempotency_records (
                            id, tenant_id, user_id, action, idempotency_key,
                            request_fingerprint, status, resource_type, resource_id,
                            response_status, response_json, expires_at, completed_at
                        ) VALUES (
                            :id, :tenant_id, :user_id, 'invitation.revoke', :idempotency_key,
                            :fingerprint, 'succeeded', 'invitation', :resource_id,
                            200, '{}'::jsonb, :expires_at, :completed_at
                        )
                        """
                    ),
                    {
                        "id": uuid4(),
                        "tenant_id": tenant_id,
                        "user_id": actor_id,
                        "idempotency_key": idempotency_key,
                        "fingerprint": "a" * 64,
                        "resource_id": resource_id,
                        "expires_at": now + timedelta(days=1),
                        "completed_at": now,
                    },
                )
                outbox_params = {
                    "id": event_id,
                    "tenant_id": tenant_id,
                    "community_id": community_id,
                    "aggregate_id": resource_id,
                    "dedup_key": "invitation-revoked-1",
                }
                await connection.execute(
                    text(
                        """
                        INSERT INTO outbox_events (
                            id, tenant_id, community_id, aggregate_type, aggregate_id,
                            event_type, payload_json, dedup_key, status
                        ) VALUES (
                            :id, :tenant_id, :community_id, 'invitation', :aggregate_id,
                            'invitation.revoked', '{"invitation_id": "synthetic"}'::jsonb,
                            :dedup_key, 'pending'
                        )
                        """
                    ),
                    outbox_params,
                )

                savepoint = await connection.begin_nested()
                with pytest.raises(DBAPIError, match="append-only"):
                    await connection.execute(
                        text("UPDATE audit_logs SET reason = '篡改' WHERE id = :id"),
                        {"id": audit_id},
                    )
                await savepoint.rollback()

                savepoint = await connection.begin_nested()
                with pytest.raises(DBAPIError, match="append-only"):
                    await connection.execute(
                        text("DELETE FROM audit_logs WHERE id = :id"),
                        {"id": audit_id},
                    )
                await savepoint.rollback()

                savepoint = await connection.begin_nested()
                with pytest.raises(DBAPIError, match="does not match tenant and user"):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO audit_logs (
                                id, tenant_id, community_id, request_id, actor_user_id,
                                actor_member_id, action, resource_type, resource_id
                            ) VALUES (
                                :id, :tenant_id, :community_id, 'req_cross_actor',
                                :actor_user_id, :actor_member_id,
                                'member.updated', 'member', :resource_id
                            )
                            """
                        ),
                        {
                            "id": uuid4(),
                            "tenant_id": second_tenant_id,
                            "community_id": second_community_id,
                            "actor_user_id": actor_id,
                            "actor_member_id": member_id,
                            "resource_id": uuid4(),
                        },
                    )
                await savepoint.rollback()

                savepoint = await connection.begin_nested()
                with pytest.raises(IntegrityError):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO idempotency_records (
                                id, tenant_id, user_id, action, idempotency_key,
                                request_fingerprint, status, expires_at
                            ) VALUES (
                                :id, :tenant_id, :user_id, 'building.create', :key,
                                'invalid', 'processing', :expires_at
                            )
                            """
                        ),
                        {
                            "id": uuid4(),
                            "tenant_id": tenant_id,
                            "user_id": actor_id,
                            "key": uuid4(),
                            "expires_at": now + timedelta(days=1),
                        },
                    )
                await savepoint.rollback()

                savepoint = await connection.begin_nested()
                with pytest.raises(IntegrityError):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO idempotency_records (
                                id, tenant_id, user_id, action, idempotency_key,
                                request_fingerprint, status, resource_type,
                                expires_at, completed_at
                            ) VALUES (
                                :id, :tenant_id, :user_id, 'building.create', :key,
                                :fingerprint, 'failed', 'building', :expires_at, :completed_at
                            )
                            """
                        ),
                        {
                            "id": uuid4(),
                            "tenant_id": tenant_id,
                            "user_id": actor_id,
                            "key": uuid4(),
                            "fingerprint": "b" * 64,
                            "expires_at": now + timedelta(days=1),
                            "completed_at": now,
                        },
                    )
                await savepoint.rollback()

                savepoint = await connection.begin_nested()
                with pytest.raises(IntegrityError):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO outbox_events (
                                id, tenant_id, community_id, aggregate_type, aggregate_id,
                                event_type, dedup_key, status
                            ) VALUES (
                                :id, :tenant_id, :community_id, 'invitation', :aggregate_id,
                                'invitation.revoked', :dedup_key, 'pending'
                            )
                            """
                        ),
                        {**outbox_params, "id": uuid4()},
                    )
                await savepoint.rollback()

                for invalid_values in (
                    {"status": "processing"},
                    {"status": "published"},
                    {"status": "failed"},
                ):
                    savepoint = await connection.begin_nested()
                    with pytest.raises(IntegrityError):
                        await connection.execute(
                            text(
                                """
                                INSERT INTO outbox_events (
                                    id, tenant_id, community_id, aggregate_type, aggregate_id,
                                    event_type, dedup_key, status
                                ) VALUES (
                                    :id, :tenant_id, :community_id, 'building', :aggregate_id,
                                    'building.created', :dedup_key, :status
                                )
                                """
                            ),
                            {
                                "id": uuid4(),
                                "tenant_id": tenant_id,
                                "community_id": community_id,
                                "aggregate_id": uuid4(),
                                "dedup_key": f"invalid-{invalid_values['status']}",
                                **invalid_values,
                            },
                        )
                    await savepoint.rollback()

                savepoint = await connection.begin_nested()
                with pytest.raises(IntegrityError):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO outbox_events (
                                id, tenant_id, community_id, aggregate_type, aggregate_id,
                                event_type, dedup_key, status
                            ) VALUES (
                                :id, :tenant_id, :community_id, 'building', :aggregate_id,
                                'building.created', 'cross-tenant-community', 'pending'
                            )
                            """
                        ),
                        {
                            "id": uuid4(),
                            "tenant_id": tenant_id,
                            "community_id": second_community_id,
                            "aggregate_id": uuid4(),
                        },
                    )
                await savepoint.rollback()

                assert (
                    await connection.scalar(
                        text("SELECT count(*) FROM audit_logs WHERE id = :id"),
                        {"id": audit_id},
                    )
                    == 1
                )
                assert (
                    await connection.scalar(
                        text("SELECT count(*) FROM outbox_events WHERE id = :id"),
                        {"id": event_id},
                    )
                    == 1
                )
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()
