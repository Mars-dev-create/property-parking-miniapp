import importlib.util
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from app.models.invitations import Invitation

SECURITY_CLEANER_ROLE_ID = UUID("ef439689-460c-5374-afe9-9e1fecba8ba2")


def load_revision():
    revision_path = (
        Path(__file__).parents[1] / "alembic" / "versions" / "20260806_0003_invitations.py"
    )
    spec = importlib.util.spec_from_file_location("invitation_revision", revision_path)
    assert spec is not None and spec.loader is not None
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    return revision


def test_invitation_model_has_governed_columns_and_constraints() -> None:
    assert set(Invitation.__table__.columns.keys()) == {
        "id",
        "tenant_id",
        "group_id",
        "code_hash",
        "code_ciphertext",
        "default_role_id",
        "created_by_user_id",
        "expires_at",
        "max_uses",
        "used_count",
        "status",
        "last_used_at",
        "revoked_at",
        "revoked_by_user_id",
        "created_at",
        "updated_at",
        "version",
        "deleted_at",
    }
    constraint_names = {constraint.name for constraint in Invitation.__table__.constraints}
    index_names = {index.name for index in Invitation.__table__.indexes}
    assert {
        "uq_invitations_code_hash",
        "ck_invitations_invitation_code_hash",
        "ck_invitations_invitation_status",
        "ck_invitations_invitation_max_uses",
        "ck_invitations_invitation_used_count",
        "ck_invitations_invitation_expiry",
        "ck_invitations_invitation_status_usage",
        "ck_invitations_invitation_revocation",
        "ck_invitations_active_ciphertext",
        "fk_invitations_tenant_group_groups",
    } <= constraint_names
    assert {
        "ix_invitations_tenant_status",
        "ix_invitations_group_status",
        "ix_invitations_expires_at",
        "uq_invitations_active_group",
    } <= index_names


def test_invitation_revision_is_linear() -> None:
    revision = load_revision()
    assert revision.revision == "20260806_0003"
    assert revision.down_revision == "20260806_0002"


@pytest.mark.anyio
async def test_migrated_invitation_schema_enforces_security_and_state_constraints() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for invitation schema integration checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    now = datetime.now(UTC)
    creator_id = uuid4()
    tenant_id = uuid4()
    second_tenant_id = uuid4()
    community_id = uuid4()
    group_id = uuid4()

    try:
        async with engine.connect() as connection:
            table_names = await connection.run_sync(
                lambda sync_connection: set(inspect(sync_connection).get_table_names())
            )
            assert "invitations" in table_names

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
                        "id": creator_id,
                        "openid_hash": "8" * 64,
                        "ciphertext": b"encrypted-phase-1j-a-openid",
                    },
                )
                for current_tenant_id, name in (
                    (tenant_id, "虚构邀请验收物业"),
                    (second_tenant_id, "虚构跨租户物业"),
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
                            "owner_user_id": creator_id,
                        },
                    )
                await connection.execute(
                    text(
                        """
                        INSERT INTO communities (id, tenant_id, name, status)
                        VALUES (:id, :tenant_id, '虚构邀请验收小区', 'active')
                        """
                    ),
                    {"id": community_id, "tenant_id": tenant_id},
                )
                await connection.execute(
                    text(
                        """
                        INSERT INTO groups (
                            id, tenant_id, primary_community_id, name, status
                        ) VALUES (
                            :id, :tenant_id, :community_id, '虚构邀请验收群组', 'active'
                        )
                        """
                    ),
                    {
                        "id": group_id,
                        "tenant_id": tenant_id,
                        "community_id": community_id,
                    },
                )

                invitation_params = {
                    "id": uuid4(),
                    "tenant_id": tenant_id,
                    "group_id": group_id,
                    "code_hash": "a" * 64,
                    "code_ciphertext": "encrypted-test-invitation-code",
                    "default_role_id": SECURITY_CLEANER_ROLE_ID,
                    "created_by_user_id": creator_id,
                    "expires_at": now + timedelta(hours=24),
                    "max_uses": 2,
                }
                await connection.execute(
                    text(
                        """
                        INSERT INTO invitations (
                            id, tenant_id, group_id, code_hash, code_ciphertext,
                            default_role_id,
                            created_by_user_id, expires_at, max_uses
                        ) VALUES (
                            :id, :tenant_id, :group_id, :code_hash, :code_ciphertext,
                            :default_role_id,
                            :created_by_user_id, :expires_at, :max_uses
                        )
                        """
                    ),
                    invitation_params,
                )

                duplicate = await connection.begin_nested()
                with pytest.raises(IntegrityError):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO invitations (
                                id, tenant_id, group_id, code_hash, code_ciphertext,
                            default_role_id,
                                created_by_user_id, expires_at, max_uses
                            ) VALUES (
                                :id, :tenant_id, :group_id, :code_hash, :code_ciphertext,
                            :default_role_id,
                                :created_by_user_id, :expires_at, :max_uses
                            )
                            """
                        ),
                        {**invitation_params, "id": uuid4()},
                    )
                await duplicate.rollback()

                invalid_hash = await connection.begin_nested()
                with pytest.raises(IntegrityError):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO invitations (
                                id, tenant_id, group_id, code_hash, code_ciphertext,
                            default_role_id,
                                created_by_user_id, expires_at, max_uses
                            ) VALUES (
                                :id, :tenant_id, :group_id, :code_hash, :code_ciphertext,
                            :default_role_id,
                                :created_by_user_id, :expires_at, :max_uses
                            )
                            """
                        ),
                        {**invitation_params, "id": uuid4(), "code_hash": "not-a-code-hash"},
                    )
                await invalid_hash.rollback()

                invalid_expiry = await connection.begin_nested()
                with pytest.raises(IntegrityError):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO invitations (
                                id, tenant_id, group_id, code_hash, code_ciphertext,
                            default_role_id,
                                created_by_user_id, expires_at, max_uses
                            ) VALUES (
                                :id, :tenant_id, :group_id, :code_hash, :code_ciphertext,
                            :default_role_id,
                                :created_by_user_id, :expires_at, :max_uses
                            )
                            """
                        ),
                        {
                            **invitation_params,
                            "id": uuid4(),
                            "code_hash": "f" * 64,
                            "expires_at": now - timedelta(hours=1),
                        },
                    )
                await invalid_expiry.rollback()

                invalid_usage = await connection.begin_nested()
                with pytest.raises(IntegrityError):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO invitations (
                                id, tenant_id, group_id, code_hash, code_ciphertext,
                            default_role_id,
                                created_by_user_id, expires_at, max_uses, used_count, status
                            ) VALUES (
                                :id, :tenant_id, :group_id, :code_hash, :code_ciphertext,
                            :default_role_id,
                                :created_by_user_id, :expires_at, 2, 2, 'active'
                            )
                            """
                        ),
                        {**invitation_params, "id": uuid4(), "code_hash": "b" * 64},
                    )
                await invalid_usage.rollback()

                invalid_revocation = await connection.begin_nested()
                with pytest.raises(IntegrityError):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO invitations (
                                id, tenant_id, group_id, code_hash, code_ciphertext,
                            default_role_id,
                                created_by_user_id, expires_at, max_uses, status
                            ) VALUES (
                                :id, :tenant_id, :group_id, :code_hash, :code_ciphertext,
                            :default_role_id,
                                :created_by_user_id, :expires_at, 1, 'revoked'
                            )
                            """
                        ),
                        {**invitation_params, "id": uuid4(), "code_hash": "c" * 64},
                    )
                await invalid_revocation.rollback()

                cross_tenant = await connection.begin_nested()
                with pytest.raises(IntegrityError):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO invitations (
                                id, tenant_id, group_id, code_hash, code_ciphertext,
                            default_role_id,
                                created_by_user_id, expires_at, max_uses
                            ) VALUES (
                                :id, :tenant_id, :group_id, :code_hash, :code_ciphertext,
                            :default_role_id,
                                :created_by_user_id, :expires_at, :max_uses
                            )
                            """
                        ),
                        {
                            **invitation_params,
                            "id": uuid4(),
                            "tenant_id": second_tenant_id,
                            "code_hash": "d" * 64,
                        },
                    )
                await cross_tenant.rollback()

                foreign_role_id = uuid4()
                await connection.execute(
                    text(
                        """
                        INSERT INTO roles (id, tenant_id, code, name, is_system)
                        VALUES (:id, :tenant_id, 'FOREIGN_TEST_ROLE', '跨租户测试角色', false)
                        """
                    ),
                    {"id": foreign_role_id, "tenant_id": second_tenant_id},
                )
                role_mismatch = await connection.begin_nested()
                with pytest.raises(DBAPIError, match="role tenant does not match"):
                    await connection.execute(
                        text(
                            """
                            INSERT INTO invitations (
                                id, tenant_id, group_id, code_hash, code_ciphertext,
                            default_role_id,
                                created_by_user_id, expires_at, max_uses
                            ) VALUES (
                                :id, :tenant_id, :group_id, :code_hash, :code_ciphertext,
                            :default_role_id,
                                :created_by_user_id, :expires_at, :max_uses
                            )
                            """
                        ),
                        {
                            **invitation_params,
                            "id": uuid4(),
                            "code_hash": "e" * 64,
                            "default_role_id": foreign_role_id,
                        },
                    )
                await role_mismatch.rollback()
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()
