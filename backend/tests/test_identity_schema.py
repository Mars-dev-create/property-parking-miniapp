import importlib.util
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from app.models.base import Base
from app.models.identity_organization import (
    Community,
    GroupMember,
    GroupResourceScope,
    Permission,
    Role,
    RolePermission,
    Session,
    UserProfile,
)
from app.models.people import RoomSubjectBinding

EXPECTED_TABLES = {
    "audit_logs",
    "building_floors",
    "building_units",
    "buildings",
    "chat_media_checks",
    "chat_messages",
    "chat_moderation_records",
    "chat_read_states",
    "chat_reports",
    "communities",
    "data_import_jobs",
    "export_download_grants",
    "export_jobs",
    "file_bindings",
    "files",
    "group_member_permission_overrides",
    "group_members",
    "group_resource_scopes",
    "groups",
    "idempotency_records",
    "invitations",
    "notifications",
    "outbox_events",
    "outbox_worker_heartbeats",
    "payments",
    "parking_fee_bills",
    "parking_ledgers",
    "parking_map_versions",
    "parking_maps",
    "parking_reservations",
    "parking_spaces",
    "parking_subject_bindings",
    "parking_vehicle_bindings",
    "permissions",
    "subject_contacts",
    "subjects",
    "plans",
    "privacy_consents",
    "property_fee_bills",
    "property_fee_rules",
    "rate_limit_buckets",
    "role_permissions",
    "roles",
    "rooms",
    "room_feature_records",
    "room_subject_bindings",
    "room_vehicle_bindings",
    "sessions",
    "shop_fee_bills",
    "shop_subject_bindings",
    "shops",
    "subscriptions",
    "subscription_refunds",
    "subscription_payment_events",
    "subscription_orders",
    "statistics_monthly_snapshots",
    "tenants",
    "user_profiles",
    "user_settings",
    "utility_meter_replacements",
    "room_property_fee_years",
    "room_communication_logs",
    "payment_batches",
    "utility_meters",
    "utility_records",
    "user_subject_bindings",
    "vehicles",
}


def test_metadata_has_only_approved_phase_tables() -> None:
    application_tables = {
        table_name for table_name in Base.metadata.tables if not table_name.startswith("test_")
    }
    assert application_tables == EXPECTED_TABLES


def test_permission_and_role_seed_contract_is_complete() -> None:
    revision_path = (
        Path(__file__).parents[1]
        / "alembic"
        / "versions"
        / "20260804_0001_identity_organization.py"
    )
    spec = importlib.util.spec_from_file_location("identity_organization_revision", revision_path)
    assert spec is not None and spec.loader is not None
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)

    assert len(revision.PERMISSIONS) == 17
    assert len(revision.SYSTEM_ROLES) == 8
    assert set(revision.ALLOWED_PERMISSIONS) == {
        "OWNER",
        "GENERAL_MANAGER",
        "MANAGER",
        "CLERK",
        "ACCOUNTANT",
        "SECURITY_CLEANER",
        "UTILITY_WORKER",
        "RESIDENT",
    }
    assert revision.ALLOWED_PERMISSIONS["OWNER"] == {code for code, _, _ in revision.PERMISSIONS}


def test_sensitive_identity_fields_are_hashes_or_ciphertext() -> None:
    user_columns = set(UserProfile.__table__.columns.keys())
    session_columns = set(Session.__table__.columns.keys())
    community_columns = set(Community.__table__.columns.keys())

    assert {"wechat_openid_hash", "wechat_openid_ciphertext"} <= user_columns
    assert "wechat_openid" not in user_columns
    assert {"access_token_hash", "refresh_token_hash"} <= session_columns
    assert "access_token" not in session_columns
    assert "refresh_token" not in session_columns
    assert "address_ciphertext" in community_columns
    assert "address" not in community_columns


def test_scope_resolution_indexes_cover_scoped_lookup_dimensions() -> None:
    assert "ix_group_members_scope_user_status" in {
        index.name for index in GroupMember.__table__.indexes
    }
    assert "ix_group_resource_scopes_scope_group_community" in {
        index.name for index in GroupResourceScope.__table__.indexes
    }
    assert "ix_room_subject_bindings_scope_subject_status" in {
        index.name for index in RoomSubjectBinding.__table__.indexes
    }


@pytest.mark.anyio
async def test_migrated_schema_enforces_seed_and_tenant_boundaries() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for PostgreSQL schema integration checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    now = datetime.now(UTC)
    user_one = uuid4()
    user_two = uuid4()
    tenant_one = uuid4()
    tenant_two = uuid4()
    community_one = uuid4()
    community_two = uuid4()
    group_one = uuid4()
    cross_tenant_role = uuid4()

    try:
        async with engine.connect() as connection:
            table_names = await connection.run_sync(
                lambda sync_connection: set(inspect(sync_connection).get_table_names())
            )
            assert EXPECTED_TABLES | {"alembic_version"} == table_names

            permission_count = await connection.scalar(
                select(text("count(*)")).select_from(Permission)
            )
            role_count = await connection.scalar(
                select(text("count(*)")).select_from(Role).where(Role.is_system.is_(True))
            )
            role_permission_count = await connection.scalar(
                select(text("count(*)")).select_from(RolePermission)
            )
            assert permission_count == 17
            assert role_count == 8
            assert role_permission_count == 136

            await connection.rollback()
            transaction = await connection.begin()
            try:
                await connection.execute(
                    text(
                        """
                        INSERT INTO user_profiles (
                            id, wechat_openid_hash, wechat_openid_ciphertext, status
                        ) VALUES
                            (:user_one, :hash_one, :cipher_one, 'active'),
                            (:user_two, :hash_two, :cipher_two, 'active')
                        """
                    ),
                    {
                        "user_one": user_one,
                        "hash_one": "1" * 64,
                        "cipher_one": b"encrypted-test-openid-one",
                        "user_two": user_two,
                        "hash_two": "2" * 64,
                        "cipher_two": b"encrypted-test-openid-two",
                    },
                )
                await connection.execute(
                    text(
                        """
                        INSERT INTO tenants (id, name, owner_user_id, status)
                        VALUES
                            (:tenant_one, '虚构物业甲', :user_one, 'active'),
                            (:tenant_two, '虚构物业乙', :user_two, 'active')
                        """
                    ),
                    {
                        "tenant_one": tenant_one,
                        "tenant_two": tenant_two,
                        "user_one": user_one,
                        "user_two": user_two,
                    },
                )
                await connection.execute(
                    text(
                        """
                        INSERT INTO communities (id, tenant_id, name, status)
                        VALUES
                            (:community_one, :tenant_one, '测试小区甲', 'active'),
                            (:community_two, :tenant_two, '测试小区乙', 'active')
                        """
                    ),
                    {
                        "community_one": community_one,
                        "community_two": community_two,
                        "tenant_one": tenant_one,
                        "tenant_two": tenant_two,
                    },
                )
                await connection.execute(
                    text(
                        """
                        INSERT INTO groups (id, tenant_id, primary_community_id, name, status)
                        VALUES (:group_one, :tenant_one, :community_one, '测试协作组', 'active')
                        """
                    ),
                    {
                        "group_one": group_one,
                        "tenant_one": tenant_one,
                        "community_one": community_one,
                    },
                )
                await connection.execute(
                    text(
                        """
                        INSERT INTO roles (id, tenant_id, code, name, is_system)
                        VALUES (:role_id, :tenant_two, 'CUSTOM_OTHER', '跨租户角色', false)
                        """
                    ),
                    {"role_id": cross_tenant_role, "tenant_two": tenant_two},
                )

                owner_role_id = await connection.scalar(
                    select(Role.id).where(Role.code == "OWNER", Role.is_system.is_(True))
                )
                await connection.execute(
                    text(
                        """
                        INSERT INTO group_members (
                            id, tenant_id, group_id, user_id, role_id, data_scope_type, status
                        ) VALUES (
                            :id, :tenant_id, :group_id, :user_id, :role_id, 'TENANT_ALL', 'active'
                        )
                        """
                    ),
                    {
                        "id": uuid4(),
                        "tenant_id": tenant_one,
                        "group_id": group_one,
                        "user_id": user_one,
                        "role_id": owner_role_id,
                    },
                )

                savepoint = await connection.begin_nested()
                with pytest.raises(IntegrityError):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO groups (
                                id, tenant_id, primary_community_id, name, status
                            ) VALUES (
                                :id, :tenant_one, :community_two, '跨租户小区', 'active'
                            )
                            """
                        ),
                        {
                            "id": uuid4(),
                            "tenant_one": tenant_one,
                            "community_two": community_two,
                        },
                    )
                await savepoint.rollback()

                savepoint = await connection.begin_nested()
                with pytest.raises(DBAPIError, match="role tenant does not match"):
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
                            "id": uuid4(),
                            "tenant_id": tenant_one,
                            "group_id": group_one,
                            "user_id": user_two,
                            "role_id": cross_tenant_role,
                        },
                    )
                await savepoint.rollback()

                savepoint = await connection.begin_nested()
                with pytest.raises(DBAPIError, match="role tenant is immutable"):
                    await connection.execute(
                        text("UPDATE roles SET tenant_id = :tenant_one WHERE id = :role_id"),
                        {"tenant_one": tenant_one, "role_id": cross_tenant_role},
                    )
                await savepoint.rollback()

                savepoint = await connection.begin_nested()
                with pytest.raises(IntegrityError):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO sessions (
                                id, user_id, tenant_id, community_id,
                                access_token_hash, refresh_token_hash,
                                issued_at, expires_at, refresh_expires_at, status
                            ) VALUES (
                                :id, :user_id, :tenant_id, :community_id,
                                :access_hash, :refresh_hash,
                                :issued_at, :expires_at, :refresh_expires_at, 'active'
                            )
                            """
                        ),
                        {
                            "id": uuid4(),
                            "user_id": user_one,
                            "tenant_id": tenant_one,
                            "community_id": community_two,
                            "access_hash": "a" * 64,
                            "refresh_hash": "b" * 64,
                            "issued_at": now,
                            "expires_at": now + timedelta(minutes=15),
                            "refresh_expires_at": now + timedelta(days=7),
                        },
                    )
                await savepoint.rollback()

                savepoint = await connection.begin_nested()
                with pytest.raises(IntegrityError):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO privacy_consents (
                                id, user_id, privacy_policy_version,
                                service_terms_version, agreed, consented_at,
                                source, request_id
                            ) VALUES (
                                :id, :user_id, '2026-08-04-v1',
                                '2026-08-04-v1', false, :consented_at,
                                'wechat_miniapp', 'req_test_invalid_consent'
                            )
                            """
                        ),
                        {"id": uuid4(), "user_id": user_one, "consented_at": now},
                    )
                await savepoint.rollback()
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()
