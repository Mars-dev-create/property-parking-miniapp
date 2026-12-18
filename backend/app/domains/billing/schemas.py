from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

PricingMethod = Literal["fixed", "area", "custom"]
ConflictPolicy = Literal["abort", "skip", "overwrite"]
BillStatus = Literal["issued", "partially_paid", "paid", "overdue", "void"]
PropertyBillSettlementStatus = Literal["issued", "partially_paid", "paid", "void"]
ParkingBillType = Literal["management_fee", "rent"]
PaymentMethod = Literal["cash", "bank_transfer", "wechat", "other"]
PaymentStatus = Literal["succeeded", "reversed"]
PropertyBillPreviewIssueReason = Literal["existing_bill", "missing_area"]
ParkingBillPreviewIssueReason = Literal["existing_bill"]


class CustomRoomAmount(BaseModel):
    room_id: UUID
    amount_due: Decimal = Field(gt=Decimal("0"), max_digits=12, decimal_places=2)
    discount_amount: Decimal = Field(
        default=Decimal("0"),
        ge=Decimal("0"),
        max_digits=12,
        decimal_places=2,
    )

    @model_validator(mode="after")
    def validate_discount(self) -> Self:
        if self.discount_amount > self.amount_due:
            raise ValueError("discount amount must not exceed amount due")
        return self


class GeneratePropertyBillsRequest(BaseModel):
    billing_period_start: date
    billing_period_end: date
    pricing_method: PricingMethod
    # 已有账单时的处理策略：
    # abort     = 默认，整批回滚并报冲突（原行为）
    # skip      = 跳过已有月份，只生成缺失的，返回实际生成/跳过数
    # overwrite = 已有账单作废后按新金额重建
    conflict_policy: ConflictPolicy = "abort"
    fixed_amount: Decimal | None = Field(
        default=None,
        gt=Decimal("0"),
        max_digits=12,
        decimal_places=2,
    )
    unit_price: Decimal | None = Field(
        default=None,
        gt=Decimal("0"),
        max_digits=12,
        decimal_places=2,
    )
    discount_amount: Decimal = Field(
        default=Decimal("0"),
        ge=Decimal("0"),
        max_digits=12,
        decimal_places=2,
    )
    custom_amounts: list[CustomRoomAmount] = Field(default_factory=list, max_length=5000)
    building_id: UUID | None = None
    unit_id: UUID | None = None
    room_id: UUID | None = None

    @model_validator(mode="after")
    def validate_pricing(self) -> Self:
        if self.billing_period_start.day != 1 or self.billing_period_end.day != 1:
            raise ValueError("property fee periods must use the first day of a month")
        if self.billing_period_end < self.billing_period_start:
            raise ValueError("property fee period end must not be before start")
        scope_count = sum(
            value is not None for value in (self.building_id, self.unit_id, self.room_id)
        )
        if scope_count > 1:
            raise ValueError("only one building, unit or room filter may be supplied")
        if self.pricing_method == "fixed":
            if self.fixed_amount is None or self.unit_price is not None or self.custom_amounts:
                raise ValueError("fixed pricing requires fixed_amount only")
            if self.discount_amount > self.fixed_amount:
                raise ValueError("discount amount must not exceed fixed amount")
        elif self.pricing_method == "area":
            if self.unit_price is None or self.fixed_amount is not None or self.custom_amounts:
                raise ValueError("area pricing requires unit_price only")
        else:
            if self.fixed_amount is not None or self.unit_price is not None:
                raise ValueError("custom pricing cannot include fixed_amount or unit_price")
            if not self.custom_amounts:
                raise ValueError("custom pricing requires at least one room amount")
            if scope_count:
                raise ValueError("custom pricing uses custom room ids instead of scope filters")
            room_ids = [item.room_id for item in self.custom_amounts]
            if len(room_ids) != len(set(room_ids)):
                raise ValueError("custom room amounts must not contain duplicate rooms")
        return self


class GenerateShopBillRequest(BaseModel):
    shop_id: UUID
    billing_year: int = Field(ge=2000, le=2100)
    start_month: int = Field(default=1, ge=1, le=12)
    end_year: int | None = Field(default=None, ge=2000, le=2100)
    end_month: int = Field(default=12, ge=1, le=12)
    pricing_method: PricingMethod
    fixed_amount: Decimal | None = Field(
        default=None,
        gt=Decimal("0"),
        max_digits=12,
        decimal_places=2,
    )
    unit_price: Decimal | None = Field(
        default=None,
        gt=Decimal("0"),
        max_digits=12,
        decimal_places=2,
    )
    custom_amount: Decimal | None = Field(
        default=None,
        gt=Decimal("0"),
        max_digits=12,
        decimal_places=2,
    )
    discount_amount: Decimal = Field(
        default=Decimal("0"),
        ge=Decimal("0"),
        max_digits=12,
        decimal_places=2,
    )
    due_date: date

    @model_validator(mode="after")
    def validate_pricing(self) -> Self:
        if self.end_year is None:
            self.end_year = self.billing_year
        if (self.end_year, self.end_month) < (self.billing_year, self.start_month):
            raise ValueError("billing period end must not be before start")
        if self.pricing_method == "fixed":
            if (
                self.fixed_amount is None
                or self.unit_price is not None
                or self.custom_amount is not None
            ):
                raise ValueError("fixed pricing requires fixed_amount only")
            amount_due = self.fixed_amount
        elif self.pricing_method == "area":
            if (
                self.unit_price is None
                or self.fixed_amount is not None
                or self.custom_amount is not None
            ):
                raise ValueError("area pricing requires unit_price only")
            amount_due = None
        else:
            if (
                self.custom_amount is None
                or self.fixed_amount is not None
                or self.unit_price is not None
            ):
                raise ValueError("custom pricing requires custom_amount only")
            amount_due = self.custom_amount
        if amount_due is not None and self.discount_amount > amount_due:
            raise ValueError("discount amount must not exceed amount due")
        return self


class GenerateParkingBillsRequest(BaseModel):
    ledger_id: UUID
    space_ids: list[UUID] = Field(default_factory=list, max_length=1000)
    billing_period_start: date
    billing_period_end: date
    fixed_amount: Decimal = Field(
        gt=Decimal("0"),
        max_digits=12,
        decimal_places=2,
    )
    discount_amount: Decimal = Field(
        default=Decimal("0"),
        ge=Decimal("0"),
        max_digits=12,
        decimal_places=2,
    )
    bill_type: ParkingBillType = "management_fee"
    due_date: date

    @model_validator(mode="after")
    def validate_period_and_pricing(self) -> Self:
        if self.billing_period_end < self.billing_period_start:
            raise ValueError("billing period end must not precede start")
        if self.billing_period_end.year != self.billing_period_start.year:
            raise ValueError("parking billing period must stay within one calendar year")
        if self.due_date < self.billing_period_start:
            raise ValueError("due date must not precede billing period start")
        if self.discount_amount > self.fixed_amount:
            raise ValueError("discount amount must not exceed fixed amount")
        if len(self.space_ids) != len(set(self.space_ids)):
            raise ValueError("parking space ids must not contain duplicates")
        return self


class BillActionRequest(BaseModel):
    version: int = Field(ge=1)


class BillRiskActionRequest(BaseModel):
    version: int = Field(ge=1)
    reason: str = Field(min_length=2, max_length=500)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        normalized = re.sub(r"\s+", " ", value.strip())
        if len(normalized) < 2:
            raise ValueError("risk action reason must contain at least 2 characters")
        return normalized


class RecordPaymentRequest(BaseModel):
    version: int = Field(ge=1)
    amount: Decimal = Field(gt=Decimal("0"), max_digits=12, decimal_places=2)
    method: PaymentMethod
    paid_at: datetime
    proof_file_id: UUID | None = None

    @field_validator("paid_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("paid_at must include timezone")
        return value


class ReversePaymentRequest(BaseModel):
    bill_version: int = Field(ge=1)
    reason: str = Field(min_length=2, max_length=500)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        normalized = re.sub(r"\s+", " ", value.strip())
        if len(normalized) < 2:
            raise ValueError("reversal reason must contain at least 2 characters")
        return normalized


class PropertyBillData(BaseModel):
    bill_id: UUID
    room_id: UUID
    billing_year: int
    billing_period_start: date
    billing_period_end: date
    amount_due: Decimal
    discount_amount: Decimal
    amount_payable: Decimal
    amount_paid: Decimal
    outstanding_amount: Decimal
    due_date: date
    status: PropertyBillSettlementStatus
    is_overdue: bool
    pricing_snapshot: dict[str, object]
    version: int
    issued_at: datetime | None


class GeneratePropertyBillsData(BaseModel):
    batch_id: UUID
    created_count: int
    items: list[PropertyBillData]
    idempotency_replayed: bool = False
    # conflict_policy 的执行结果：skip 模式下 skipped_count 记录被跳过的户号月数，
    # overwrite 模式下 voided_count 记录作废重建的原账单数。abort 时两者恒为 0。
    skipped_count: int = 0
    voided_count: int = 0
    skipped_periods: list[str] = Field(default_factory=list)


class PropertyBillPreviewIssueData(BaseModel):
    room_id: UUID
    display_name: str
    reasons: list[PropertyBillPreviewIssueReason] = Field(min_length=1)


class PropertyBillPreviewLineData(BaseModel):
    room_id: UUID
    display_name: str
    amount_due: Decimal | None
    discount_amount: Decimal | None
    amount_payable: Decimal | None
    reasons: list[PropertyBillPreviewIssueReason] = Field(default_factory=list)


class PreviewPropertyBillsData(BaseModel):
    billing_period_start: date
    billing_period_end: date
    target_count: int
    ready_count: int
    existing_bill_count: int
    missing_area_count: int
    can_generate: bool
    amount_due: Decimal | None
    discount_amount: Decimal | None
    amount_payable: Decimal | None
    issues: list[PropertyBillPreviewIssueData]
    issues_truncated: bool
    lines: list[PropertyBillPreviewLineData]
    lines_truncated: bool


class ShopBillData(BaseModel):
    bill_id: UUID
    shop_id: UUID
    billing_year: int
    billing_period_start: date
    billing_period_end: date
    amount_due: Decimal
    discount_amount: Decimal
    amount_payable: Decimal
    amount_paid: Decimal
    outstanding_amount: Decimal
    due_date: date
    status: BillStatus
    pricing_snapshot: dict[str, object]
    version: int
    issued_at: datetime | None


class ParkingBillData(BaseModel):
    bill_id: UUID
    ledger_id: UUID
    space_id: UUID
    billing_year: int
    billing_period_start: date
    billing_period_end: date
    amount_due: Decimal
    discount_amount: Decimal
    amount_payable: Decimal
    amount_paid: Decimal
    outstanding_amount: Decimal
    due_date: date
    bill_type: ParkingBillType
    status: BillStatus
    pricing_snapshot: dict[str, object]
    version: int
    issued_at: datetime | None


class ParkingBillPreviewIssueData(BaseModel):
    space_id: UUID
    space_no: str
    reasons: list[ParkingBillPreviewIssueReason] = Field(min_length=1)


class PreviewParkingBillsData(BaseModel):
    ledger_id: UUID
    billing_period_start: date
    billing_period_end: date
    target_count: int
    ready_count: int
    existing_bill_count: int
    can_generate: bool
    amount_due: Decimal
    discount_amount: Decimal
    amount_payable: Decimal
    issues: list[ParkingBillPreviewIssueData]
    issues_truncated: bool


class GenerateShopBillData(BaseModel):
    batch_id: UUID
    created_count: Literal[1]
    items: list[ShopBillData]
    idempotency_replayed: bool = False


class GenerateParkingBillsData(BaseModel):
    batch_id: UUID
    created_count: int
    items: list[ParkingBillData]
    idempotency_replayed: bool = False


class ShopBillsData(BaseModel):
    shop_id: UUID
    items: list[ShopBillData]
    total: int


class ParkingBillsData(BaseModel):
    space_id: UUID
    items: list[ParkingBillData]
    total: int


class RoomBillsData(BaseModel):
    room_id: UUID
    items: list[PropertyBillData]
    total: int


class PaymentData(BaseModel):
    payment_id: UUID
    bill_id: UUID
    amount: Decimal
    method: PaymentMethod
    source: Literal["manual", "reversal"]
    status: PaymentStatus
    paid_at: datetime
    operator_member_id: UUID
    reason: str | None
    proof_file_id: UUID | None
    reverses_payment_id: UUID | None
    version: int


class PaymentProofData(BaseModel):
    proof_file_id: UUID
    original_name: str
    content_type: Literal["image/jpeg", "image/png", "application/pdf"]
    size_bytes: int
    sha256: str
    created_at: datetime
    idempotency_replayed: bool = False


class PaymentMutationData(BaseModel):
    bill: PropertyBillData
    payment: PaymentData
    idempotency_replayed: bool = False


class ShopPaymentMutationData(BaseModel):
    bill: ShopBillData
    payment: PaymentData
    idempotency_replayed: bool = False


class ParkingPaymentMutationData(BaseModel):
    bill: ParkingBillData
    payment: PaymentData
    idempotency_replayed: bool = False


class BillPaymentsData(BaseModel):
    bill_id: UUID
    items: list[PaymentData]
    total: int


FeeRuleScope = Literal["community", "building", "room"]
FeeRuleStatus = Literal["active", "inactive"]


class CreatePropertyFeeRuleRequest(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    scope_type: FeeRuleScope
    building_id: UUID | None = None
    room_id: UUID | None = None
    expression: str = Field(min_length=1, max_length=500)
    effective_from: date
    status: FeeRuleStatus = "active"

    @model_validator(mode="after")
    def validate_rule(self) -> Self:
        from app.domains.billing.formula import FormulaError, validate_formula

        if self.scope_type == "community" and (self.building_id or self.room_id):
            raise ValueError("小区级公式不能指定楼栋或户号")
        if self.scope_type == "building" and (self.building_id is None or self.room_id):
            raise ValueError("楼栋级公式必须且只能指定楼栋")
        if self.scope_type == "room" and (self.room_id is None or self.building_id):
            raise ValueError("户号级公式必须且只能指定户号")
        try:
            validate_formula(self.expression)
        except FormulaError as error:
            raise ValueError(str(error)) from error
        return self


class UpdatePropertyFeeRuleRequest(BaseModel):
    version: int = Field(ge=1)
    name: str | None = Field(default=None, min_length=1, max_length=50)
    expression: str | None = Field(default=None, min_length=1, max_length=500)
    effective_from: date | None = None
    status: FeeRuleStatus | None = None

    @model_validator(mode="after")
    def validate_expression(self) -> Self:
        if self.expression is None:
            return self
        from app.domains.billing.formula import FormulaError, validate_formula

        try:
            validate_formula(self.expression)
        except FormulaError as error:
            raise ValueError(str(error)) from error
        return self


class PropertyFeeRuleData(BaseModel):
    rule_id: UUID
    scope_type: FeeRuleScope
    building_id: UUID | None
    room_id: UUID | None
    name: str
    expression: str
    status: FeeRuleStatus
    effective_from: date
    version: int
    created_at: datetime
    updated_at: datetime


class PropertyFeeRuleListData(BaseModel):
    items: list[PropertyFeeRuleData]


class PreviewPropertyFeeRuleRequest(BaseModel):
    expression: str = Field(min_length=1, max_length=500)
    room_ids: list[UUID] = Field(min_length=1, max_length=500)
    unit_price: Decimal | None = Field(
        default=None, gt=Decimal("0"), max_digits=12, decimal_places=2
    )
    fixed_amount: Decimal | None = Field(
        default=None, ge=Decimal("0"), max_digits=12, decimal_places=2
    )
    shared_amount: Decimal | None = Field(
        default=None, ge=Decimal("0"), max_digits=12, decimal_places=2
    )
    months: int = Field(default=1, ge=1, le=120)

    @model_validator(mode="after")
    def validate_preview_expression(self) -> Self:
        from app.domains.billing.formula import FormulaError, validate_formula

        try:
            validate_formula(self.expression)
        except FormulaError as error:
            raise ValueError(str(error)) from error
        return self


class PreviewPropertyFeeRuleLineData(BaseModel):
    room_id: UUID
    display_name: str
    area_sqm: Decimal | None
    amount_due: Decimal | None
    issue: Literal["missing_area", "missing_value"] | None = None


class PreviewPropertyFeeRuleData(BaseModel):
    lines: list[PreviewPropertyFeeRuleLineData]
    total_amount_due: Decimal
    issues: list[str]


class DeletePropertyFeeRuleRequest(BaseModel):
    version: int = Field(ge=1)


# ---- 跨年欠费合并缴纳 ----


class SettleRoomArrearsRequest(BaseModel):
    """按户号一次性结清全部欠费。

    不传 amount 表示「全部欠费」，服务端按账期从早到晚自动分配；
    传 amount 时必须是正数，且不得超过全部欠费总额。
    proof_files 按账单顺序一一对应：第 N 张账单用第 N 个凭证，
    不传或长度不足时对应账单不带凭证。
    """

    method: PaymentMethod
    paid_at: datetime
    amount: Decimal | None = Field(default=None, gt=Decimal("0"), max_digits=12, decimal_places=2)
    proof_files: list[UUID] = Field(default_factory=list, max_length=500)
    note: str = Field(default="", max_length=500)

    @field_validator("paid_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("paid_at must include timezone")
        return value


class SettleRoomArrearsLineData(BaseModel):
    bill_id: UUID
    billing_period_start: date
    billing_period_end: date
    amount_cents: int
    paid_cents_before: int
    paid_cents_after: int
    payment_id: UUID
    proof_file_id: UUID | None = None


class SettleRoomArrearsData(BaseModel):
    batch_id: UUID
    room_id: UUID
    total_amount: Decimal
    allocated_amount: Decimal
    bill_count: int
    lines: list[SettleRoomArrearsLineData]
    idempotency_replayed: bool = False