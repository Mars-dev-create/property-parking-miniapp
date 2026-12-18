import importlib.util
import os
from pathlib import Path

import pytest
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from sqlalchemy import CheckConstraint, inspect, text
from sqlalchemy.ext.asyncio import create_async_engine

from app.models.files import FileBinding

REVISION_PATH = (
    Path(__file__).parents[1]
    / "alembic"
    / "versions"
    / "20260908_0047_repair_community_logo_file_bindings.py"
)


def load_revision():
    spec = importlib.util.spec_from_file_location(
        "community_logo_file_bindings_revision",
        REVISION_PATH,
    )
    assert spec is not None and spec.loader is not None
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    return revision


def test_community_logo_file_bindings_revision_is_linear() -> None:
    revision = load_revision()
    assert revision.revision == "20260908_0047"
    assert revision.down_revision == "20260907_0046"
    assert "'community'" in revision.RESOURCE_TYPE_CHECK
    assert "'community_logo'" in revision.BINDING_TYPE_CHECK
    model_checks = [
        str(constraint.sqltext)
        for constraint in FileBinding.__table__.constraints
        if isinstance(constraint, CheckConstraint)
    ]
    assert any("community" in sqltext and "resource_type" in sqltext for sqltext in model_checks)
    assert any(
        "community_logo" in sqltext and "binding_type" in sqltext for sqltext in model_checks
    )
    body = REVISION_PATH.read_text(encoding="utf-8")
    assert "op.drop_constraint" not in body
    assert "DROP CONSTRAINT" in body


def _enum_sqltexts(sync_connection, column: str) -> list[str]:
    return [
        item.get("sqltext") or ""
        for item in inspect(sync_connection).get_check_constraints("file_bindings")
        if column in (item.get("sqltext") or "")
        and ("IN" in (item.get("sqltext") or "") or "ANY" in (item.get("sqltext") or ""))
    ]


def _is_drifted_enum_check(sqltext: str) -> bool:
    has_enum = "IN" in sqltext or "ANY" in sqltext
    return has_enum and ("resource_type" in sqltext or "binding_type" in sqltext)


def _drift_file_binding_checks(sync_connection) -> None:
    preparer = sync_connection.dialect.identifier_preparer
    for item in inspect(sync_connection).get_check_constraints("file_bindings"):
        sqltext = item.get("sqltext") or ""
        name = item.get("name")
        if not name or not _is_drifted_enum_check(sqltext):
            continue
        sync_connection.execute(
            text(f"ALTER TABLE file_bindings DROP CONSTRAINT {preparer.quote(name)}")
        )
    sync_connection.execute(
        text(
            "ALTER TABLE file_bindings "
            "ADD CONSTRAINT ck_file_bindings_ck_file_bindings_file_binding_resource_type "
            "CHECK (resource_type IN "
            "('shop', 'payment', 'utility_record', 'profile', 'vehicle', 'parking'))"
        )
    )
    sync_connection.execute(
        text(
            "ALTER TABLE file_bindings "
            "ADD CONSTRAINT ck_file_bindings_ck_file_bindings_file_binding_type "
            "CHECK (binding_type IN "
            "('shop_image', 'payment_proof', 'avatar', 'asset_document'))"
        )
    )


@pytest.mark.anyio
async def test_community_logo_file_bindings_repair_restores_community_values() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for community logo binding repair checks")

    revision = load_revision()
    engine = create_async_engine(database_url, pool_pre_ping=True)
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            try:

                def drift_and_repair(
                    sync_connection,
                ) -> tuple[list[str], list[str], list[str], list[str]]:
                    _drift_file_binding_checks(sync_connection)
                    drifted_resource = _enum_sqltexts(sync_connection, "resource_type")
                    drifted_binding = _enum_sqltexts(sync_connection, "binding_type")
                    context = MigrationContext.configure(sync_connection)
                    with Operations.context(context):
                        revision.upgrade()
                    repaired_resource = _enum_sqltexts(sync_connection, "resource_type")
                    repaired_binding = _enum_sqltexts(sync_connection, "binding_type")
                    return (
                        drifted_resource,
                        drifted_binding,
                        repaired_resource,
                        repaired_binding,
                    )

                (
                    drifted_resource,
                    drifted_binding,
                    repaired_resource,
                    repaired_binding,
                ) = await connection.run_sync(drift_and_repair)
                assert drifted_resource
                assert drifted_binding
                assert all("'community'" not in sqltext for sqltext in drifted_resource)
                assert all("'community_logo'" not in sqltext for sqltext in drifted_binding)
                assert any("'community'" in sqltext for sqltext in repaired_resource)
                assert any("'community_logo'" in sqltext for sqltext in repaired_binding)
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()
