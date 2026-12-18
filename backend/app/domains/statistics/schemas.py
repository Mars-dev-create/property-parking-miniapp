from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.domains.room_features.catalog import RoomFeatureCode, RoomFeatureValueKind

type StatisticsDataType = Literal[
    "all",
    "structure",
    "property_fee",
    "shop",
    "shop_fee",
    "parking",
    "utilities",
]

type StatisticsTrendType = Literal[
    "structure",
    "property_fee",
    "shop",
    "shop_fee",
    "parking",
    "utilities",
]

type StatisticsPaymentType = Literal["property_fee", "shop_fee", "parking_fee", "utilities"]

type StatisticsPaymentStatus = Literal["paid", "overdue", "pending"]
type StatisticsRoomSettlementStatus = Literal["unbilled", "due", "partial", "paid"]

type StatisticsExportKey = Literal[
    "rooms",
    "residents",
    "owners",
    "property_fee_arrears",
    "property_fee_paid",
    "room_utilities",
    "shops",
    "shop_fee_arrears",
    "shop_fee_paid",
    "shop_utilities",
    "parking_spaces",
    "vehicles",
    "annual_parking_fees",
    "parking_utilities",
]

type StatisticsRoomGroupCode = Literal[
    "property_unbilled",
    "property_due",
    "property_partial",
    "property_overdue",
    "property_paid",
    "room_status_pending",
    "care_households",
]


class StatisticsNamedOption(BaseModel):
    id: UUID
    label: str


class StatisticsFilterOptionsData(BaseModel):
    years: list[int]
    buildings: list[StatisticsNamedOption]
    parking_ledgers: list[StatisticsNamedOption]
    data_types: list[StatisticsDataType]
    available_export_keys: list[StatisticsExportKey]


class StructureStatisticsCard(BaseModel):
    key: Literal["structure"] = "structure"
    total_buildings: int
    active_buildings: int
    total_rooms: int


class PropertyFeeBuildingBreakdown(BaseModel):
    building_id: UUID
    building_name: str
    room_count: int
    overdue_households: int


class PropertyFeeStatisticsCard(BaseModel):
    key: Literal["property_fee"] = "property_fee"
    billed_households: int
    paid_households: int
    unpaid_households: int
    overdue_households: int
    overdue_amount: Decimal
    building_breakdown: list[PropertyFeeBuildingBreakdown]


class ShopStatisticsCard(BaseModel):
    key: Literal["shop"] = "shop"
    total_count: int
    leased_count: int

    rate: Decimal


class ShopFeeStatisticsCard(BaseModel):
    key: Literal["shop_fee"] = "shop_fee"
    billed_shops: int
    paid_shops: int
    unpaid_shops: int
    overdue_shops: int
    overdue_amount: Decimal


class ParkingStatisticsCard(BaseModel):
    key: Literal["parking"] = "parking"
    total_count: int
    registered_count: int
    rate: Decimal


class ParkingFeeStatisticsCard(BaseModel):
    key: Literal["parking_fee"] = "parking_fee"
    billed_spaces: int
    paid_spaces: int
    unpaid_spaces: int
    overdue_spaces: int
    overdue_amount: Decimal


class StatisticsSummaryData(BaseModel):
    year: int
    cards: list[
        StructureStatisticsCard
        | PropertyFeeStatisticsCard
        | ShopStatisticsCard
        | ShopFeeStatisticsCard
        | ParkingStatisticsCard
        | ParkingFeeStatisticsCard
    ]


class StructureDashboardCard(BaseModel):
    key: Literal["structure"] = "structure"
    total_buildings: int
    active_buildings: int
    total_rooms: int
    completed_rooms: int
    uncompleted_rooms: int


class UtilityStatisticsCard(BaseModel):
    key: Literal["utilities"] = "utilities"
    amount_payable: Decimal
    amount_paid: Decimal
    arrears_amount: Decimal
    water_amount: Decimal
    electricity_amount: Decimal
    paid_records: int
    overdue_records: int


class UtilityMonthlyTrendPoint(BaseModel):
    month: int
    water_amount: Decimal
    electricity_amount: Decimal


class UtilityMonthlyTrendsData(BaseModel):
    year: int
    has_data: bool
    items: list[UtilityMonthlyTrendPoint]
    scope_note: str | None = None


class StatisticsDashboardData(BaseModel):
    year: int
    selected_month: int | None
    data_type: StatisticsDataType
    selected_building_id: UUID | None
    selected_parking_ledger_id: UUID | None
    cards: list[
        StructureDashboardCard
        | PropertyFeeStatisticsCard
        | ShopStatisticsCard
        | ShopFeeStatisticsCard
        | ParkingStatisticsCard
        | UtilityStatisticsCard
    ]
    utility_trends: UtilityMonthlyTrendsData | None
    utility_source_labels: list[str]


class StatisticsRoomFeatureMetricData(BaseModel):
    code: RoomFeatureCode
    label: str
    value_kind: RoomFeatureValueKind
    unit: str | None
    state: Literal["ready", "empty"] = "ready"
    affected_room_count: int = Field(ge=0)
    object_count: int = Field(ge=0)
    verified_room_count: int = Field(ge=0)
    unregistered_room_count: int = Field(ge=0)
    definition: str


class StatisticsRoomFeaturesSection(BaseModel):
    items: list[StatisticsRoomFeatureMetricData]


class StatisticsRoomFeatureRoomData(BaseModel):
    room_id: UUID
    building_id: UUID
    building_name: str
    unit_id: UUID
    unit_name: str
    room_no: str
    room_display_name: str
    floor_no: int
    quantity: int | None = Field(default=None, ge=1, le=99)
    flag_value: bool | None = None
    verified_at: datetime


class StatisticsRoomFeatureRoomListData(BaseModel):
    feature_code: RoomFeatureCode
    feature_label: str
    value_kind: RoomFeatureValueKind
    unit: str | None
    definition: str
    items: list[StatisticsRoomFeatureRoomData]
    next_cursor: str | None = None
    has_more: bool


class StatisticsRoomGroupRoomData(BaseModel):
    room_id: UUID
    building_id: UUID
    building_name: str
    unit_id: UUID
    unit_name: str
    room_no: str
    room_display_name: str
    floor_no: int
    reason: str
    payment_status: StatisticsRoomSettlementStatus | None = None
    is_overdue: bool = False
    usage_status: str | None = None


class StatisticsRoomGroupRoomListData(BaseModel):
    group_code: StatisticsRoomGroupCode
    group_label: str
    definition: str
    items: list[StatisticsRoomGroupRoomData]
    next_cursor: str | None = None
    has_more: bool


class StatisticsPaymentAnalysisBucket(BaseModel):
    status: StatisticsPaymentStatus
    count: int
    amount: Decimal


class StatisticsPaymentAnalysisData(BaseModel):
    year: int
    payment_type: StatisticsPaymentType
    selected_building_id: UUID | None
    has_data: bool
    total_count: int
    total_amount: Decimal
    items: list[StatisticsPaymentAnalysisBucket]
    scope_note: str | None = None


class StatisticsOverviewData(BaseModel):
    year: int
    selected_building_id: UUID | None
    total_rooms: int
    property_fee_collection_rate: Decimal | None
    registered_parking_spaces: int | None
    occupied_rooms: int
    room_occupancy_rate: Decimal | None
    parking_scope_note: str | None = None
    payment_analysis: StatisticsPaymentAnalysisData | None = None


class PropertyFeeArrearsRow(BaseModel):
    building_name: str
    unit_name: str
    room_name: str
    billing_year: int
    amount_payable: Decimal
    amount_paid: Decimal
    arrears_amount: Decimal
    due_date: date
    status: Literal["unpaid", "overdue"] = "overdue"


class PropertyFeePaidRow(BaseModel):
    building_name: str
    unit_name: str
    room_name: str
    billing_year: int
    amount_payable: Decimal
    amount_paid: Decimal
    arrears_amount: Decimal
    due_date: date
    status: Literal["paid"] = "paid"


class PropertyFeeArrearsItem(PropertyFeeArrearsRow):
    bill_id: UUID
    room_id: UUID


class PropertyFeeArrearsSummary(BaseModel):
    households: int
    amount: Decimal


class PropertyFeeArrearsData(BaseModel):
    year: int
    summary: PropertyFeeArrearsSummary
    items: list[PropertyFeeArrearsItem]
    total: int
    page: int
    page_size: int


class PropertyFeeStatisticsDetailItem(BaseModel):
    bill_id: UUID
    room_id: UUID
    building_name: str
    unit_name: str
    room_name: str
    billing_year: int
    amount_payable: Decimal
    amount_paid: Decimal
    arrears_amount: Decimal
    due_date: date
    status: Literal["paid", "unpaid", "overdue"]


class PropertyFeeStatisticsDetailData(BaseModel):
    items: list[PropertyFeeStatisticsDetailItem]
    total: int
    page: int
    page_size: int


class PropertyFeeTrendPoint(BaseModel):
    month: int
    amount_payable: Decimal
    amount_paid: Decimal
    arrears_amount: Decimal


class PropertyFeeTrendsData(BaseModel):
    year: int
    has_data: bool = False
    items: list[PropertyFeeTrendPoint]
    scope_note: str | None = None


class StatisticsTrendSeries(BaseModel):
    key: str
    label: str


class StatisticsTrendItem(BaseModel):
    month: int
    values: dict[str, Decimal]


class StatisticsTrendsData(BaseModel):
    trend_type: StatisticsTrendType
    year: int
    has_data: bool
    series: list[StatisticsTrendSeries]
    items: list[StatisticsTrendItem]
    scope_note: str | None = None


class RoomUtilityTrendPoint(BaseModel):
    month: int
    amount_payable: Decimal
    amount_paid: Decimal
    arrears_amount: Decimal


class RoomUtilityTrendsData(BaseModel):
    year: int
    items: list[RoomUtilityTrendPoint]


class ShopOccupancyStatistics(BaseModel):
    total_count: int
    leased_count: int
    rate: Decimal


class ParkingOccupancyStatistics(BaseModel):
    total_count: int
    registered_count: int
    rate: Decimal


class OccupancyStatisticsData(BaseModel):
    shop: ShopOccupancyStatistics
    parking_space: ParkingOccupancyStatistics


class ShopFeeArrearsRow(BaseModel):
    building_name: str
    shop_no: str
    floor_no: int | None
    billing_year: int
    amount_payable: Decimal
    amount_paid: Decimal
    arrears_amount: Decimal
    due_date: date
    status: Literal["overdue"] = "overdue"


class ShopFeePaidRow(BaseModel):
    building_name: str
    shop_no: str
    floor_no: int | None
    billing_year: int
    amount_payable: Decimal
    amount_paid: Decimal
    arrears_amount: Decimal
    due_date: date
    status: Literal["paid"] = "paid"


class ShopFeeArrearsItem(ShopFeeArrearsRow):
    bill_id: UUID
    shop_id: UUID


class ShopFeeArrearsSummary(BaseModel):
    shops: int
    amount: Decimal


class ShopFeeArrearsData(BaseModel):
    year: int
    summary: ShopFeeArrearsSummary
    items: list[ShopFeeArrearsItem]
    total: int
    page: int
    page_size: int


class ShopFeeStatisticsDetailItem(BaseModel):
    bill_id: UUID
    shop_id: UUID
    building_name: str
    shop_no: str
    floor_no: int | None
    billing_year: int
    amount_payable: Decimal
    amount_paid: Decimal
    arrears_amount: Decimal
    due_date: date
    status: Literal["paid", "unpaid", "overdue"]


class ShopFeeStatisticsDetailData(BaseModel):
    items: list[ShopFeeStatisticsDetailItem]
    total: int
    page: int
    page_size: int


class ShopFeeTrendPoint(BaseModel):
    month: int
    amount_payable: Decimal
    amount_paid: Decimal
    arrears_amount: Decimal


class ShopFeeTrendsData(BaseModel):
    year: int
    has_data: bool = False
    items: list[ShopFeeTrendPoint]
    scope_note: str | None = None


class RoomExportRow(BaseModel):
    building_name: str
    unit_name: str
    floor_no: int
    room_no: str
    display_name: str
    area_sqm: Decimal | None
    status: str
    living_status: str
    customer_nature: str
    customer_type: str
    room_tags: list[str] = Field(default_factory=list)


class RoomUtilityExportRow(BaseModel):
    building_name: str
    unit_name: str
    floor_no: int
    room_no: str
    billing_year: int
    billing_month: int
    utility_type: Literal["water", "electricity"]
    previous_reading: Decimal
    current_reading: Decimal
    usage_amount: Decimal
    unit_price: Decimal
    amount_payable: Decimal
    amount_paid: Decimal
    outstanding_amount: Decimal
    due_date: date
    reading_status: Literal["issued"] = "issued"
    payment_status: Literal["unpaid", "partially_paid", "paid"]


class ResidentExportRow(BaseModel):
    building_name: str
    unit_name: str
    floor_no: int
    room_no: str
    display_name: str
    resident_name: str
    relation_type: str
    phone_number: str
    person_status: str
    source: str
    started_at: datetime


class OwnerExportRow(ResidentExportRow):
    relation_type: Literal["primary_owner", "co_owner"]


class ShopExportRow(BaseModel):
    building_name: str
    shop_no: str
    floor_no: int | None
    area_sqm: Decimal | None
    business_type: str
    operation_status: str
    status: str


class ShopStatisticsDetailData(BaseModel):
    items: list[ShopExportRow]
    total: int
    page: int
    page_size: int


class RoomStatisticsDetailData(BaseModel):
    items: list[RoomExportRow]
    total: int
    page: int
    page_size: int


class ShopUtilityExportRow(BaseModel):
    building_name: str
    shop_no: str
    floor_no: int | None
    billing_year: int
    billing_month: int
    utility_type: Literal["water", "electricity"]
    previous_reading: Decimal
    current_reading: Decimal
    usage_amount: Decimal
    unit_price: Decimal
    amount_payable: Decimal
    amount_paid: Decimal
    outstanding_amount: Decimal
    due_date: date
    reading_status: Literal["issued"] = "issued"
    payment_status: Literal["unpaid", "partially_paid", "paid"]


class ParkingSpaceExportRow(BaseModel):
    ledger_name: str
    location_type: str
    space_no: str
    floor_no: int
    zone_code: str | None
    space_type: str
    charging_capability: str
    occupancy_status: str
    status: str


class ParkingStatisticsDetailData(BaseModel):
    items: list[ParkingSpaceExportRow]
    total: int
    page: int
    page_size: int


class UtilityStatisticsDetailItem(BaseModel):
    record_id: UUID
    asset_type: Literal["room", "shop", "parking"]
    asset_name: str
    billing_month: int
    utility_type: Literal["water", "electricity"]
    amount_payable: Decimal
    amount_paid: Decimal
    arrears_amount: Decimal
    due_date: date
    status: Literal["paid", "unpaid", "partially_paid"]


class UtilityStatisticsDetailData(BaseModel):
    items: list[UtilityStatisticsDetailItem]
    total: int
    page: int
    page_size: int


class VehicleExportRow(BaseModel):
    building_name: str
    unit_name: str
    floor_no: int
    room_no: str
    display_name: str
    plate_number: str
    plate_color: str
    vehicle_type: str
    brand: str | None
    relation_type: str
    source: str
    started_at: datetime


class AnnualParkingFeeExportRow(BaseModel):
    ledger_name: str
    space_no: str
    floor_no: int
    zone_code: str | None
    billing_year: int
    amount_payable: Decimal
    amount_paid: Decimal
    arrears_amount: Decimal
    due_date: date
    status: Literal["paid", "unpaid", "overdue"]


class UnassignedParkingUtilityExportRow(BaseModel):
    ledger_name: str
    space_no: str
    floor_no: int
    zone_code: str | None
    billing_year: int
    billing_month: int
    utility_type: Literal["water", "electricity"]
    previous_reading: Decimal
    current_reading: Decimal
    usage_amount: Decimal
    unit_price: Decimal
    amount_payable: Decimal
    amount_paid: Decimal
    outstanding_amount: Decimal
    due_date: date
    reading_status: Literal["issued"] = "issued"
    payment_status: Literal["unpaid", "partially_paid", "paid"]
