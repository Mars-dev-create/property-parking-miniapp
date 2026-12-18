import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");

function read(relativePath: string): string {
  return readFileSync(resolve(root, relativePath), "utf8");
}

const parkingLayout = read("src/pages/parking/layout/index.vue");
const parkingDetail = read("src/pages/parking-extra/detail/index.vue");
const parkingSubjects = read("src/pages/parking-extra/subjects/index.vue");
const ledgerForm = read("src/pages/parking-extra/ledger-form/index.vue");
const buildingIndex = read("src/pages/building/index.vue");
const buildingDetail = read("src/pages/building-extra/detail/index.vue");
const shopIndex = read("src/pages/shop/index.vue");
const statisticsStore = read("src/stores/statistics.ts");

describe("资产删除后不残留旧对象", () => {
  it("车位页清空已删除车库的搜索、状态和楼层分区筛选", () => {
    expect(parkingLayout).toContain("function clearSelectedLedgerView()");
    expect(parkingLayout).toMatch(
      /clearSelectedLedgerView\(\) \{[\s\S]*parkingDisplayStatus = undefined;[\s\S]*query\.value = "";/,
    );
    expect(parkingLayout).toContain("if (ledger.value?.id !== requestedId)");
  });

  it("车位详情与主体页在车位本体加载失败时清掉旧车位", () => {
    for (const source of [parkingDetail, parkingSubjects]) {
      expect(source).toContain("function clearSpaceView()");
      expect(source).toMatch(
        /catch \(error\) \{[\s\S]*clearSpaceView\(\);[\s\S]*loadError\.value = getAssetErrorMessage\(error\);/,
      );
    }
  });

  it("车库编辑页读取失败后禁用保存与删除", () => {
    expect(ledgerForm).toContain("const loadFailed = ref(false)");
    expect(ledgerForm).toMatch(/loadFailed\.value = true;[\s\S]*draftStore\.resetDraft\(\)/);
    expect(ledgerForm).toContain("if (loadFailed.value)");
    expect(ledgerForm).toContain("disabled: loadFailed ||");
  });

  it("楼栋列表删除或刷新失败都会清空选中楼栋", () => {
    expect(buildingIndex).toContain("function clearSelectedBuildingState()");
    expect(buildingIndex).toMatch(
      /statisticsBuildingId\.value = "";[\s\S]*clearSelectedBuildingState\(\);[\s\S]*await loadBuildings\(\);/,
    );
    expect(buildingIndex).toMatch(
      /catch \(error\) \{[\s\S]*clearSelectedBuildingState\(\);/,
    );
  });

  it("楼栋详情删除成功后立即卸掉详情，避免重复删除", () => {
    expect(buildingDetail).toMatch(
      /await deleteBuilding\([\s\S]*building\.value = null;[\s\S]*status\.value = "loading";/,
    );
  });
});

describe("商铺删除与刷新竞态", () => {
  it("删除中禁止重复提交", () => {
    expect(shopIndex).toContain("const deletingShop = ref(false)");
    expect(shopIndex).toContain("if (deletingShop.value) return");
    expect(shopIndex).toContain(':loading="deletingShop"');
    expect(shopIndex).toContain(':disabled="deletingShop"');
  });

  it("关闭面板时作废在途详情请求", () => {
    expect(shopIndex).toMatch(
      /function resetPanelState\(\) \{[\s\S]*panelRequestVersion \+= 1;/,
    );
  });

  it("聚合详情 404 时关闭已删除商铺面板", () => {
    expect(shopIndex).toMatch(
      /error\.statusCode === 404\) \{[\s\S]*resetPanelState\(\);/,
    );
  });

  it("楼栋被删后清除指向它的商铺筛选", () => {
    expect(shopIndex).toMatch(
      /!buildings\.value\.some\(\(item\) => item\.building_id === buildingFilter\.value\)[\s\S]*buildingFilter\.value = "";/,
    );
  });
});

describe("统计筛选不保留已删除资产 ID", () => {
  it("加载筛选项后校验楼栋和车库仍存在", () => {
    expect(statisticsStore).toContain("const buildingExists =");
    expect(statisticsStore).toContain("const ledgerExists =");
    expect(statisticsStore).toContain("delete next.building_id");
    expect(statisticsStore).toContain("delete next.parking_ledger_id");
  });
});
