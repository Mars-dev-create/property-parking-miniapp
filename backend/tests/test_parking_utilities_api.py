import os
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.auth import get_session_token_manager
from app.api.v1.utilities import get_utility_file_storage
from app.domains.identity.security import SessionTokenManager
from app.infrastructure.database import get_session
from app.infrastructure.file_storage import FileStorage
from app.main import create_app
from app.models.identity_organization import Group, GroupMember, GroupResourceScope, UserProfile

from .test_parking_api import _create_actor, _preview_and_create, _preview_payload


@pytest.mark.anyio
async def test_parking_utilities_api_full_chain_and_entitlement_scope(tmp_path: Path) -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for parking utilities API checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    manager = SessionTokenManager(
        hash_key=SecretStr("parking-utilities-session-key-at-least-32-bytes")
    )
    storage = FileStorage(tmp_path / "files")
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
            try:
                setup = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                owner_auth = await _create_actor(
                    setup,
                    manager=manager,
                    role_code="OWNER",
                    plan_code="PROFESSIONAL",
                    label="车位水电专业负责人",
                )
                basic_auth = await _create_actor(
                    setup,
                    manager=manager,
                    role_code="OWNER",
                    plan_code="BASIC",
                    label="车位水电基础负责人",
                )
                foreign_auth = await _create_actor(
                    setup,
                    manager=manager,
                    role_code="OWNER",
                    plan_code="PROFESSIONAL",
                    label="车位水电其他小区负责人",
                )
                owner_member = await setup.scalar(
                    select(GroupMember)
                    .join(UserProfile, UserProfile.id == GroupMember.user_id)
                    .where(UserProfile.nickname == "车位水电专业负责人")
                )
                assert owner_member is not None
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
                app.dependency_overrides[get_utility_file_storage] = lambda: storage

                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    created = await _preview_and_create(
                        client,
                        headers=owner_auth,
                        payload={**_preview_payload(), "ledger_name": "Night 21 车位水电"},
                    )
                    assert created.status_code == 201
                    ledger_id = created.json()["data"]["ledger_id"]
                    layout = await client.get(
                        f"/api/v1/parking-ledgers/{ledger_id}/layout",
                        headers=owner_auth,
                    )
                    space_id = layout.json()["data"]["items"][0]["space_id"]

                    basic_denied = await client.post(
                        f"/api/v1/parking-spaces/{space_id}/utility-meters",
                        headers={**basic_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "utility_type": "electricity",
                            "meter_kind": "fixed",
                            "meter_number": "BASIC-E-001",
                            "installed_on": "2026-01-01",
                            "initial_reading": "0.000",
                        },
                    )
                    assert basic_denied.status_code == 403
                    assert basic_denied.json()["error"]["code"] == "ENTITLEMENT_REQUIRED"

                    meter_payload = {
                        "utility_type": "electricity",
                        "meter_kind": "fixed",
                        "meter_number": "P-E-001",
                        "installed_on": "2026-01-01",
                        "initial_reading": "50.000",
                    }
                    meter_key = str(uuid4())
                    meter = await client.post(
                        f"/api/v1/parking-spaces/{space_id}/utility-meters",
                        headers={**owner_auth, "Idempotency-Key": meter_key},
                        json=meter_payload,
                    )
                    assert meter.status_code == 201
                    assert meter.json()["data"]["parking_space_id"] == space_id
                    replay = await client.post(
                        f"/api/v1/parking-spaces/{space_id}/utility-meters",
                        headers={**owner_auth, "Idempotency-Key": meter_key},
                        json=meter_payload,
                    )
                    assert replay.json()["data"]["idempotency_replayed"] is True
                    foreign_denied = await client.get(
                        f"/api/v1/parking-spaces/{space_id}/utility-meters",
                        headers=foreign_auth,
                    )
                    assert foreign_denied.status_code == 404

                    record = await client.post(
                        f"/api/v1/parking-spaces/{space_id}/utility-records",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "utility_type": "electricity",
                            "billing_year": 2026,
                            "billing_month": 8,
                            "current_reading": "60.000",
                            "unit_price": "0.8000",
                            "due_date": "2026-08-31",
                        },
                    )
                    assert record.status_code == 201
                    record_id = record.json()["data"]["record_id"]
                    png = bytes.fromhex(
                        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
                        "0000000d4944415408d763f8cfc0f01f00050001ff89993d1d0000000049454e44"
                        "ae426082"
                    )
                    proof = await client.post(
                        f"/api/v1/utility-records/{record_id}/payment-proofs",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        files={"file": ("车位电费凭证.png", png, "image/png")},
                    )
                    assert proof.status_code == 201
                    partial = await client.post(
                        f"/api/v1/utility-records/{record_id}/actions/record-payment",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "version": record.json()["data"]["version"],
                            "amount": "3.00",
                            "method": "cash",
                            "paid_at": datetime.now(UTC).isoformat(),
                            "proof_file_id": proof.json()["data"]["proof_file_id"],
                        },
                    )
                    assert partial.status_code == 201
                    assert partial.json()["data"]["record"]["outstanding_amount"] == "5.00"
                    payment_id = partial.json()["data"]["payment"]["payment_id"]
                    proof_file_id = proof.json()["data"]["proof_file_id"]
                    proof_metadata = await client.get(
                        f"/api/v1/utility-payment-proofs/{proof_file_id}",
                        headers=owner_auth,
                    )
                    assert proof_metadata.status_code == 200
                    assert proof_metadata.json()["data"]["original_name"] == "车位电费凭证.png"
                    proof_download = await client.get(
                        f"/api/v1/utility-payment-proofs/{proof_file_id}/content",
                        headers=owner_auth,
                    )
                    assert proof_download.status_code == 200
                    assert proof_download.headers["content-type"] == "image/png"
                    assert proof_download.content == png
                    history = await client.get(
                        f"/api/v1/utility-records/{record_id}/payments",
                        headers=owner_auth,
                    )
                    assert history.status_code == 200
                    assert history.json()["data"]["total"] == 1
                    reversed_payment = await client.post(
                        f"/api/v1/utility-payments/{payment_id}/actions/reverse",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "bill_version": partial.json()["data"]["record"]["version"],
                            "reason": "现金登记有误",
                        },
                    )
                    assert reversed_payment.status_code == 201
                    assert reversed_payment.json()["data"]["record"]["amount_paid"] == "0.00"
                    corrected = await client.post(
                        f"/api/v1/utility-records/{record_id}/actions/correct",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "version": reversed_payment.json()["data"]["record"]["version"],
                            "current_reading": "61.000",
                            "unit_price": "0.8000",
                            "due_date": "2026-08-31",
                            "reason": "冲正后修正抄表读数",
                        },
                    )
                    assert corrected.status_code == 201
                    assert corrected.json()["data"]["parking_space_id"] == space_id
                    assert corrected.json()["data"]["supersedes_id"] == record_id

                    owner_member.data_scope_type = "TEAM_SET"
                    owner_member.data_scope_json = {}
                    owner_member.version += 1
                    scope_session = AsyncSession(
                        bind=connection,
                        expire_on_commit=False,
                        join_transaction_mode="create_savepoint",
                    )
                    await scope_session.merge(owner_member)
                    owner_community_id = await scope_session.scalar(
                        select(Group.primary_community_id).where(Group.id == owner_member.group_id)
                    )
                    assert owner_community_id is not None
                    scope_session.add(
                        GroupResourceScope(
                            tenant_id=owner_member.tenant_id,
                            group_id=owner_member.group_id,
                            community_id=owner_community_id,
                            resource_type="parking_ledger",
                            parking_ledger_id=ledger_id,
                        )
                    )
                    await scope_session.commit()
                    await scope_session.close()
                    team_direct = await client.get(
                        f"/api/v1/parking-spaces/{space_id}/utility-records",
                        headers=owner_auth,
                    )
                    assert team_direct.status_code == 200
                    assert team_direct.json()["data"]["total"] == 2
                    team_shared = await client.get(
                        f"/api/v1/utility-records/{record_id}/payments",
                        headers=owner_auth,
                    )
                    assert team_shared.status_code == 200
                    assert team_shared.json()["data"]["total"] == 2

                    scope_session = AsyncSession(
                        bind=connection,
                        expire_on_commit=False,
                        join_transaction_mode="create_savepoint",
                    )
                    await scope_session.execute(
                        delete(GroupResourceScope).where(
                            GroupResourceScope.group_id == owner_member.group_id,
                            GroupResourceScope.resource_type == "parking_ledger",
                            GroupResourceScope.parking_ledger_id == ledger_id,
                        )
                    )
                    await scope_session.commit()
                    await scope_session.close()
                    limited_direct = await client.get(
                        f"/api/v1/parking-spaces/{space_id}/utility-records",
                        headers=owner_auth,
                    )
                    assert limited_direct.status_code == 404
                    assert limited_direct.json()["error"]["code"] == "RESOURCE_NOT_FOUND"
                    limited_shared = await client.get(
                        f"/api/v1/utility-records/{record_id}/payments",
                        headers=owner_auth,
                    )
                    assert limited_shared.status_code == 404
                    assert limited_shared.json()["error"]["code"] == "RESOURCE_NOT_FOUND"
            finally:
                await outer.rollback()
    finally:
        await engine.dispose()
