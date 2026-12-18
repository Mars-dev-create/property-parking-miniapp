from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.domains.buildings.postgres_repository import PostgresBuildingRepository
from app.domains.buildings.schemas import (
    UpdateBuildingRequest,
    UpdateRoomRequest,
)
from app.domains.buildings.service import build_building_action_fingerprint
from app.models.billing import PropertyFeeBill


def _property_bill(*, status: str, paid: int = 0, due_date: date) -> PropertyFeeBill:
    return PropertyFeeBill(
        id=uuid4(),
        tenant_id=uuid4(),
        community_id=uuid4(),
        room_id=uuid4(),
        billing_period_start=date(2026, 1, 1),
        billing_period_end=date(2026, 12, 31),
        billing_year=2026,
        amount_due_cents=10000,
        discount_amount_cents=0,
        amount_payable_cents=10000,
        amount_paid_cents=paid,
        due_date=due_date,
        status=status,
        pricing_snapshot={},
    )


def test_room_grid_billing_status_uses_bill_lifecycle_only() -> None:
    assert (
        PostgresBuildingRepository._room_billing_status(
            bill=None,
            today=date(2026, 8, 15),
        )
        == "not_created"
    )
    assert (
        PostgresBuildingRepository._room_billing_status(
            bill=_property_bill(status="issued", due_date=date(2026, 12, 31)),
            today=date(2026, 8, 15),
        )
        == "unpaid"
    )
    assert (
        PostgresBuildingRepository._room_billing_status(
            bill=_property_bill(status="partially_paid", paid=4000, due_date=date(2026, 12, 31)),
            today=date(2026, 8, 15),
        )
        == "partially_paid"
    )
    overdue_bill = _property_bill(status="issued", due_date=date(2026, 1, 31))
    today = date(2026, 8, 15)
    assert (
        PostgresBuildingRepository._room_billing_status(bill=overdue_bill, today=today) == "unpaid"
    )
    assert PostgresBuildingRepository._room_bill_is_overdue(bill=overdue_bill, today=today) is True
    partial_overdue = _property_bill(
        status="partially_paid",
        paid=4000,
        due_date=date(2026, 1, 31),
    )
    assert (
        PostgresBuildingRepository._room_billing_status(bill=partial_overdue, today=today)
        == "partially_paid"
    )
    assert (
        PostgresBuildingRepository._room_bill_is_overdue(bill=partial_overdue, today=today) is True
    )
    paid_bill = _property_bill(status="paid", paid=10000, due_date=date(2026, 1, 31))
    assert PostgresBuildingRepository._room_billing_status(bill=paid_bill, today=today) == "paid"
    assert PostgresBuildingRepository._room_bill_is_overdue(bill=paid_bill, today=today) is False
    due_today = _property_bill(status="issued", due_date=today)
    assert PostgresBuildingRepository._room_bill_is_overdue(bill=due_today, today=today) is False
    assert PostgresBuildingRepository._summarize_room_billing(
        bills=[overdue_bill, partial_overdue],
        today=today,
    ) == ("partially_paid", True)


def test_update_building_normalizes_name_and_requires_version() -> None:
    payload = UpdateBuildingRequest(name="  2号   楼 ", version=3)

    assert payload.name == "2号 楼"
    assert payload.version == 3


def test_building_action_fingerprint_binds_resource_action_version_and_body() -> None:
    resource_id = uuid4()
    first = build_building_action_fingerprint(
        resource_id=resource_id,
        action="building.update",
        payload={"name": "2号楼", "version": 1},
    )
    replay = build_building_action_fingerprint(
        resource_id=resource_id,
        action="building.update",
        payload={"version": 1, "name": "2号楼"},
    )
    changed = build_building_action_fingerprint(
        resource_id=resource_id,
        action="building.update",
        payload={"name": "2号楼", "version": 2},
    )

    assert first == replay
    assert first != changed


def test_room_update_normalizes_formal_attributes() -> None:
    payload = UpdateRoomRequest(
        version=2,
        room_no=" 4a ",
        area_sqm=Decimal("98.50"),
        living_status="long_stay",
        room_tags=[" 老人 ", "重点   关注"],
        usage_purpose="self_use",
        customer_nature_score=4,
        customer_type="B",
    )

    assert payload.room_no == "4A"
    assert payload.area_sqm == Decimal("98.50")
    assert payload.room_tags == ["老人", "重点 关注"]
    assert payload.customer_nature_score == 4
    assert payload.customer_type == "B"


def test_room_update_rejects_empty_change_and_duplicate_tags() -> None:
    with pytest.raises(ValidationError):
        UpdateRoomRequest(version=1)
    with pytest.raises(ValidationError):
        UpdateRoomRequest(version=1, room_tags=["老人", "老人"])
    with pytest.raises(ValidationError):
        UpdateRoomRequest(version=1, customer_nature_score=6)
    with pytest.raises(ValidationError):
        UpdateRoomRequest(version=1, customer_type="E")
    with pytest.raises(ValidationError):
        UpdateRoomRequest(version=1, owner_voice="x" * 501)


def test_room_update_normalizes_owner_voice() -> None:
    payload = UpdateRoomRequest(version=2, owner_voice="  电梯异响  ")
    assert payload.owner_voice == "电梯异响"
