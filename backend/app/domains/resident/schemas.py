from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

ResidentAssetType = Literal["property", "shop", "parking"]


class ResidentRoomData(BaseModel):
    room_id: UUID
    building_name: str
    unit_name: str
    display_name: str
    relation_type: str
    area_sqm: Decimal | None
    living_status: str
    status: str


class ResidentShopData(BaseModel):
    shop_id: UUID
    shop_no: str
    building_name: str | None
    floor_no: int
    area_sqm: Decimal
    operation_status: str
    relation_type: str
    status: str


class ResidentParkingData(BaseModel):
    space_id: UUID
    ledger_id: UUID
    ledger_name: str
    space_no: str
    floor_label: str
    zone_name: str
    charging_enabled: bool
    relation_type: str
    status: str


class ResidentVehicleData(BaseModel):
    vehicle_id: UUID
    plate_number: str
    plate_color: str
    vehicle_type: str
    brand: str | None
    linked_assets: list[str]


class ResidentBillData(BaseModel):
    bill_id: UUID
    asset_type: ResidentAssetType
    asset_id: UUID
    asset_label: str
    billing_year: int
    amount_payable_cents: int = Field(ge=0)
    amount_paid_cents: int = Field(ge=0)
    outstanding_cents: int = Field(ge=0)
    due_date: date
    status: str


class ResidentUtilityData(BaseModel):
    record_id: UUID
    asset_type: ResidentAssetType
    asset_id: UUID
    asset_label: str
    utility_type: str
    billing_year: int
    billing_month: int
    usage_amount: Decimal
    amount_payable_cents: int = Field(ge=0)
    amount_paid_cents: int = Field(ge=0)
    outstanding_cents: int = Field(ge=0)
    due_date: date
    status: str


class ResidentMessagePreviewData(BaseModel):
    notification_id: UUID
    title: str
    content_summary: str
    is_read: bool
    created_at: datetime


class ResidentDashboardData(BaseModel):
    subject_name: str
    rooms: list[ResidentRoomData]
    shops: list[ResidentShopData]
    parking_spaces: list[ResidentParkingData]
    vehicles: list[ResidentVehicleData]
    bills: list[ResidentBillData]
    utilities: list[ResidentUtilityData]
    unread_notification_count: int = Field(ge=0)
    message_preview: list[ResidentMessagePreviewData]
    outstanding_cents: int = Field(ge=0)
    relationship_notice: str
