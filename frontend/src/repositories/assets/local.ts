import { AssetDomainError } from "@/domain/assets/errors";
import {
  createParkingSpaceNo,
  getParkingDisplayStatus,
  normalizeAssetNo,
} from "@/domain/assets/rules";
import type {
  AssetRepositoryState,
  GenerateParkingSpacesInput,
  GenerateParkingSpacesResult,
  ParkingFloorConfig,
  ParkingLedger,
  ParkingLedgerListFilter,
  ParkingLedgerSummary,
  ParkingLedgerUpsertInput,
  ParkingSpace,
  ParkingSpaceListFilter,
  ParkingSpaceUpsertInput,
  RepositoryScope,
  ShopAsset,
  ShopListFilter,
  ShopUpsertInput,
  CancelParkingReservationInput,
  CreateParkingBillInput,
  CreateParkingReservationInput,
  ParkingBill,
  ParkingBillAction,
  ParkingPayment,
  ParkingPaymentResult,
  ParkingReservation,
  RecordParkingPaymentInput,
} from "@/domain/assets/types";

import type { AssetRepository, AssetWriteAccessGuard } from "./contracts";
import { createDemoState } from "./seed";
import type { StorageDriver } from "./storage";
import { UniStorageDriver } from "./storage";

const STORAGE_NAMESPACE = "property-assets-demo";
const STORAGE_SCHEMA_VERSION = 1;

interface StorageEnvelopeV1 {
  schemaVersion: 1;
  state: AssetRepositoryState;
}

type StoredValue = StorageEnvelopeV1 | AssetRepositoryState;

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function nowIso(): string {
  return new Date().toISOString();
}

function createEntityId(prefix: string): string {
  return `${prefix}-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
}

function stableSerialize(value: unknown): string {
  return JSON.stringify(value);
}

function sameFloorConfig(
  left: readonly ParkingFloorConfig[],
  right: readonly ParkingFloorConfig[],
): boolean {
  return stableSerialize(left) === stableSerialize(right);
}

export class LocalAssetRepository implements AssetRepository {
  private readonly storageKey: string;

  constructor(
    private readonly scope: RepositoryScope,
    private readonly storage: StorageDriver = new UniStorageDriver(),
    private readonly accessGuard?: AssetWriteAccessGuard,
  ) {
    this.storageKey = `${STORAGE_NAMESPACE}:v${STORAGE_SCHEMA_VERSION}:${scope.tenantId}:${scope.communityId}`;
  }

  async listShops(filter: ShopListFilter = {}): Promise<ShopAsset[]> {
    const query = filter.query?.trim().toLowerCase() ?? "";
    return clone(
      this.readState().shops
        .filter((shop) => {
          const matchesQuery =
            query.length === 0 ||
            [shop.shopNo, shop.buildingName, shop.businessType]
              .filter((value): value is string => value !== null)
              .some((value) => value.toLowerCase().includes(query));
          return (
            matchesQuery &&
            (!filter.buildingId || shop.buildingId === filter.buildingId) &&
            (!filter.operationStatus ||
              shop.operationStatus === filter.operationStatus) &&
            (!filter.assetStatus || shop.assetStatus === filter.assetStatus) &&
            (!filter.feeStatus || shop.feeStatus === filter.feeStatus)
          );
        })
        .sort((left, right) => left.shopNo.localeCompare(right.shopNo)),
    );
  }

  async getShop(id: string): Promise<ShopAsset> {
    const shop = this.readState().shops.find((item) => item.id === id);
    if (!shop) {
      throw new AssetDomainError("NOT_FOUND", "未找到该商铺");
    }
    return clone(shop);
  }

  async saveShop(input: ShopUpsertInput, id?: string): Promise<ShopAsset> {
    await this.requireWrite("shop.write");
    const state = this.readState();
    const shopNo = normalizeAssetNo(input.shopNo);
    if (!shopNo) {
      throw new AssetDomainError("INVALID_INPUT", "请填写商铺号");
    }
    const duplicate = state.shops.some(
      (shop) =>
        shop.id !== id &&
        normalizeAssetNo(shop.shopNo) === shopNo,
    );
    if (duplicate) {
      throw new AssetDomainError(
        "DUPLICATE_ASSET_NO",
        `商铺号 ${shopNo} 已存在，请修改后保存`,
      );
    }

    const timestamp = nowIso();
    if (!id) {
      const created: ShopAsset = {
        id: createEntityId("shop"),
        tenantId: this.scope.tenantId,
        communityId: this.scope.communityId,
        shopNo,
        buildingId: input.buildingId,
        buildingName: input.buildingName,
        floor: input.floor.trim(),
        buildingArea: input.buildingArea,
        businessType: input.businessType.trim(),
        operationStatus: input.operationStatus,
        assetStatus: input.assetStatus,
        feeStatus: input.feeStatus,
        relatedPartyCount: 0,
        note: input.note.trim(),
        hasHistory: false,
        hasOpenItems: input.feeStatus === "overdue",
        version: 1,
        createdAt: timestamp,
        updatedAt: timestamp,
      };
      state.shops.push(created);
      this.writeState(state);
      return clone(created);
    }

    const index = state.shops.findIndex((shop) => shop.id === id);
    const current = state.shops[index];
    if (!current) {
      throw new AssetDomainError("NOT_FOUND", "未找到要编辑的商铺");
    }
    this.assertVersion(current.version, input.version);
    const updated: ShopAsset = {
      ...current,
      shopNo,
      buildingId: input.buildingId,
      buildingName: input.buildingName,
      floor: input.floor.trim(),
      buildingArea: input.buildingArea,
      businessType: input.businessType.trim(),
      operationStatus: input.operationStatus,
      assetStatus: input.assetStatus,
      feeStatus: input.feeStatus,
      note: input.note.trim(),
      hasOpenItems: input.feeStatus === "overdue",
      version: current.version + 1,
      updatedAt: timestamp,
    };
    state.shops[index] = updated;
    this.writeState(state);
    return clone(updated);
  }

  async listParkingLedgers(
    filter: ParkingLedgerListFilter = {},
  ): Promise<ParkingLedgerSummary[]> {
    const state = this.readState();
    const query = filter.query?.trim().toLowerCase() ?? "";
    return state.parkingLedgers
      .filter(
        (ledger) =>
          (query.length === 0 ||
            ledger.ledgerName.toLowerCase().includes(query)) &&
          (!filter.locationType || ledger.locationType === filter.locationType) &&
          (!filter.assetStatus || ledger.assetStatus === filter.assetStatus),
      )
      .map((ledger) => this.toLedgerSummary(ledger, state.parkingSpaces))
      .sort((left, right) => left.createdAt.localeCompare(right.createdAt));
  }

  async getParkingLedger(id: string): Promise<ParkingLedgerSummary> {
    const state = this.readState();
    const ledger = state.parkingLedgers.find((item) => item.id === id);
    if (!ledger) {
      throw new AssetDomainError("NOT_FOUND", "未找到该车库");
    }
    return this.toLedgerSummary(ledger, state.parkingSpaces);
  }

  async saveParkingLedger(
    input: ParkingLedgerUpsertInput,
    id?: string,
  ): Promise<ParkingLedger> {
    await this.requireWrite("parking.write");
    const state = this.readState();
    const ledgerName = input.ledgerName.trim();
    if (!ledgerName || input.floors.length === 0) {
      throw new AssetDomainError(
        "INVALID_INPUT",
        "请填写车库名称并配置至少一个楼层",
      );
    }
    this.validateFloorConfig(input.floors);
    const duplicate = state.parkingLedgers.some(
      (ledger) =>
        ledger.id !== id &&
        ledger.ledgerName.toLowerCase() === ledgerName.toLowerCase(),
    );
    if (duplicate) {
      throw new AssetDomainError(
        "DUPLICATE_ASSET_NO",
        `车库名称 ${ledgerName} 已存在`,
      );
    }
    const timestamp = nowIso();
    if (!id) {
      const created: ParkingLedger = {
        id: createEntityId("ledger"),
        tenantId: this.scope.tenantId,
        communityId: this.scope.communityId,
        ledgerName,
        locationType: input.locationType,
        floors: clone(input.floors),
        numberingRule: clone(input.numberingRule),
        assetStatus: input.assetStatus,
        hasHistory: false,
        hasOpenItems: false,
        version: 1,
        createdAt: timestamp,
        updatedAt: timestamp,
      };
      state.parkingLedgers.push(created);
      this.writeState(state);
      return clone(created);
    }
    const index = state.parkingLedgers.findIndex((ledger) => ledger.id === id);
    const current = state.parkingLedgers[index];
    if (!current) {
      throw new AssetDomainError("NOT_FOUND", "未找到要编辑的车库");
    }
    this.assertVersion(current.version, input.version);
    const hasSpaces = state.parkingSpaces.some(
      (space) => space.ledgerId === current.id,
    );
    if (
      hasSpaces &&
      (!sameFloorConfig(current.floors, input.floors) ||
        stableSerialize(current.numberingRule) !==
          stableSerialize(input.numberingRule))
    ) {
      throw new AssetDomainError(
        "INVALID_INPUT",
        "车库已生成车位，暂不能修改楼层、分区或编号规则",
      );
    }
    const updated: ParkingLedger = {
      ...current,
      ledgerName,
      locationType: input.locationType,
      floors: clone(input.floors),
      numberingRule: clone(input.numberingRule),
      assetStatus: input.assetStatus,
      version: current.version + 1,
      updatedAt: timestamp,
    };
    state.parkingLedgers[index] = updated;
    this.writeState(state);
    return clone(updated);
  }

  async generateParkingSpaces(
    ledgerId: string,
    input: GenerateParkingSpacesInput,
  ): Promise<GenerateParkingSpacesResult> {
    await this.requireWrite("parking.write");
    const state = this.readState();
    const ledger = state.parkingLedgers.find((item) => item.id === ledgerId);
    if (!ledger) {
      throw new AssetDomainError("NOT_FOUND", "未找到该车库");
    }
    if (!input.idempotencyKey.trim()) {
      throw new AssetDomainError("INVALID_INPUT", "缺少幂等键");
    }
    const recordKey = `parking-generate:${ledgerId}:${input.idempotencyKey}`;
    const fingerprint = stableSerialize({
      floors: input.floors,
      numberingRule: input.numberingRule,
    });
    const previousFingerprint = state.idempotencyRecords[recordKey];
    if (previousFingerprint) {
      if (previousFingerprint !== fingerprint) {
        throw new AssetDomainError(
          "IDEMPOTENCY_CONFLICT",
          "同一幂等键对应了不同的车位生成请求",
        );
      }
      return { generatedCount: 0, replayed: true };
    }
    this.validateFloorConfig(input.floors);
    const generated: ParkingSpace[] = [];
    for (const floor of input.floors) {
      for (const zone of floor.zones) {
        for (let offset = 0; offset < zone.count; offset += 1) {
          const number = input.numberingRule.startNo + offset;
          const spaceNo = createParkingSpaceNo(
            floor.floorNo,
            zone.zoneCode,
            number,
            input.numberingRule.padding,
          );
          const duplicate = [...state.parkingSpaces, ...generated].some(
            (space) =>
              space.ledgerId === ledgerId &&
              normalizeAssetNo(space.spaceNo) === normalizeAssetNo(spaceNo),
          );
          if (duplicate) {
            throw new AssetDomainError(
              "DUPLICATE_ASSET_NO",
              `车位编号 ${spaceNo} 已存在，本次未生成任何车位`,
            );
          }
          const timestamp = nowIso();
          generated.push({
            id: createEntityId("space"),
            tenantId: this.scope.tenantId,
            communityId: this.scope.communityId,
            ledgerId,
            spaceNo,
            floorNo: floor.floorNo,
            zoneCode: zone.zoneCode,
            positionOrder: offset + 1,
            spaceType: "normal",
            mechanicalLevel: null,
            occupancyStatus: "vacant",
            assetStatus: "active",
            parkingFeeStatus: "none",
            ownerSummary: "暂未关联",
            vehicleSummary: "暂未登记",
            note: "",
            hasHistory: false,
            hasOpenItems: false,
            version: 1,
            createdAt: timestamp,
            updatedAt: timestamp,
          });
        }
      }
    }
    state.parkingSpaces.push(...generated);
    state.idempotencyRecords[recordKey] = fingerprint;
    const ledgerIndex = state.parkingLedgers.findIndex(
      (item) => item.id === ledgerId,
    );
    state.parkingLedgers[ledgerIndex] = {
      ...ledger,
      floors: clone(input.floors),
      numberingRule: clone(input.numberingRule),
      assetStatus: "active",
      hasHistory: generated.length > 0,
      version: ledger.version + 1,
      updatedAt: nowIso(),
    };
    this.writeState(state);
    return { generatedCount: generated.length, replayed: false };
  }

  async listParkingSpaces(filter: ParkingSpaceListFilter): Promise<ParkingSpace[]> {
    const query = filter.query?.trim().toLowerCase() ?? "";
    return clone(
      this.readState().parkingSpaces
        .filter(
          (space) =>
              space.ledgerId === filter.ledgerId,
        )
        .filter(
          (space) =>
            (!filter.floorNo || space.floorNo === filter.floorNo) &&
            (!filter.zoneCode || space.zoneCode === filter.zoneCode) &&
            (query.length === 0 || space.spaceNo.toLowerCase().includes(query)) &&
            (!filter.displayStatus ||
              getParkingDisplayStatus(space) === filter.displayStatus),
        )
        .sort((left, right) => left.positionOrder - right.positionOrder),
    );
  }

  async getParkingSpace(id: string): Promise<ParkingSpace> {
    const space = this.readState().parkingSpaces.find((item) => item.id === id);
    if (!space) {
      throw new AssetDomainError("NOT_FOUND", "未找到该车位");
    }
    return clone(space);
  }

  async saveParkingSpace(
    id: string,
    input: ParkingSpaceUpsertInput,
  ): Promise<ParkingSpace> {
    await this.requireWrite("parking.write");
    const state = this.readState();
    const index = state.parkingSpaces.findIndex((space) => space.id === id);
    const current = state.parkingSpaces[index];
    if (!current) {
      throw new AssetDomainError("NOT_FOUND", "未找到要编辑的车位");
    }
    this.assertVersion(current.version, input.version);
    const spaceNo = normalizeAssetNo(input.spaceNo);
    const duplicate = state.parkingSpaces.some(
      (space) =>
        space.id !== id &&
        space.ledgerId === current.ledgerId &&
        normalizeAssetNo(space.spaceNo) === spaceNo,
    );
    if (duplicate) {
      throw new AssetDomainError(
        "DUPLICATE_ASSET_NO",
        `车位编号 ${spaceNo} 已存在`,
      );
    }
    const updated: ParkingSpace = {
      ...current,
      spaceNo,
      floorNo: input.floorNo.trim().toUpperCase(),
      zoneCode: input.zoneCode.trim().toUpperCase(),
      positionOrder: input.positionOrder,
      ...(input.spaceType === undefined ? {} : { spaceType: input.spaceType }),
      ...(input.mechanicalLevel === undefined ? {} : { mechanicalLevel: input.mechanicalLevel }),
      version: current.version + 1,
      updatedAt: nowIso(),
    };
    state.parkingSpaces[index] = updated;
    this.writeState(state);
    return clone(updated);
  }

  async listParkingReservations(_spaceId: string): Promise<ParkingReservation[]> {
    return [];
  }

  async createParkingReservation(
    _spaceId: string,
    _input: CreateParkingReservationInput,
  ): Promise<ParkingReservation> {
    return this.remoteOperationRequired();
  }

  async cancelParkingReservation(
    _reservationId: string,
    _input: CancelParkingReservationInput,
  ): Promise<ParkingReservation> {
    return this.remoteOperationRequired();
  }

  async listParkingBills(_spaceId: string): Promise<ParkingBill[]> {
    return [];
  }

  async createParkingBill(
    _spaceId: string,
    _input: CreateParkingBillInput,
  ): Promise<ParkingBill> {
    return this.remoteOperationRequired();
  }

  async transitionParkingBill(
    _billId: string,
    _action: ParkingBillAction,
    _version: number,
    _reason?: string,
  ): Promise<ParkingBill> {
    return this.remoteOperationRequired();
  }

  async listParkingPayments(_billId: string): Promise<ParkingPayment[]> {
    return [];
  }

  async recordParkingPayment(
    _billId: string,
    _input: RecordParkingPaymentInput,
  ): Promise<ParkingPaymentResult> {
    return this.remoteOperationRequired();
  }

  async reverseParkingPayment(
    _paymentId: string,
    _reason: string,
    _idempotencyKey: string,
    _billVersion: number,
  ): Promise<ParkingPaymentResult> {
    return this.remoteOperationRequired();
  }

  async getSnapshot() {
    const state = this.readState();
    return clone({
      shops: state.shops,
      parkingLedgers: state.parkingLedgers,
      parkingSpaces: state.parkingSpaces,
    });
  }

  async resetDemoData(): Promise<void> {
    this.storage.removeItem(this.storageKey);
    this.writeState(createDemoState(this.scope));
  }

  private readState(): AssetRepositoryState {
    const raw = this.storage.getItem(this.storageKey);
    if (!raw) {
      const seeded = createDemoState(this.scope);
      this.writeState(seeded);
      return seeded;
    }
    try {
      const parsed = JSON.parse(raw) as StoredValue;
      if ("schemaVersion" in parsed) {
        if (parsed.schemaVersion === STORAGE_SCHEMA_VERSION) {
          return clone(parsed.state);
        }
      } else if (
        Array.isArray(parsed.shops) &&
        Array.isArray(parsed.parkingLedgers) &&
        Array.isArray(parsed.parkingSpaces)
      ) {
        // 迁移早期无 envelope 的本地快照，避免演示数据升级后丢失。
        const migrated: AssetRepositoryState = {
          ...parsed,
          idempotencyRecords: parsed.idempotencyRecords ?? {},
        };
        this.writeState(migrated);
        return clone(migrated);
      }
    } catch {
      // 损坏的演示缓存可安全回退到虚构种子数据。
    }
    const seeded = createDemoState(this.scope);
    this.writeState(seeded);
    return seeded;
  }

  private writeState(state: AssetRepositoryState): void {
    const envelope: StorageEnvelopeV1 = {
      schemaVersion: STORAGE_SCHEMA_VERSION,
      state: clone(state),
    };
    this.storage.setItem(this.storageKey, JSON.stringify(envelope));
  }

  private async requireWrite(
    entitlement: "shop.write" | "parking.write",
  ): Promise<void> {
    await this.accessGuard?.require(entitlement);
  }

  private assertVersion(current: number, incoming: number | undefined): void {
    if (incoming === undefined || current !== incoming) {
      throw new AssetDomainError(
        "VERSION_CONFLICT",
        "数据已被其他操作修改，当前填写内容已保留，请刷新后重试",
      );
    }
  }

  private validateFloorConfig(floors: readonly ParkingFloorConfig[]): void {
    const floorNames = new Set<string>();
    for (const floor of floors) {
      const floorNo = floor.floorNo.trim().toUpperCase();
      if (!floorNo || floorNames.has(floorNo) || floor.zones.length === 0) {
        throw new AssetDomainError(
          "INVALID_INPUT",
          "楼层不能为空、不能重复，且每层至少配置一个分区",
        );
      }
      floorNames.add(floorNo);
      const zoneNames = new Set<string>();
      for (const zone of floor.zones) {
        const zoneCode = zone.zoneCode.trim().toUpperCase();
        if (!zoneCode || zoneNames.has(zoneCode) || zone.count <= 0) {
          throw new AssetDomainError(
            "INVALID_INPUT",
            "分区不能为空、不能重复，车位数量必须大于 0",
          );
        }
        zoneNames.add(zoneCode);
      }
    }
  }

  private remoteOperationRequired(): never {
    throw new AssetDomainError(
      "INVALID_INPUT",
      "车位收费与预留需要连接后端服务后使用",
    );
  }

  private toLedgerSummary(
    ledger: ParkingLedger,
    allSpaces: readonly ParkingSpace[],
  ): ParkingLedgerSummary {
    const spaces = allSpaces.filter(
      (space) =>
        space.ledgerId === ledger.id,
    );
    const statuses = spaces.map(getParkingDisplayStatus);
    return clone({
      ...ledger,
      totalCount: spaces.length,
      registeredCount: statuses.filter((status) => status === "registered").length,
      vacantCount: statuses.filter((status) => status === "vacant").length,
      reservedCount: statuses.filter((status) => status === "reserved").length,
      overdueCount: statuses.filter((status) => status === "overdue").length,
    });
  }
}
