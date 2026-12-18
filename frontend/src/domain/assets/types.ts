export type EntityId = string;

export type AssetStatus = "active";

export type FeeSummaryStatus = "none" | "paid" | "overdue";

export type ShopOperationStatus = "vacant" | "operating" | "paused";

export type ParkingOccupancyStatus =
  | "vacant"
  | "reserved"
  | "occupied"
  | "inactive";

export type ParkingDisplayStatus =
  | "vacant"
  | "reserved"
  | "registered"
  | "overdue"
  | "inactive";

export type ParkingLocationType = "underground" | "ground" | "mixed";

export type ParkingSpaceType = "normal" | "tandem" | "accessible" | "mechanical";

export type ParkingMechanicalLevel = "upper" | "middle" | "lower";

export type PermissionCode =
  | "shop.read"
  | "shop.write"
  | "shop.delete"
  | "parking.read"
  | "parking.write"
  | "parking.delete"
  | "statistics.read"
  | "export.execute"
  | "member.manage";

export interface RepositoryScope {
  tenantId: string;
  communityId: string;
}

export interface VersionedEntity {
  id: EntityId;
  tenantId: string;
  communityId: string;
  version: number;
  createdAt: string;
  updatedAt: string;
}

export interface ShopAsset extends VersionedEntity {
  shopNo: string;
  buildingId: string | null;
  buildingName: string | null;
  floor: string;
  buildingArea: number | null;
  businessType: string;
  operationStatus: ShopOperationStatus;
  assetStatus: AssetStatus;
  feeStatus: FeeSummaryStatus;
  relatedPartyCount: number;
  note: string;
  hasHistory: boolean;
  hasOpenItems: boolean;
}

export interface ShopListFilter {
  query?: string;
  buildingId?: string;
  operationStatus?: ShopOperationStatus;
  assetStatus?: AssetStatus;
  feeStatus?: FeeSummaryStatus;
}

export interface ShopUpsertInput {
  shopNo: string;
  buildingId: string | null;
  buildingName: string | null;
  floor: string;
  buildingArea: number | null;
  businessType: string;
  operationStatus: ShopOperationStatus;
  assetStatus: Exclude<AssetStatus, "archived">;
  feeStatus: FeeSummaryStatus;
  note: string;
  version?: number;
}

export interface ParkingZoneConfig {
  zoneCode: string;
  count: number;
}

export interface ParkingFloorConfig {
  floorNo: string;
  zones: ParkingZoneConfig[];
}

export interface ParkingNumberingRule {
  startNo: number;
  padding: number;
}

export interface ParkingLedger extends VersionedEntity {
  ledgerName: string;
  locationType: ParkingLocationType;
  floors: ParkingFloorConfig[];
  numberingRule: ParkingNumberingRule;
  assetStatus: AssetStatus;
  hasHistory: boolean;
  hasOpenItems: boolean;
}

export interface ParkingLedgerSummary extends ParkingLedger {
  totalCount: number;
  registeredCount: number;
  vacantCount: number;
  reservedCount: number;
  overdueCount: number;
}

export interface ParkingLedgerListFilter {
  query?: string;
  locationType?: ParkingLocationType;
  assetStatus?: AssetStatus;
}

export interface ParkingLedgerUpsertInput {
  ledgerName: string;
  locationType: ParkingLocationType;
  floors: ParkingFloorConfig[];
  numberingRule: ParkingNumberingRule;
  assetStatus: Exclude<AssetStatus, "archived">;
  version?: number;
}

export interface ParkingSpace extends VersionedEntity {
  ledgerId: EntityId;
  spaceNo: string;
  floorNo: string;
  zoneCode: string;
  positionOrder: number;
  spaceType: ParkingSpaceType;
  mechanicalLevel: ParkingMechanicalLevel | null;
  occupancyStatus: ParkingOccupancyStatus;
  assetStatus: AssetStatus;
  parkingFeeStatus: FeeSummaryStatus;
  ownerSummary: string;
  vehicleSummary: string;
  note: string;
  hasHistory: boolean;
  hasOpenItems: boolean;
}

export interface ParkingSpaceListFilter {
  ledgerId: EntityId;
  floorNo?: string;
  zoneCode?: string;
  query?: string;
  displayStatus?: ParkingDisplayStatus;
}

/** 车位可写字段。使用状态、费用状态、使用人/车辆摘要、备注都是绑定与账单的派生投影，不能通过这个接口写入。 */
export interface ParkingSpaceUpsertInput {
  spaceNo: string;
  floorNo: string;
  zoneCode: string;
  positionOrder: number;
  spaceType?: ParkingSpaceType;
  mechanicalLevel?: ParkingMechanicalLevel | null;
  version: number;
}

export interface GenerateParkingSpacesInput {
  idempotencyKey: string;
  floors: ParkingFloorConfig[];
  numberingRule: ParkingNumberingRule;
}

export interface GenerateParkingSpacesResult {
  generatedCount: number;
  replayed: boolean;
}

export type ParkingReservationStatus =
  | "active"
  | "cancelled"
  | "completed"
  | "expired";

export interface ParkingReservation {
  id: EntityId;
  parkingSpaceId: EntityId;
  reservedFor: string;
  contact: string | null;
  startsAt: string;
  endsAt: string;
  status: ParkingReservationStatus;
  reason: string | null;
  version: number;
  createdAt: string;
  updatedAt: string;
}

export interface CreateParkingReservationInput {
  reservedFor: string;
  contact: string | null;
  startsAt: string;
  endsAt: string;
  reason: string | null;
  spaceVersion: number;
}

export interface CancelParkingReservationInput {
  version: number;
  spaceVersion: number;
  reason: string;
}

export type ParkingBillStatus =
  | "issued"
  | "partially_paid"
  | "paid"
  | "overdue"
  | "void";

export interface ParkingBill {
  id: EntityId;
  parkingSpaceId: EntityId;
  billingPeriodStart: string;
  billingPeriodEnd: string;
  billingYear: number;
  amountDueCents: number;
  discountCents: number;
  amountPayableCents: number;
  amountPaidCents: number;
  outstandingCents: number;
  dueDate: string;
  status: ParkingBillStatus;
  pricingSnapshot: Record<string, unknown>;
  version: number;
  createdAt: string;
  updatedAt: string;
}

export interface CreateParkingBillInput {
  billingPeriodStart: string;
  billingPeriodEnd: string;
  amountDueCents: number;
  discountCents: number;
  dueDate: string;
  pricingSnapshot?: Record<string, unknown>;
}

export type ParkingBillAction = "void";

export type ParkingPaymentMethod =
  | "cash"
  | "bank_transfer"
  | "wechat"
  | "other";

export interface ParkingPayment {
  id: EntityId;
  billId: EntityId;
  amountCents: number;
  method: ParkingPaymentMethod;
  source: "manual" | "online" | "reversal";
  status: "succeeded" | "failed" | "reversed";
  paidAt: string;
  reversalOfId: string | null;
  reason: string | null;
  createdAt: string;
}

export interface RecordParkingPaymentInput {
  /** 账单乐观锁版本：后端每次缴费/冲正都会自增，写死 1 会让第二次缴费与冲正必失败。 */
  version: number;
  amountCents: number;
  method: ParkingPaymentMethod;
  paidAt: string;
  reason: string | null;
  idempotencyKey: string;
}

export interface ParkingPaymentResult {
  payment: ParkingPayment;
  bill: ParkingBill;
  replayed: boolean;
}

export interface DemoDataSnapshot {
  shops: ShopAsset[];
  parkingLedgers: ParkingLedger[];
  parkingSpaces: ParkingSpace[];
}

export interface AssetRepositoryState extends DemoDataSnapshot {
  idempotencyRecords: Record<string, string>;
}
