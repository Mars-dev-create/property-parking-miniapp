import os
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.auth import get_session_token_manager
from app.domains.identity.security import SessionTokenManager
from app.infrastructure.database import get_session
from app.main import create_app
from app.models.billing import PropertyFeeBill
from app.models.identity_organization import Session

from .test_parking_api import _create_actor
from .test_statistics_room_features import _create_room


def _property_bill(
    *,
    tenant_id,
    community_id,
    room_id,
    billing_year: int,
    amount_payable_cents: int,
    amount_paid_cents: int,
    due_date: date,
    status: str,
    issued_at: datetime,
) -> PropertyFeeBill:
    return PropertyFeeBill(
        id=uuid4(),
        tenant_id=tenant_id,
        community_id=community_id,
        room_id=room_id,
        billing_period_start=date(billing_year, 1, 1),
        billing_period_end=date(billing_year, 1, 31),
        billing_year=billing_year,
        amount_due_cents=amount_payable_cents,
        discount_amount_cents=0,
        amount_payable_cents=amount_payable_cents,
        amount_paid_cents=amount_paid_cents,
        due_date=due_date,
        status=status,
        pricing_snapshot={},
        issued_at=issued_at,
    )


@pytest.mark.anyio
async def test_room_group_overdue_counts_previous_years_and_partial_balance() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for statistics room group checks")
    engine = create_async_engine(database_url, pool_pre_ping=True)
    manager = SessionTokenManager(
        hash_key=SecretStr("statistics-room-group-session-key-at-least-32")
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
                headers = await _create_actor(
                    setup,
                    manager=manager,
                    role_code="OWNER",
                    plan_code="PROFESSIONAL",
                    label="账期分组负责人",
                )
                owner_session = await setup.scalar(
                    select(Session).where(
                        Session.access_token_hash
                        == manager.hash_token(
                            SecretStr(headers["Authorization"].removeprefix("Bearer "))
                        )
                    )
                )
                assert owner_session is not None
                tenant_id = owner_session.tenant_id
                community_id = owner_session.community_id
                assert tenant_id is not None and community_id is not None
                now = datetime.now(UTC)
                current_year = now.year
                previous_year = current_year - 1

                overdue_room = await _create_room(
                    setup,
                    tenant_id=tenant_id,
                    community_id=community_id,
                    building_name="账期A栋",
                    room_no="101",
                    display_name="账期A-101",
                )
                current_due_room = await _create_room(
                    setup,
                    tenant_id=tenant_id,
                    community_id=community_id,
                    building_name="账期A栋",
                    room_no="102",
                    display_name="账期A-102",
                    position_order=2,
                )
                current_paid_room = await _create_room(
                    setup,
                    tenant_id=tenant_id,
                    community_id=community_id,
                    building_name="账期A栋",
                    room_no="103",
                    display_name="账期A-103",
                    position_order=3,
                )
                setup.add_all(
                    [
                        _property_bill(
                            tenant_id=tenant_id,
                            community_id=community_id,
                            room_id=overdue_room.id,
                            billing_year=previous_year,
                            amount_payable_cents=100_000,
                            amount_paid_cents=40_000,
                            due_date=date(previous_year, 1, 31),
                            status="partially_paid",
                            issued_at=now - timedelta(days=400),
                        ),
                        _property_bill(
                            tenant_id=tenant_id,
                            community_id=community_id,
                            room_id=current_due_room.id,
                            billing_year=current_year,
                            amount_payable_cents=50_000,
                            amount_paid_cents=0,
                            due_date=now.date() + timedelta(days=20),
                            status="issued",
                            issued_at=now,
                        ),
                        _property_bill(
                            tenant_id=tenant_id,
                            community_id=community_id,
                            room_id=current_paid_room.id,
                            billing_year=current_year,
                            amount_payable_cents=60_000,
                            amount_paid_cents=60_000,
                            due_date=now.date() - timedelta(days=10),
                            status="paid",
                            issued_at=now - timedelta(days=40),
                        ),
                    ]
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
                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    overdue = await client.get(
                        "/api/v1/statistics/room-groups/property_overdue/rooms",
                        headers=headers,
                        params={"year": current_year},
                    )
                    assert overdue.status_code == 200
                    overdue_items = overdue.json()["data"]["items"]
                    assert [item["room_id"] for item in overdue_items] == [str(overdue_room.id)]
                    assert overdue_items[0]["is_overdue"] is True
                    assert overdue_items[0]["payment_status"] == "unbilled"

                    due = await client.get(
                        "/api/v1/statistics/room-groups/property_due/rooms",
                        headers=headers,
                        params={"year": current_year},
                    )
                    assert due.status_code == 200
                    assert [item["room_id"] for item in due.json()["data"]["items"]] == [
                        str(current_due_room.id)
                    ]

                    paid = await client.get(
                        "/api/v1/statistics/room-groups/property_paid/rooms",
                        headers=headers,
                        params={"year": current_year},
                    )
                    assert paid.status_code == 200
                    assert [item["room_id"] for item in paid.json()["data"]["items"]] == [
                        str(current_paid_room.id)
                    ]
            finally:
                await outer.rollback()
    finally:
        await engine.dispose()
