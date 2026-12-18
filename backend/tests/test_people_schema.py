import asyncio
import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.domains.people.schemas import (
    BindRoomSubjectRequest,
    NewSubjectInput,
    UpdateSubjectRequest,
)
from app.models.buildings import Room
from app.models.people import RoomSubjectBinding, Subject, SubjectContact


def load_revision():
    revision_path = (
        Path(__file__).parents[1] / "alembic" / "versions" / ("20260813_0015_subjects.py")
    )
    spec = importlib.util.spec_from_file_location("subjects_revision", revision_path)
    assert spec is not None and spec.loader is not None
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    return revision


def test_subject_revision_is_linear_and_models_keep_scope_constraints() -> None:
    revision = load_revision()

    assert revision.revision == "20260813_0015"
    assert revision.down_revision == "20260813_0014"
    room_constraints = {constraint.name for constraint in Room.__table__.constraints}
    subject_constraints = {constraint.name for constraint in Subject.__table__.constraints}
    contact_indexes = {index.name for index in SubjectContact.__table__.indexes}
    binding_indexes = {index.name for index in RoomSubjectBinding.__table__.indexes}

    assert "uq_rooms_tenant_community_id" in room_constraints
    assert "uq_subjects_tenant_id_id" in subject_constraints
    assert "uq_subject_contacts_one_primary_active" in contact_indexes
    assert {
        "uq_room_subject_bindings_active_subject",
        "uq_room_subject_bindings_one_primary_owner",
    } <= binding_indexes


def test_bind_request_requires_new_or_existing_subject_exclusively() -> None:
    subject = NewSubjectInput(
        subject_type="individual",
        individual_name="虚构业主甲",
        contacts=[{"value": "13800001234", "is_primary": True}],
    )

    assert BindRoomSubjectRequest(subject=subject, relation_type="primary_owner").subject == subject
    with pytest.raises(ValidationError, match="exactly one"):
        BindRoomSubjectRequest(relation_type="contact")
    with pytest.raises(ValidationError, match="exactly one"):
        BindRoomSubjectRequest(
            subject_id="00000000-0000-4000-8000-000000000001",
            subject=subject,
            relation_type="contact",
        )


def test_subject_contract_requires_type_specific_fields_and_primary_contact() -> None:
    with pytest.raises(ValidationError, match="individual_name"):
        NewSubjectInput(subject_type="individual")
    with pytest.raises(ValidationError, match="organization_name and credit_code"):
        NewSubjectInput(subject_type="organization", organization_name="虚构企业")
    with pytest.raises(ValidationError, match="exactly one primary"):
        NewSubjectInput(
            subject_type="individual",
            individual_name="虚构业主乙",
            contacts=[{"value": "13800001234"}],
        )
    with pytest.raises(ValidationError, match="must not contain duplicates"):
        NewSubjectInput(
            subject_type="individual",
            individual_name="虚构业主丙",
            contacts=[
                {"value": "13800001234", "is_primary": True},
                {"value": "+86 138-0000-1234"},
            ],
        )
    with pytest.raises(ValidationError, match="valid uppercase"):
        NewSubjectInput(
            subject_type="organization",
            organization_name="虚构企业",
            credit_code="91110108MA01TEST2X",
        )
    with pytest.raises(ValidationError, match="exactly one primary"):
        UpdateSubjectRequest(
            version=1,
            contacts=[
                {"value": "13800001234", "is_primary": True},
                {"value": "13900001234", "is_primary": True},
            ],
        )


def run_alembic(database_url: str, revision: str) -> None:
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", revision],
        cwd=Path(__file__).parents[1],
        env={**os.environ, "DATABASE_URL": database_url},
        check=True,
        capture_output=True,
        text=True,
    )


async def seed_legacy_person_snapshot(database_url: str) -> dict[str, tuple[Any, ...]]:
    engine = create_async_engine(database_url, pool_pre_ping=True)
    statements = [
        """
        INSERT INTO user_profiles (
            id, wechat_openid_hash, wechat_openid_ciphertext, nickname, status
        ) VALUES (
            '11111111-1111-4111-8111-111111111111',
            repeat('1', 64), decode('0102', 'hex'), '迁移测试负责人', 'active'
        )
        """,
        """
        INSERT INTO tenants (id, name, owner_user_id, status)
        VALUES (
            '22222222-2222-4222-8222-222222222222', '迁移测试物业',
            '11111111-1111-4111-8111-111111111111', 'active'
        )
        """,
        """
        INSERT INTO communities (id, tenant_id, name, status)
        VALUES (
            '33333333-3333-4333-8333-333333333333',
            '22222222-2222-4222-8222-222222222222', '迁移测试小区', 'active'
        )
        """,
        """
        INSERT INTO groups (id, tenant_id, primary_community_id, name, status)
        VALUES (
            '44444444-4444-4444-8444-444444444444',
            '22222222-2222-4222-8222-222222222222',
            '33333333-3333-4333-8333-333333333333', '迁移测试团队', 'active'
        )
        """,
        """
        INSERT INTO group_members (
            id, tenant_id, group_id, user_id, role_id,
            data_scope_type, data_scope_json, status
        ) VALUES (
            '55555555-5555-4555-8555-555555555555',
            '22222222-2222-4222-8222-222222222222',
            '44444444-4444-4444-8444-444444444444',
            '11111111-1111-4111-8111-111111111111',
            'e25d4021-8299-54ca-840a-1d65f1394be6',
            'TENANT_ALL', '{}'::jsonb, 'active'
        )
        """,
        """
        INSERT INTO buildings (
            id, tenant_id, community_id, name, unit_count, highest_floor,
            start_floor, rooms_per_floor, generation_config, status
        ) VALUES (
            '66666666-6666-4666-8666-666666666666',
            '22222222-2222-4222-8222-222222222222',
            '33333333-3333-4333-8333-333333333333',
            '迁移测试楼', 1, 1, 1, 1, '{}'::jsonb, 'active'
        )
        """,
        """
        INSERT INTO building_units (
            id, tenant_id, community_id, building_id,
            unit_no, name, sort_order, status
        ) VALUES (
            '77777777-7777-4777-8777-777777777777',
            '22222222-2222-4222-8222-222222222222',
            '33333333-3333-4333-8333-333333333333',
            '66666666-6666-4666-8666-666666666666', 1, '1单元', 1, 'active'
        )
        """,
        """
        INSERT INTO rooms (
            id, tenant_id, community_id, building_id, unit_id,
            floor_no, room_no, display_name, position_order, status
        ) VALUES (
            '88888888-8888-4888-8888-888888888888',
            '22222222-2222-4222-8222-222222222222',
            '33333333-3333-4333-8333-333333333333',
            '66666666-6666-4666-8666-666666666666',
            '77777777-7777-4777-8777-777777777777',
            1, '101', '1-101', 1, 'active'
        )
        """,
        """
        INSERT INTO persons (
            id, tenant_id, name, note_ciphertext, status,
            created_at, updated_at, version, deleted_at
        ) VALUES (
            '99999999-9999-4999-8999-999999999999',
            '22222222-2222-4222-8222-222222222222', '迁移保留自然人',
            decode('a1b2c3d4', 'hex'), 'active',
            '2026-08-01 01:02:03+08', '2026-08-02 02:03:04+08', 7, NULL
        )
        """,
        """
        INSERT INTO person_phones (
            id, tenant_id, person_id, phone_hash, phone_ciphertext,
            phone_type, is_primary, status, created_at, updated_at, version, deleted_at
        ) VALUES (
            'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa',
            '22222222-2222-4222-8222-222222222222',
            '99999999-9999-4999-8999-999999999999', repeat('c', 64),
            decode('0102030405', 'hex'), 'mobile', true, 'active',
            '2026-08-03 03:04:05+08', '2026-08-04 04:05:06+08', 3, NULL
        )
        """,
        """
        INSERT INTO room_person_bindings (
            id, tenant_id, community_id, room_id, person_id, relation_type,
            source, reviewed_by_member_id, started_at, ended_at, status,
            created_at, updated_at, version, deleted_at
        ) VALUES (
            'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb',
            '22222222-2222-4222-8222-222222222222',
            '33333333-3333-4333-8333-333333333333',
            '88888888-8888-4888-8888-888888888888',
            '99999999-9999-4999-8999-999999999999', 'tenant', 'import',
            '55555555-5555-4555-8555-555555555555',
            '2026-01-01 00:00:00+08', '2026-07-31 23:59:59+08', 'inactive',
            '2026-01-01 00:00:00+08', '2026-08-05 05:06:07+08', 5, NULL
        )
        """,
    ]
    try:
        async with engine.begin() as connection:
            version = await connection.scalar(text("SELECT version_num FROM alembic_version"))
            assert version == "20260813_0014"
            for table in ("persons", "person_phones", "room_person_bindings"):
                count = await connection.scalar(text(f"SELECT count(*) FROM {table}"))
                assert count == 0
            for statement in statements:
                await connection.execute(text(statement))

            person = (
                await connection.execute(
                    text(
                        """
                        SELECT id::text, tenant_id::text, 'individual', name,
                               encode(note_ciphertext, 'hex'), status,
                               created_at::text, updated_at::text, version, deleted_at::text
                        FROM persons
                        """
                    )
                )
            ).one()
            contact = (
                await connection.execute(
                    text(
                        """
                        SELECT id::text, tenant_id::text, person_id::text, phone_hash,
                               encode(phone_ciphertext, 'hex'), phone_type, is_primary, status,
                               created_at::text, updated_at::text, version, deleted_at::text
                        FROM person_phones
                        """
                    )
                )
            ).one()
            binding = (
                await connection.execute(
                    text(
                        """
                        SELECT id::text, tenant_id::text, community_id::text, room_id::text,
                               person_id::text, relation_type, source,
                               reviewed_by_member_id::text, started_at::text, ended_at::text,
                               status, created_at::text, updated_at::text, version, deleted_at::text
                        FROM room_person_bindings
                        """
                    )
                )
            ).one()
            return {
                "person": tuple(person),
                "contact": tuple(contact),
                "binding": tuple(binding),
            }
    finally:
        await engine.dispose()


async def migrated_subject_snapshot(database_url: str) -> dict[str, tuple[Any, ...]]:
    engine = create_async_engine(database_url, pool_pre_ping=True)
    try:
        async with engine.connect() as connection:
            version = await connection.scalar(text("SELECT version_num FROM alembic_version"))
            assert version == "20261205_0076"
            old_tables = (
                await connection.execute(
                    text(
                        """
                        SELECT to_regclass('persons'), to_regclass('person_phones'),
                               to_regclass('room_person_bindings')
                        """
                    )
                )
            ).one()
            assert tuple(old_tables) == (None, None, None)

            subject = (
                await connection.execute(
                    text(
                        """
                        SELECT id::text, tenant_id::text, subject_type, individual_name,
                               encode(note_ciphertext, 'hex'), status,
                               created_at::text, updated_at::text, version, deleted_at::text
                        FROM subjects
                        WHERE id = '99999999-9999-4999-8999-999999999999'
                        """
                    )
                )
            ).one()
            contact = (
                await connection.execute(
                    text(
                        """
                        SELECT id::text, tenant_id::text, subject_id::text, value_hash,
                               encode(value_ciphertext, 'hex'), contact_label, is_primary, status,
                               created_at::text, updated_at::text, version, deleted_at::text
                        FROM subject_contacts
                        WHERE id = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'
                        """
                    )
                )
            ).one()
            binding = (
                await connection.execute(
                    text(
                        """
                        SELECT id::text, tenant_id::text, community_id::text, room_id::text,
                               subject_id::text, relation_type, source,
                               reviewed_by_member_id::text, started_at::text, ended_at::text,
                               status, created_at::text, updated_at::text, version, deleted_at::text
                        FROM room_subject_bindings
                        WHERE id = 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb'
                        """
                    )
                )
            ).one()
            return {
                "person": tuple(subject),
                "contact": tuple(contact),
                "binding": tuple(binding),
            }
    finally:
        await engine.dispose()


def test_subject_migration_copies_non_empty_legacy_data_without_rekeying() -> None:
    database_url = os.getenv("TEST_SUBJECT_MIGRATION_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_SUBJECT_MIGRATION_DATABASE_URL is required for migration copy checks")

    run_alembic(database_url, "20260813_0014")
    legacy = asyncio.run(seed_legacy_person_snapshot(database_url))
    run_alembic(database_url, "head")
    migrated = asyncio.run(migrated_subject_snapshot(database_url))

    assert migrated == legacy
