import {
  createParkingSpaceNo,
  getParkingDisplayStatus,
} from "@/domain/assets/rules";
import type {
  AssetRepositoryState,
  ParkingFloorConfig,
  ParkingLedger,
  ParkingSpace,
  RepositoryScope,
  ShopAsset,
} from "@/domain/assets/types";

const CREATED_AT = "2026-08-12T08:00:00.000Z";

function makeId(prefix: string, index: number): string {
  return `${prefix}-${String(index).padStart(4, "0")}`;
}

function buildShops(scope: RepositoryScope): ShopAsset[] {
  const featured: Array<
    Pick<
      ShopAsset,
      | "shopNo"
      | "buildingName"
      | "floor"
      | "buildingArea"
      | "businessType"
      | "operationStatus"
      | "assetStatus"
      | "feeStatus"
      | "relatedPartyCount"
      | "note"
    >
  > = [
    {
      shopNo: "A-101",
      buildingName: "1号楼",
      floor: "1层",
      buildingArea: 82.6,
      businessType: "餐饮",
      operationStatus: "operating",
      assetStatus: "active",
      feeStatus: "paid",
      relatedPartyCount: 2,
      note: "靠近小区东门的示例商铺",
    },
    {
      shopNo: "A-102",
      buildingName: "1号楼",
      floor: "1层",
      buildingArea: 56,
      businessType: "零售",
      operationStatus: "vacant",
      assetStatus: "active",
      feeStatus: "none",
      relatedPartyCount: 0,
      note: "",
    },
    {
      shopNo: "B-203",
      buildingName: "2号楼",
      floor: "2层",
      buildingArea: 118.4,
      businessType: "服务",
      operationStatus: "paused",
      assetStatus: "active",
      feeStatus: "overdue",
      relatedPartyCount: 1,
      note: "资料待补全",
    },
    {
      shopNo: "C-106",
      buildingName: "3号楼",
      floor: "1层",
      buildingArea: 64.2,
      businessType: "零售",
      operationStatus: "operating",
      assetStatus: "active",
      feeStatus: "paid",
      relatedPartyCount: 0,
      note: "暂时停用",
    },
  ];
  const generated = Array.from({ length: 64 }, (_, offset) => {
    const index = offset + 5;
    const buildingNo = ((index - 1) % 4) + 1;
    const floorNo = ((index - 1) % 3) + 1;
    const operationStatus =
      index % 7 === 0 ? "paused" : index % 4 === 0 ? "vacant" : "operating";
    return {
      shopNo: `S-${String(index).padStart(3, "0")}`,
      buildingName: `${buildingNo}号楼`,
      floor: `${floorNo}层`,
      buildingArea: 45 + (index % 9) * 7.5,
      businessType: ["零售", "餐饮", "服务"][index % 3] ?? "零售",
      operationStatus,
      assetStatus: "active",
      feeStatus: index % 10 === 0 ? "overdue" : "paid",
      relatedPartyCount: index % 3,
      note: "演示数据",
    } satisfies (typeof featured)[number];
  });

  return [...featured, ...generated].map((item, index) => ({
    id: makeId("shop", index + 1),
    tenantId: scope.tenantId,
    communityId: scope.communityId,
    shopNo: item.shopNo,
    buildingId: item.buildingName ? `building-${item.buildingName}` : null,
    buildingName: item.buildingName,
    floor: item.floor,
    buildingArea: item.buildingArea,
    businessType: item.businessType,
    operationStatus: item.operationStatus,
    assetStatus: item.assetStatus,
    feeStatus: item.feeStatus,
    relatedPartyCount: item.relatedPartyCount,
    note: item.note,
    hasHistory: index < 12,
    hasOpenItems: item.feeStatus === "overdue",
    version: 1,
    createdAt: CREATED_AT,
    updatedAt: CREATED_AT,
  }));
}

function createLedger(
  scope: RepositoryScope,
  index: number,
  ledgerName: string,
  locationType: ParkingLedger["locationType"],
  floors: ParkingFloorConfig[],
  assetStatus: ParkingLedger["assetStatus"],
): ParkingLedger {
  return {
    id: makeId("ledger", index),
    tenantId: scope.tenantId,
    communityId: scope.communityId,
    ledgerName,
    locationType,
    floors,
    numberingRule: { startNo: 1, padding: 3 },
    assetStatus,
    hasHistory: index !== 3,
    hasOpenItems: false,
    version: 1,
    createdAt: CREATED_AT,
    updatedAt: CREATED_AT,
  };
}

function createSpacesForLedger(
  scope: RepositoryScope,
  ledger: ParkingLedger,
  startIndex: number,
): ParkingSpace[] {
  let entityIndex = startIndex;
  const spaces: ParkingSpace[] = [];
  for (const floor of ledger.floors) {
    for (const zone of floor.zones) {
      for (let offset = 0; offset < zone.count; offset += 1) {
        const number = ledger.numberingRule.startNo + offset;
        const occupancyStatus =
          number % 19 === 0
            ? "inactive"
            : number % 11 === 0
              ? "reserved"
              : number % 4 === 0
                ? "vacant"
                : "occupied";
        const parkingFeeStatus =
          occupancyStatus === "occupied" && number % 9 === 0
            ? "overdue"
            : occupancyStatus === "occupied"
              ? "paid"
              : "none";
        const space: ParkingSpace = {
          id: makeId("space", entityIndex),
          tenantId: scope.tenantId,
          communityId: scope.communityId,
          ledgerId: ledger.id,
          spaceNo: createParkingSpaceNo(
            floor.floorNo,
            zone.zoneCode,
            number,
            ledger.numberingRule.padding,
          ),
          floorNo: floor.floorNo,
          zoneCode: zone.zoneCode,
          positionOrder: offset + 1,
          spaceType: "normal",
          mechanicalLevel: null,
          occupancyStatus,
          assetStatus: "active",
          parkingFeeStatus,
          ownerSummary:
            occupancyStatus === "occupied" ? `示例使用人 ${entityIndex}` : "暂未关联",
          vehicleSummary:
            occupancyStatus === "occupied" ? "示例车辆 · 已脱敏" : "暂未登记",
          note: "演示数据",
          hasHistory: occupancyStatus === "occupied",
          hasOpenItems: parkingFeeStatus === "overdue",
          version: 1,
          createdAt: CREATED_AT,
          updatedAt: CREATED_AT,
        };
        // 触发一次派生规则，保证种子数据始终落在可展示状态内。
        getParkingDisplayStatus(space);
        spaces.push(space);
        entityIndex += 1;
      }
    }
  }
  return spaces;
}

export function createDemoState(scope: RepositoryScope): AssetRepositoryState {
  const ledgers = [
    createLedger(scope, 1, "地下停车场", "underground", [
      {
        floorNo: "B1",
        zones: [
          { zoneCode: "A", count: 50 },
          { zoneCode: "B", count: 50 },
        ],
      },
      {
        floorNo: "B2",
        zones: [
          { zoneCode: "A", count: 50 },
          { zoneCode: "B", count: 50 },
          { zoneCode: "C", count: 40 },
        ],
      },
    ], "active"),
    createLedger(scope, 2, "东侧地面停车区", "ground", [
      { floorNo: "G1", zones: [{ zoneCode: "A", count: 68 }] },
    ], "active"),
    createLedger(scope, 3, "访客临停区", "ground", [
      { floorNo: "G1", zones: [{ zoneCode: "V", count: 24 }] },
    ], "active"),
  ];

  const parkingSpaces: ParkingSpace[] = [];
  let startIndex = 1;
  for (const ledger of ledgers) {
    const current = createSpacesForLedger(scope, ledger, startIndex);
    parkingSpaces.push(...current);
    startIndex += current.length;
  }

  return {
    shops: buildShops(scope),
    parkingLedgers: ledgers,
    parkingSpaces,
    idempotencyRecords: {},
  };
}
