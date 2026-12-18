import { withQuery } from "@/api/query";
import { request } from "@/api/request";
import { ApiClientError } from "@/api/response";
import type { ApiRequester } from "@/api/transport";
import type {
  ParkingLedgerDetailData,
  ParkingLedgerGenerationData,
  ParkingLedgerLayoutData,
  ParkingLedgerListData,
  ParkingSpaceDetailData,
  ParkingSpaceWithUsage,
} from "@/services/parking";
import type {
  BillPaymentsData,
  ParkingBillData as ServiceParkingBillData,
  ParkingBillWithType,
  ParkingBillsData,
  PaymentData,
} from "@/services/billing";
import { AssetDomainError } from "@/domain/assets/errors";
import type {
  AssetStatus,
  CancelParkingReservationInput,
  CreateParkingBillInput,
  CreateParkingReservationInput,
  DemoDataSnapshot,
  GenerateParkingSpacesInput,
  GenerateParkingSpacesResult,
  ParkingFloorConfig,
  ParkingBill,
  ParkingBillAction,
  ParkingBillStatus,
  ParkingLedger,
  ParkingLedgerListFilter,
  ParkingLedgerSummary,
  ParkingLedgerUpsertInput,
  ParkingLocationType,
  ParkingMechanicalLevel,
  ParkingNumberingRule,
  ParkingOccupancyStatus,
  ParkingSpace,
  ParkingSpaceListFilter,
  ParkingSpaceType,
  ParkingSpaceUpsertInput,
  ParkingPayment,
  ParkingPaymentMethod,
  ParkingPaymentResult,
  ParkingReservation,
  ParkingReservationStatus,
  RecordParkingPaymentInput,
  RepositoryScope,
  ShopAsset,
  ShopListFilter,
  ShopOperationStatus,
  ShopUpsertInput,
} from "@/domain/assets/types";

import type { AssetRepository } from "./contracts";

interface PageDto<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

interface ShopDto {
  id: string;
  tenant_id: string;
  community_id: string;
  version: number;
  created_at: string;
  updated_at: string;
  shop_no: string;
  building_id: string | null;
  building_name: string | null;
  floor: string;
  building_area: string | number | null;
  business_type: string;
  operation_status: ShopOperationStatus;
  asset_status: AssetStatus;
  fee_status: "none" | "paid" | "overdue";
  related_party_count: number;
  note: string;
  has_history: boolean;
  has_open_items: boolean;
}

interface ParkingZoneDto {
  zone_code: string;
  count: number;
}

interface ParkingFloorDto {
  floor_no: string;
  zones: ParkingZoneDto[];
}

interface ParkingNumberingRuleDto {
  start_no: number;
  padding: number;
}

interface ParkingLedgerDto {
  id: string;
  tenant_id: string;
  community_id: string;
  version: number;
  created_at: string;
  updated_at: string;
  ledger_name: string;
  location_type: ParkingLocationType;
  floors: ParkingFloorDto[];
  numbering_rule: ParkingNumberingRuleDto;
  asset_status: AssetStatus;
  has_history: boolean;
  has_open_items: boolean;
}

interface ParkingLedgerSummaryDto extends ParkingLedgerDto {
  total_count: number;
  registered_count: number;
  vacant_count: number;
  reserved_count: number;
  overdue_count: number;
}

interface CurrentParkingLedgerListItemDto {
  ledger_id: string;
  name: string;
  generation_mode: "rules" | "explicit";
  total_spaces: number;
  registered_spaces: number;
  occupied_spaces: number;
  vacant_spaces: number;
  arrears_spaces: number;
  status: AssetStatus;
  version: number;
}

interface ParkingPaymentMutationDto {
  bill: ServiceParkingBillData;
  payment: PaymentData;
  idempotency_replayed: boolean;
}

interface ParkingSpaceDto {
  id: string;
  tenant_id: string;
  community_id: string;
  version: number;
  created_at: string;
  updated_at: string;
  ledger_id: string;
  space_no: string;
  floor_no: string;
  zone_code: string;
  position_order: number;
  space_type?: ParkingSpaceType;
  mechanical_level?: ParkingMechanicalLevel | null;
  occupancy_status: ParkingOccupancyStatus;
  asset_status: AssetStatus;
  parking_fee_status: "none" | "paid" | "overdue";
  owner_summary: string;
  vehicle_summary: string;
  note: string;
  has_history: boolean;
  has_open_items: boolean;
}

interface GenerateSpacesDto {
  generated_count: number;
  replayed: boolean;
}

interface ParkingReservationDto {
  id: string;
  parking_space_id: string;
  reserved_for: string;
  contact: string | null;
  starts_at: string;
  ends_at: string;
  status: ParkingReservationStatus;
  reason: string | null;
  version: number;
  created_at: string;
  updated_at: string;
}

interface ParkingBillDto {
  id: string;
  parking_space_id: string;
  billing_period_start: string;
  billing_period_end: string;
  billing_year: number;
  amount_due_cents: number;
  discount_cents: number;
  amount_payable_cents: number;
  amount_paid_cents: number;
  outstanding_cents: number;
  due_date: string;
  status: ParkingBillStatus;
  pricing_snapshot: Record<string, unknown>;
  version: number;
  created_at: string;
  updated_at: string;
}

interface ParkingPaymentDto {
  id: string;
  bill_id: string;
  amount_cents: number;
  method: ParkingPaymentMethod;
  source: "manual" | "online" | "reversal";
  status: "succeeded" | "failed" | "reversed";
  paid_at: string;
  reversal_of_id: string | null;
  reason: string | null;
  created_at: string;
}

interface ParkingPaymentResultDto {
  payment: ParkingPaymentDto;
  bill: ParkingBillDto;
  replayed: boolean;
}

function floorsToDto(floors: readonly ParkingFloorConfig[]): ParkingFloorDto[] {
  return floors.map((floor) => ({
    floor_no: floor.floorNo,
    zones: floor.zones.map((zone) => ({
      zone_code: zone.zoneCode,
      count: zone.count,
    })),
  }));
}

function floorsFromDto(floors: readonly ParkingFloorDto[]): ParkingFloorConfig[] {
  return floors.map((floor) => ({
    floorNo: floor.floor_no,
    zones: floor.zones.map((zone) => ({
      zoneCode: zone.zone_code,
      count: zone.count,
    })),
  }));
}

function numberingToDto(rule: ParkingNumberingRule): ParkingNumberingRuleDto {
  return { start_no: rule.startNo, padding: rule.padding };
}

function assertScope(dto: { tenant_id: string; community_id: string }, scope: RepositoryScope) {
  if (dto.tenant_id !== scope.tenantId || dto.community_id !== scope.communityId) {
    throw new AssetDomainError("INVALID_INPUT", "服务端返回了不属于当前小区的数据");
  }
}

function toShop(dto: ShopDto, scope: RepositoryScope): ShopAsset {
  assertScope(dto, scope);
  return {
    id: dto.id,
    tenantId: dto.tenant_id,
    communityId: dto.community_id,
    version: dto.version,
    createdAt: dto.created_at,
    updatedAt: dto.updated_at,
    shopNo: dto.shop_no,
    buildingId: dto.building_id,
    buildingName: dto.building_name,
    floor: dto.floor,
    buildingArea: dto.building_area === null ? null : Number(dto.building_area),
    businessType: dto.business_type,
    operationStatus: dto.operation_status,
    assetStatus: dto.asset_status,
    feeStatus: dto.fee_status,
    relatedPartyCount: dto.related_party_count,
    note: dto.note,
    hasHistory: dto.has_history,
    hasOpenItems: dto.has_open_items,
  };
}

function toLedger(dto: ParkingLedgerDto, scope: RepositoryScope): ParkingLedger {
  assertScope(dto, scope);
  return {
    id: dto.id,
    tenantId: dto.tenant_id,
    communityId: dto.community_id,
    version: dto.version,
    createdAt: dto.created_at,
    updatedAt: dto.updated_at,
    ledgerName: dto.ledger_name,
    locationType: dto.location_type,
    floors: floorsFromDto(dto.floors),
    numberingRule: {
      startNo: dto.numbering_rule.start_no,
      padding: dto.numbering_rule.padding,
    },
    assetStatus: dto.asset_status,
    hasHistory: dto.has_history,
    hasOpenItems: dto.has_open_items,
  };
}

function toLedgerSummary(
  dto: ParkingLedgerSummaryDto,
  scope: RepositoryScope,
): ParkingLedgerSummary {
  return {
    ...toLedger(dto, scope),
    totalCount: dto.total_count,
    registeredCount: dto.registered_count,
    vacantCount: dto.vacant_count,
    reservedCount: dto.reserved_count,
    overdueCount: dto.overdue_count,
  };
}

function toSpace(dto: ParkingSpaceDto, scope: RepositoryScope): ParkingSpace {
  assertScope(dto, scope);
  return {
    id: dto.id,
    tenantId: dto.tenant_id,
    communityId: dto.community_id,
    version: dto.version,
    createdAt: dto.created_at,
    updatedAt: dto.updated_at,
    ledgerId: dto.ledger_id,
    spaceNo: dto.space_no,
    floorNo: dto.floor_no,
    zoneCode: dto.zone_code,
    positionOrder: dto.position_order,
    spaceType: dto.space_type ?? "normal",
    mechanicalLevel: dto.mechanical_level ?? null,
    occupancyStatus: dto.occupancy_status,
    assetStatus: dto.asset_status,
    parkingFeeStatus: dto.parking_fee_status,
    ownerSummary: dto.owner_summary,
    vehicleSummary: dto.vehicle_summary,
    note: dto.note,
    hasHistory: dto.has_history,
    hasOpenItems: dto.has_open_items,
  };
}

function toReservation(dto: ParkingReservationDto): ParkingReservation {
  return {
    id: dto.id,
    parkingSpaceId: dto.parking_space_id,
    reservedFor: dto.reserved_for,
    contact: dto.contact,
    startsAt: dto.starts_at,
    endsAt: dto.ends_at,
    status: dto.status,
    reason: dto.reason,
    version: dto.version,
    createdAt: dto.created_at,
    updatedAt: dto.updated_at,
  };
}

function toBill(dto: ParkingBillDto): ParkingBill {
  return {
    id: dto.id,
    parkingSpaceId: dto.parking_space_id,
    billingPeriodStart: dto.billing_period_start,
    billingPeriodEnd: dto.billing_period_end,
    billingYear: dto.billing_year,
    amountDueCents: dto.amount_due_cents,
    discountCents: dto.discount_cents,
    amountPayableCents: dto.amount_payable_cents,
    amountPaidCents: dto.amount_paid_cents,
    outstandingCents: dto.outstanding_cents,
    dueDate: dto.due_date,
    status: dto.status,
    pricingSnapshot: dto.pricing_snapshot,
    version: dto.version,
    createdAt: dto.created_at,
    updatedAt: dto.updated_at,
  };
}

function toPayment(dto: ParkingPaymentDto): ParkingPayment {
  return {
    id: dto.id,
    billId: dto.bill_id,
    amountCents: dto.amount_cents,
    method: dto.method,
    source: dto.source,
    status: dto.status,
    paidAt: dto.paid_at,
    reversalOfId: dto.reversal_of_id,
    reason: dto.reason,
    createdAt: dto.created_at,
  };
}

function toPaymentResult(dto: ParkingPaymentResultDto): ParkingPaymentResult {
  return {
    payment: toPayment(dto.payment),
    bill: toBill(dto.bill),
    replayed: dto.replayed,
  };
}

function currentTimestamp(): string {
  return new Date().toISOString();
}

function currentLedgerFromList(
  dto: CurrentParkingLedgerListItemDto,
  scope: RepositoryScope,
): ParkingLedgerSummary {
  const timestamp = currentTimestamp();
  return {
    id: dto.ledger_id,
    tenantId: scope.tenantId,
    communityId: scope.communityId,
    version: dto.version,
    createdAt: timestamp,
    updatedAt: timestamp,
    ledgerName: dto.name,
    locationType: "mixed",
    floors: [],
    numberingRule: { startNo: 1, padding: 3 },
    assetStatus: dto.status,
    hasHistory: dto.registered_spaces > 0 || dto.occupied_spaces > 0,
    hasOpenItems: dto.arrears_spaces > 0,
    totalCount: dto.total_spaces,
    registeredCount: dto.registered_spaces,
    vacantCount: dto.vacant_spaces,
    reservedCount: Math.max(dto.total_spaces - dto.vacant_spaces - dto.occupied_spaces, 0),
    overdueCount: dto.arrears_spaces,
  };
}

function generationToLegacy(
  detail: ParkingLedgerDetailData,
  generation: ParkingLedgerGenerationData | undefined,
  scope: RepositoryScope,
): ParkingLedgerSummary {
  const timestamp = detail.updated_at || currentTimestamp();
  const input = generation?.generation;
  const floors: ParkingFloorConfig[] = [];
  let startNo = 1;
  let padding = 3;
  if (input?.generation_mode === "rules" && input.rules) {
    const byFloor = new Map<string, ParkingFloorConfig>();
    for (const segment of input.rules.segments) {
      const floor = byFloor.get(segment.floor_label) ?? {
        floorNo: segment.floor_label,
        zones: [],
      };
      floor.zones.push({ zoneCode: segment.zone_name, count: segment.count });
      byFloor.set(segment.floor_label, floor);
      startNo = segment.start_number;
      padding = segment.number_width;
    }
    floors.push(...byFloor.values());
  } else if (input?.generation_mode === "explicit" && input.explicit_spaces) {
    const byFloor = new Map<string, ParkingFloorConfig>();
    for (const item of input.explicit_spaces) {
      const floor = byFloor.get(item.floor_label) ?? {
        floorNo: item.floor_label,
        zones: [],
      };
      const zone = floor.zones.find((entry) => entry.zoneCode === item.zone_name);
      if (zone) zone.count += 1;
      else floor.zones.push({ zoneCode: item.zone_name, count: 1 });
      byFloor.set(item.floor_label, floor);
    }
    floors.push(...byFloor.values());
  }
  return {
    id: detail.ledger_id,
    tenantId: detail.tenant_id || scope.tenantId,
    communityId: detail.community_id || scope.communityId,
    version: detail.version,
    createdAt: detail.created_at || timestamp,
    updatedAt: timestamp,
    ledgerName: detail.name,
    locationType: floors.some((floor) => floor.floorNo.toUpperCase().startsWith("B"))
      ? floors.some((floor) => floor.floorNo.toUpperCase().startsWith("G"))
        ? "mixed"
        : "underground"
      : "ground",
    floors,
    numberingRule: { startNo, padding },
    assetStatus: detail.status,
    hasHistory: detail.protection?.has_business_history ?? false,
    hasOpenItems: false,
    totalCount: detail.total_spaces,
    registeredCount: 0,
    vacantCount: 0,
    reservedCount: 0,
    overdueCount: 0,
  };
}

function currentSpaceToLegacy(
  dto: ParkingSpaceDetailData["space"] | ParkingLedgerLayoutData["items"][number],
  scope: RepositoryScope,
  ledgerId: string,
): ParkingSpaceWithUsage {
  const occupancy = dto.occupancy === "disabled" ? "inactive" : dto.occupancy;
  const feeStatus = dto.has_arrears ? "overdue" : dto.has_registration ? "paid" : "none";
  return {
    id: dto.space_id,
    tenantId: scope.tenantId,
    communityId: scope.communityId,
    version: dto.version,
    createdAt: currentTimestamp(),
    updatedAt: currentTimestamp(),
    ledgerId,
    spaceNo: dto.space_no,
    floorNo: dto.floor_label,
    zoneCode: dto.zone_name,
    positionOrder: dto.position_order,
    spaceType: dto.space_type,
    mechanicalLevel: dto.mechanical_level ?? null,
    usageType: dto.usage_type ?? null,
    occupancyStatus: occupancy,
    assetStatus: dto.status,
    parkingFeeStatus: feeStatus,
    ownerSummary: dto.subject_count > 0 ? `已关联 ${dto.subject_count} 个主体` : "暂未关联",
    vehicleSummary: dto.vehicle_count > 0 ? `已登记 ${dto.vehicle_count} 辆车辆` : "暂未登记",
    note: dto.parent_space_no ? `父车位：${dto.parent_space_no}` : "",
    hasHistory: dto.has_registration || dto.subject_count > 0 || dto.vehicle_count > 0,
    hasOpenItems: dto.has_arrears,
  };
}

function parkingBillFromService(dto: ServiceParkingBillData): ParkingBillWithType {
  return {
    id: dto.bill_id,
    parkingSpaceId: dto.space_id,
    billingPeriodStart: dto.billing_period_start,
    billingPeriodEnd: dto.billing_period_end,
    billingYear: dto.billing_year,
    amountDueCents: Math.round(Number(dto.amount_due) * 100),
    discountCents: Math.round(Number(dto.discount_amount) * 100),
    amountPayableCents: Math.round(Number(dto.amount_payable) * 100),
    amountPaidCents: Math.round(Number(dto.amount_paid) * 100),
    outstandingCents: Math.round(Number(dto.outstanding_amount) * 100),
    dueDate: dto.due_date,
    billType: dto.bill_type ?? null,
    status: dto.status,
    pricingSnapshot: dto.pricing_snapshot,
    version: dto.version,
    createdAt: dto.issued_at ?? currentTimestamp(),
    updatedAt: dto.issued_at ?? currentTimestamp(),
  };
}

function parkingPaymentFromService(dto: PaymentData): ParkingPayment {
  return {
    id: dto.payment_id,
    billId: dto.bill_id,
    amountCents: Math.round(Number(dto.amount) * 100),
    method: dto.method,
    source: dto.source === "reversal" ? "reversal" : "manual",
    status: dto.status,
    paidAt: dto.paid_at,
    reversalOfId: dto.reverses_payment_id,
    reason: dto.reason,
    createdAt: dto.paid_at,
  };
}

function previewPayload(input: ParkingLedgerUpsertInput) {
  return {
    ledger_name: input.ledgerName,
    generation_mode: "rules" as const,
    rules: {
      defaults: { space_type: "normal" as const, charging_enabled: false },
      segments: input.floors.flatMap((floor) =>
        floor.zones.map((zone) => ({
          floor_label: floor.floorNo,
          zone_name: zone.zoneCode,
          count: zone.count,
          number_prefix: `${floor.floorNo}-${zone.zoneCode}`,
          start_number: input.numberingRule.startNo,
          number_width: input.numberingRule.padding,
        })),
      ),
      floor_overrides: [],
      zone_overrides: [],
      intersection_overrides: [],
    },
  };
}

function shopPayload(input: ShopUpsertInput) {
  return {
    shop_no: input.shopNo,
    building_id: input.buildingId,
    building_name: input.buildingName,
    floor: input.floor,
    building_area: input.buildingArea,
    business_type: input.businessType,
    operation_status: input.operationStatus,
    asset_status: input.assetStatus,
    note: input.note,
    ...(input.version === undefined ? {} : { version: input.version }),
  };
}

function ledgerPayload(input: ParkingLedgerUpsertInput) {
  return {
    ledger_name: input.ledgerName,
    location_type: input.locationType,
    floors: floorsToDto(input.floors),
    numbering_rule: numberingToDto(input.numberingRule),
    asset_status: input.assetStatus,
    ...(input.version === undefined ? {} : { version: input.version }),
  };
}

function mapApiError(error: unknown): never {
  if (!(error instanceof ApiClientError)) throw error;
  const code = {
    RESOURCE_NOT_FOUND: "NOT_FOUND",
    DUPLICATE_RESOURCE: "DUPLICATE_ASSET_NO",
    VERSION_CONFLICT: "VERSION_CONFLICT",
    STATE_CONFLICT: "INVALID_STATE_TRANSITION",
    BUSINESS_RULE_VIOLATION: "INVALID_INPUT",
    VALIDATION_ERROR: "INVALID_INPUT",
  }[error.code] as
    | "NOT_FOUND"
    | "DUPLICATE_ASSET_NO"
    | "VERSION_CONFLICT"
    | "INVALID_STATE_TRANSITION"
    | "INVALID_INPUT"
    | undefined;
  throw new AssetDomainError(code ?? "INVALID_INPUT", error.message);
}

async function apiCall<T>(operation: () => Promise<T>): Promise<T> {
  try {
    return await operation();
  } catch (error) {
    return mapApiError(error);
  }
}

export class ApiAssetRepository implements AssetRepository {
  private readonly ledgerBySpace = new Map<string, string>();

  constructor(
    private readonly scope: RepositoryScope,
    private readonly send: ApiRequester = request,
  ) {}

  listShops(filter: ShopListFilter = {}): Promise<ShopAsset[]> {
    return apiCall(async () => {
      const response = await this.send<PageDto<ShopDto>>({
        path: withQuery("/shops", {
          query: filter.query,
          building_id: filter.buildingId,
          operation_status: filter.operationStatus,
          asset_status: filter.assetStatus,
          fee_status: filter.feeStatus,
          page_size: 100,
        }),
      });
      return response.data.items.map((item) => toShop(item, this.scope));
    });
  }

  getShop(id: string): Promise<ShopAsset> {
    return apiCall(async () => {
      const response = await this.send<ShopDto>({ path: `/shops/${encodeURIComponent(id)}` });
      return toShop(response.data, this.scope);
    });
  }

  saveShop(input: ShopUpsertInput, id?: string): Promise<ShopAsset> {
    return apiCall(async () => {
      const response = await this.send<ShopDto>({
        path: id ? `/shops/${encodeURIComponent(id)}` : "/shops",
        method: id ? "PATCH" : "POST",
        data: shopPayload(input),
      });
      return toShop(response.data, this.scope);
    });
  }

  listParkingLedgers(
    filter: ParkingLedgerListFilter = {},
  ): Promise<ParkingLedgerSummary[]> {
    return apiCall(async () => {
      const response = await this.send<ParkingLedgerListData>({
        path: withQuery("/parking-ledgers", { page_size: 50 }),
      });
      const items = response.data.items as CurrentParkingLedgerListItemDto[];
      const ledgers = await Promise.all(
        items.map(async (item) => {
          const base = currentLedgerFromList(item, this.scope);
          try {
            const detail = await this.send<ParkingLedgerDetailData>({
              path: `/parking-ledgers/${encodeURIComponent(item.ledger_id)}`,
            });
            const enriched = generationToLegacy(detail.data, undefined, this.scope);
            if (!enriched.floors.length) {
              enriched.floors = await this.loadFloorsFromLayout(item.ledger_id);
            }
            return {
              ...enriched,
              totalCount: item.total_spaces,
              registeredCount: item.registered_spaces,
              vacantCount: item.vacant_spaces,
              reservedCount: Math.max(
                item.total_spaces - item.vacant_spaces - item.occupied_spaces,
                0,
              ),
              overdueCount: item.arrears_spaces,
            };
          } catch {
            return base;
          }
        }),
      );
      const query = filter.query?.trim().toLowerCase() ?? "";
      return ledgers.filter(
        (ledger) =>
          (!query || ledger.ledgerName.toLowerCase().includes(query)) &&
          (!filter.locationType || ledger.locationType === filter.locationType) &&
          (!filter.assetStatus || ledger.assetStatus === filter.assetStatus),
      );
    });
  }

  getParkingLedger(id: string): Promise<ParkingLedgerSummary> {
    return apiCall(async () => {
      const response = await this.send<ParkingLedgerDetailData>({
        path: `/parking-ledgers/${encodeURIComponent(id)}`,
      });
      const summary = generationToLegacy(response.data, undefined, this.scope);
      if (!summary.floors.length) {
        summary.floors = await this.loadFloorsFromLayout(id);
      }
      return summary;
    });
  }

  private async loadFloorsFromLayout(ledgerId: string): Promise<ParkingFloorConfig[]> {
    const byFloor = new Map<string, ParkingFloorConfig>();
    let cursor: string | undefined;
    do {
      const layout = await this.send<ParkingLedgerLayoutData>({
        path: withQuery(`/parking-ledgers/${encodeURIComponent(ledgerId)}/layout`, {
          page_size: 50,
          cursor,
        }),
      });
      for (const item of layout.data.items) {
        const floor = byFloor.get(item.floor_label) ?? { floorNo: item.floor_label, zones: [] };
        const zone = floor.zones.find((entry) => entry.zoneCode === item.zone_name);
        if (zone) zone.count += 1;
        else floor.zones.push({ zoneCode: item.zone_name, count: 1 });
        byFloor.set(item.floor_label, floor);
      }
      cursor = layout.data.next_cursor ?? undefined;
    } while (cursor);
    return [...byFloor.values()];
  }

  private async findSpaceLedger(spaceId: string): Promise<string> {
    const cached = this.ledgerBySpace.get(spaceId);
    if (cached) return cached;
    const response = await this.send<ParkingLedgerListData>({
      path: "/parking-ledgers?page_size=50",
    });
    for (const item of response.data.items as CurrentParkingLedgerListItemDto[]) {
      let cursor: string | undefined;
      do {
        const layout = await this.send<ParkingLedgerLayoutData>({
          path: withQuery(`/parking-ledgers/${encodeURIComponent(item.ledger_id)}/layout`, {
            page_size: 50,
            cursor,
          }),
        });
        if (layout.data.items.some((space) => space.space_id === spaceId)) {
          this.ledgerBySpace.set(spaceId, item.ledger_id);
          return item.ledger_id;
        }
        cursor = layout.data.next_cursor ?? undefined;
      } while (cursor);
      if (!item.ledger_id) {
        break;
      }
    }
    throw new AssetDomainError("NOT_FOUND", "未找到该车位");
  }

  private async getParkingSpaceWithLedger(spaceId: string, ledgerId: string) {
    return this.send<ParkingSpaceDetailData>({
      path: `/parking-ledgers/${encodeURIComponent(ledgerId)}/spaces/${encodeURIComponent(spaceId)}`,
    });
  }

  private async saveParkingLedgerCurrent(
    input: ParkingLedgerUpsertInput,
    id?: string,
  ): Promise<ParkingLedger> {
    if (id) {
      const current = await this.getParkingLedger(id);
      await this.send({
        path: `/parking-ledgers/${encodeURIComponent(id)}`,
        method: "PATCH",
        data: { name: input.ledgerName, version: input.version ?? current.version },
      });
      return this.getParkingLedger(id);
    }
    const payload = previewPayload(input);
    const preview = await this.send<{ fingerprint: string | null; valid: boolean }>({
      path: "/parking-ledgers/actions/preview",
      method: "POST",
      data: payload,
    });
    if (!preview.data.valid || !preview.data.fingerprint) {
      throw new AssetDomainError("INVALID_INPUT", "车库预览存在冲突，请检查楼层、分区和编号");
    }
    const created = await this.send<{ ledger_id: string }>({
      path: "/parking-ledgers",
      method: "POST",
      data: { ...payload, preview_fingerprint: preview.data.fingerprint },
    });
    return this.getParkingLedger(created.data.ledger_id);
  }

  /*
   * The current backend creates preview spaces atomically with the ledger.
   * Keep this legacy repository method as an idempotent compatibility no-op.
   */
  private async legacyGenerateNoop(): Promise<GenerateParkingSpacesResult> {
    return { generatedCount: 0, replayed: true };
  }

  saveParkingLedger(
    input: ParkingLedgerUpsertInput,
    id?: string,
  ): Promise<ParkingLedger> {
    return apiCall(() => this.saveParkingLedgerCurrent(input, id));
  }

  generateParkingSpaces(
    ledgerId: string,
    input: GenerateParkingSpacesInput,
  ): Promise<GenerateParkingSpacesResult> {
    void ledgerId;
    void input;
    return apiCall(() => this.legacyGenerateNoop());
  }

  listParkingSpaces(filter: ParkingSpaceListFilter): Promise<ParkingSpace[]> {
    return apiCall(async () => {
      const occupancy = filter.displayStatus === "inactive" ? "disabled" :
        filter.displayStatus === "reserved" ? "reserved" :
          filter.displayStatus === "registered" || filter.displayStatus === "overdue" ? "occupied" : undefined;
      const items: ParkingLedgerLayoutData["items"] = [];
      let cursor: string | undefined;
      do {
        const response = await this.send<ParkingLedgerLayoutData>({
          path: withQuery(`/parking-ledgers/${encodeURIComponent(filter.ledgerId)}/layout`, {
            page_size: 50,
            search: filter.query,
            occupancy,
            fee_status: filter.displayStatus === "overdue" ? "arrears" : undefined,
            cursor,
          }),
        });
        items.push(...response.data.items);
        cursor = response.data.next_cursor ?? undefined;
      } while (cursor);
      return items
        .filter((item) => !filter.floorNo || item.floor_label === filter.floorNo)
        .filter((item) => !filter.zoneCode || item.zone_name === filter.zoneCode)
        .map((item) => {
          this.ledgerBySpace.set(item.space_id, filter.ledgerId);
          return currentSpaceToLegacy(item, this.scope, filter.ledgerId);
        });
    });
  }

  getParkingSpace(id: string): Promise<ParkingSpace> {
    return apiCall(async () => {
      const ledgerId = await this.findSpaceLedger(id);
      const response = await this.getParkingSpaceWithLedger(id, ledgerId);
      return currentSpaceToLegacy(response.data.space, this.scope, ledgerId);
    });
  }

  saveParkingSpace(id: string, input: ParkingSpaceUpsertInput): Promise<ParkingSpace> {
    return apiCall(async () => {
      const ledgerId = await this.findSpaceLedger(id);
      const changed: Record<string, unknown> = {
        version: input.version,
        space_no: input.spaceNo,
        floor_label: input.floorNo,
        zone_name: input.zoneCode,
        position_order: input.positionOrder,
      };
      if (input.spaceType !== undefined) changed.space_type = input.spaceType;
      if (input.mechanicalLevel !== undefined) changed.mechanical_level = input.mechanicalLevel;
      await this.send({
        path: `/parking-ledgers/${encodeURIComponent(ledgerId)}/spaces/${encodeURIComponent(id)}`,
        method: "PATCH",
        data: changed,
      });
      const updated = await this.getParkingSpaceWithLedger(id, ledgerId);
      return currentSpaceToLegacy(updated.data.space, this.scope, ledgerId);
    });
  }

  listParkingReservations(spaceId: string): Promise<ParkingReservation[]> {
    return apiCall(async () => {
      const response = await this.send<ParkingReservationDto[]>({
        path: `/parking-spaces/${encodeURIComponent(spaceId)}/reservations`,
      });
      return response.data.map(toReservation);
    });
  }

  createParkingReservation(
    spaceId: string,
    input: CreateParkingReservationInput,
  ): Promise<ParkingReservation> {
    return apiCall(async () => {
      const response = await this.send<ParkingReservationDto>({
        path: `/parking-spaces/${encodeURIComponent(spaceId)}/reservations`,
        method: "POST",
        data: {
          reserved_for: input.reservedFor,
          contact: input.contact,
          starts_at: input.startsAt,
          ends_at: input.endsAt,
          reason: input.reason,
          space_version: input.spaceVersion,
        },
      });
      return toReservation(response.data);
    });
  }

  cancelParkingReservation(
    reservationId: string,
    input: CancelParkingReservationInput,
  ): Promise<ParkingReservation> {
    return apiCall(async () => {
      const response = await this.send<ParkingReservationDto>({
        path: `/parking-reservations/${encodeURIComponent(reservationId)}/actions/cancel`,
        method: "POST",
        data: {
          version: input.version,
          space_version: input.spaceVersion,
          reason: input.reason,
        },
      });
      return toReservation(response.data);
    });
  }

  listParkingBills(spaceId: string): Promise<ParkingBill[]> {
    return apiCall(async () => {
      const response = await this.send<ParkingBillsData>({
        path: `/parking-spaces/${encodeURIComponent(spaceId)}/bills`,
      });
      return response.data.items.map(parkingBillFromService);
    });
  }

  createParkingBill(spaceId: string, input: CreateParkingBillInput): Promise<ParkingBill> {
    return apiCall(async () => {
      const space = await this.getParkingSpace(spaceId);
      const response = await this.send<{ items: ServiceParkingBillData[] }>({
        path: "/billing/parking-bills/actions/generate",
        method: "POST",
        data: {
          ledger_id: space.ledgerId,
          space_ids: [spaceId],
          billing_period_start: input.billingPeriodStart,
          billing_period_end: input.billingPeriodEnd,
          fixed_amount: (input.amountDueCents / 100).toFixed(2),
          discount_amount: (input.discountCents / 100).toFixed(2),
          due_date: input.dueDate,
          pricing_snapshot: input.pricingSnapshot ?? {},
        },
      });
      const bill = response.data.items?.[0];
      if (!bill) throw new AssetDomainError("INVALID_INPUT", "车位账单创建未返回账单");
      return parkingBillFromService(bill);
    });
  }

  transitionParkingBill(
    billId: string,
    action: ParkingBillAction,
    version: number,
    reason?: string,
  ): Promise<ParkingBill> {
    return apiCall(async () => {
      const path = "void";
      const response = await this.send<ServiceParkingBillData>({
        path: `/parking-bills/${encodeURIComponent(billId)}/actions/${path}`,
        method: "POST",
        data: { version, reason: reason ?? "车位账单作废" },
      });
      return parkingBillFromService(response.data);
    });
  }

  listParkingPayments(billId: string): Promise<ParkingPayment[]> {
    return apiCall(async () => {
      const response = await this.send<BillPaymentsData>({
        path: `/parking-bills/${encodeURIComponent(billId)}/payments`,
      });
      return response.data.items.map(parkingPaymentFromService);
    });
  }

  recordParkingPayment(
    billId: string,
    input: RecordParkingPaymentInput,
  ): Promise<ParkingPaymentResult> {
    return apiCall(async () => {
      const response = await this.send<ParkingPaymentMutationDto>({
        path: `/parking-bills/${encodeURIComponent(billId)}/actions/record-payment`,
        method: "POST",
        idempotencyKey: input.idempotencyKey,
        data: {
          version: input.version,
          amount: (input.amountCents / 100).toFixed(2),
          method: input.method,
          paid_at: input.paidAt,
          reason: input.reason,
        },
      });
      return {
        payment: parkingPaymentFromService(response.data.payment),
        bill: parkingBillFromService(response.data.bill),
        replayed: response.data.idempotency_replayed,
      };
    });
  }

  reverseParkingPayment(
    paymentId: string,
    reason: string,
    idempotencyKey: string,
    billVersion: number,
  ): Promise<ParkingPaymentResult> {
    return apiCall(async () => {
      const response = await this.send<ParkingPaymentMutationDto>({
        path: `/parking-payments/${encodeURIComponent(paymentId)}/actions/reverse`,
        method: "POST",
        idempotencyKey,
        data: { bill_version: billVersion, reason },
      });
      return {
        payment: parkingPaymentFromService(response.data.payment),
        bill: parkingBillFromService(response.data.bill),
        replayed: response.data.idempotency_replayed,
      };
    });
  }

  async getSnapshot(): Promise<DemoDataSnapshot> {
    const [shops, parkingLedgers] = await Promise.all([
      this.listShops(),
      this.listParkingLedgers(),
    ]);
    const parkingSpaces = (
      await Promise.all(
        parkingLedgers.map((ledger) =>
          this.listParkingSpaces({ ledgerId: ledger.id }),
        ),
      )
    ).flat();
    return { shops, parkingLedgers, parkingSpaces };
  }

  resetDemoData(): Promise<void> {
    // 远程演示数据只能由后端幂等 seed 命令重置，前端不能清空服务端事实数据。
    return Promise.resolve();
  }
}
