import json
import os
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.auth import get_session_token_manager
from app.api.v1.room_features import get_room_feature_data_protector
from app.domains.identity.security import SessionTokenManager
from app.domains.people.security import SubjectDataProtector
from app.infrastructure.database import get_session
from app.main import create_app
from app.models.audit_outbox import AuditLog, OutboxEvent
from app.models.buildings import Building, BuildingUnit, Room
from app.models.identity_organization import Session
from app.models.room_features import RoomFeatureRecord

from .test_parking_api import _create_actor


async def _room(
    session: AsyncSession,
    *,
    tenant_id,
    community_id,
    name: str,
) -> Room:
    building = Building(
        id=uuid4(),
        tenant_id=tenant_id,
        community_id=community_id,
        name=name,
        unit_count=1,
        start_floor=1,
        highest_floor=1,
        rooms_per_floor=1,
        generation_config={},
        status="active",
    )
    session.add(building)
    await session.flush()
    unit = BuildingUnit(
        id=uuid4(),
        tenant_id=tenant_id,
        community_id=community_id,
        building_id=building.id,
        unit_no=1,
        name="1单元",
        sort_order=1,
        status="active",
    )
    session.add(unit)
    await session.flush()
    room = Room(
        id=uuid4(),
        tenant_id=tenant_id,
        community_id=community_id,
        building_id=building.id,
        unit_id=unit.id,
        floor_no=1,
        room_no="101",
        display_name="1-101",
        position_order=1,
        living_status="long_stay",
        status="active",
    )
    session.add(room)
    await session.flush()
    return room


@pytest.mark.anyio
async def test_room_features_api_is_atomic_encrypted_scoped_and_redacted() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for room feature API checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    manager = SessionTokenManager(
        hash_key=SecretStr("room-feature-api-session-key-at-least-32-bytes")
    )
    protector = SubjectDataProtector(
        secret_key=SecretStr("room-feature-api-data-key-at-least-32-bytes")
    )
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
            try:
                setup = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                owner_headers = await _create_actor(
                    setup,
                    manager=manager,
                    role_code="OWNER",
                    plan_code="PROFESSIONAL",
                    label="户号特征负责人",
                )
                limited_headers = await _create_actor(
                    setup,
                    manager=manager,
                    role_code="OWNER",
                    plan_code="PROFESSIONAL",
                    label="户号特征空范围负责人",
                    data_scope_type="BUILDING_SET",
                    data_scope_json={"building_ids": []},
                )
                owner_session = await setup.scalar(
                    select(Session).where(
                        Session.access_token_hash
                        == manager.hash_token(
                            SecretStr(owner_headers["Authorization"].removeprefix("Bearer "))
                        )
                    )
                )
                limited_session = await setup.scalar(
                    select(Session).where(
                        Session.access_token_hash
                        == manager.hash_token(
                            SecretStr(limited_headers["Authorization"].removeprefix("Bearer "))
                        )
                    )
                )
                assert owner_session is not None and limited_session is not None
                assert owner_session.tenant_id is not None
                assert owner_session.community_id is not None
                assert limited_session.tenant_id is not None
                assert limited_session.community_id is not None
                room = await _room(
                    setup,
                    tenant_id=owner_session.tenant_id,
                    community_id=owner_session.community_id,
                    name="户号特征测试楼",
                )
                limited_room = await _room(
                    setup,
                    tenant_id=limited_session.tenant_id,
                    community_id=limited_session.community_id,
                    name="空范围测试楼",
                )
                await setup.commit()
                await setup.close()

                app = create_app()

                async def session_override():
                    async with AsyncSession(
                        bind=connection,
                        expire_on_commit=False,
                        join_transaction_mode="create_savepoint",
                    ) as session:
                        yield session

                app.dependency_overrides[get_session] = session_override
                app.dependency_overrides[get_session_token_manager] = lambda: manager
                app.dependency_overrides[get_room_feature_data_protector] = lambda: protector
                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    path = f"/api/v1/rooms/{room.id}/features"
                    assert (await client.get(path)).status_code == 401
                    initial = await client.get(path, headers=owner_headers)
                    assert initial.status_code == 200
                    assert initial.json()["data"]["total"] == 11
                    assert all(
                        item["presence"] == "unregistered"
                        for item in initial.json()["data"]["items"]
                    )

                    note = "虚构敏感备注：老人需要电梯协助"
                    update_headers = {
                        **owner_headers,
                        "Idempotency-Key": str(uuid4()),
                    }
                    payload = {
                        "items": [
                            {
                                "code": "elderly",
                                "version": 0,
                                "presence": "present",
                                "quantity": 2,
                                "note": note,
                            },
                            {
                                "code": "pet_dog",
                                "version": 0,
                                "presence": "none",
                                "quantity": 0,
                            },
                        ]
                    }
                    updated = await client.patch(path, headers=update_headers, json=payload)
                    assert updated.status_code == 200
                    assert updated.json()["data"]["idempotency_replayed"] is False
                    replayed = await client.patch(path, headers=update_headers, json=payload)
                    assert replayed.status_code == 200
                    assert replayed.json()["data"]["idempotency_replayed"] is True

                    redacted = await client.get(path, headers=owner_headers)
                    elderly = next(
                        item
                        for item in redacted.json()["data"]["items"]
                        if item["code"] == "elderly"
                    )
                    assert elderly["quantity"] == 2
                    assert elderly["has_note"] is True
                    assert elderly["note"] is None
                    sensitive = await client.get(
                        f"{path}?include_sensitive=true",
                        headers=owner_headers,
                    )
                    sensitive_elderly = next(
                        item
                        for item in sensitive.json()["data"]["items"]
                        if item["code"] == "elderly"
                    )
                    assert sensitive_elderly["note"] == note

                    conflict = await client.patch(
                        path,
                        headers={**owner_headers, "Idempotency-Key": str(uuid4())},
                        json={
                            "items": [
                                {
                                    "code": "elderly",
                                    "version": 1,
                                    "presence": "present",
                                    "quantity": 3,
                                },
                                {
                                    "code": "pet_dog",
                                    "version": 0,
                                    "presence": "present",
                                    "quantity": 1,
                                },
                            ]
                        },
                    )
                    assert conflict.status_code == 409
                    after_conflict = await client.get(path, headers=owner_headers)
                    after_items = {
                        item["code"]: item for item in after_conflict.json()["data"]["items"]
                    }
                    assert after_items["elderly"]["quantity"] == 2
                    assert after_items["elderly"]["version"] == 1
                    assert after_items["pet_dog"]["presence"] == "none"
                    assert after_items["pet_dog"]["version"] == 1

                    building_version = await connection.scalar(
                        select(Building.version).where(Building.id == room.building_id)
                    )
                    protected_delete = await client.request(
                        "DELETE",
                        f"/api/v1/buildings/{room.building_id}",
                        headers={**owner_headers, "Idempotency-Key": str(uuid4())},
                        json={"version": building_version, "reason": "验证特征删除保护"},
                    )
                    assert protected_delete.status_code == 409
                    assert protected_delete.json()["error"]["code"] == "STATE_CONFLICT"

                    out_of_scope = await client.get(
                        f"/api/v1/rooms/{limited_room.id}/features",
                        headers=limited_headers,
                    )
                    assert out_of_scope.status_code == 404

                verification = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                record = await verification.scalar(
                    select(RoomFeatureRecord).where(
                        RoomFeatureRecord.room_id == room.id,
                        RoomFeatureRecord.feature_code == "elderly",
                    )
                )
                assert record is not None and record.note_ciphertext is not None
                assert note.encode("utf-8") not in record.note_ciphertext
                audit = await verification.scalar(
                    select(AuditLog).where(
                        AuditLog.resource_id == room.id,
                        AuditLog.action == "room_features.update",
                    )
                )
                event = await verification.scalar(
                    select(OutboxEvent).where(
                        OutboxEvent.aggregate_id == room.id,
                        OutboxEvent.event_type == "room_features.updated",
                    )
                )
                assert audit is not None and event is not None
                audit_payload = json.dumps(
                    {"before": audit.before_json, "after": audit.after_json},
                    ensure_ascii=False,
                )
                event_payload = json.dumps(event.payload_json, ensure_ascii=False)
                assert note not in audit_payload
                assert note not in event_payload
                assert "note_ciphertext" not in audit_payload
                assert "note_ciphertext" not in event_payload
                await verification.close()
            finally:
                await outer.rollback()
    finally:
        await engine.dispose()
