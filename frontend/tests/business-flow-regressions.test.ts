import { beforeEach, describe, expect, it } from "vitest";
import { createPinia, setActivePinia } from "pinia";

import scopesPage from "@/pages/onboarding/scopes/index.vue?raw";
import utilityPage from "@/pages/shop-extra/utility/index.vue?raw";
import utilitySection from "@/components/utilities/RoomUtilitiesSection.vue?raw";
import membersPage from "@/pages/profile/members/index.vue?raw";
import statisticsPage from "@/pages/statistics/index.vue?raw";
import shopPage from "@/pages/shop/index.vue?raw";
import roomFeePage from "@/pages/building-extra/room-fee/index.vue?raw";
import { useStatisticsStore } from "@/stores/statistics";

function between(source: string, start: string, end: string): string {
  const startIndex = source.indexOf(start);
  const endIndex = source.indexOf(end, startIndex + start.length);
  return startIndex >= 0 && endIndex > startIndex ? source.slice(startIndex, endIndex) : "";
}

describe("新建小区后进入新小区", () => {
  it("创建成功后先绑定新小区作用域，再记住并切换", () => {
    const flow = between(
      scopesPage,
      "async function createCommunityFromSelection",
      "function handleStateAction",
    );

    expect(flow).toMatch(/const createdScope = refreshed\.find\(/);
    expect(flow).toMatch(/if \(!createdScope\) throw new Error/);
    expect(flow).toMatch(/await bindAvailableScope\(createdScope, scopeStore\);/);
    expect(flow).toMatch(/rememberScope\(sessionStore\.userId, createdScope\);/);
    expect(flow.indexOf("await bindAvailableScope(createdScope, scopeStore)")).toBeGreaterThan(
      flow.indexOf("if (!createdScope)"),
    );
    expect(flow.indexOf("rememberScope(sessionStore.userId, createdScope)")).toBeGreaterThan(
      flow.indexOf("await bindAvailableScope(createdScope, scopeStore)"),
    );
  });
});

describe("商铺水电页水电类型", () => {
  it("页面有独立的水/电切换，并把类型同步给组件与汇总筛选", () => {
    expect(utilityPage).toContain('data-testid="utility-type-switch"');
    expect(utilityPage).toMatch(/@click="utilityType = type"/);
    expect(utilityPage).toContain('v-model:type="utilityType"');
    expect(utilityPage).toMatch(/record\.utility_type === utilityType\.value/);
    expect(utilityPage).toMatch(/utilityType\.value === "water" \? "吨" : "度"/);
  });

  it("组件支持受控 type，并在页面切换时回传 update:type", () => {
    expect(utilitySection).toContain("type?: UtilityType");
    expect(utilitySection).toContain('"update:type": [value: UtilityType]');
    expect(utilitySection).toMatch(/get: \(\) => props\.type \?\? fallbackType\.value/);
    expect(utilitySection).toMatch(/emit\("update:type", value\)/);
  });
});

describe("成员群组筛选与搜索", () => {
  it("搜索/刷新分页请求保留 group_id，清空关键词也走同一条路径", () => {
    const reload = between(
      membersPage,
      "async function reloadMembers",
      "async function loadMoreMembers",
    );

    expect(reload).toMatch(/filterGroupId\.value \? \{ group_id: filterGroupId\.value \}/);
    expect(reload).toMatch(/memberQuery\.value\.trim\(\) \? \{ query: memberQuery\.value\.trim\(\) \}/);
  });
});

describe("统计页小区切换", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
  });

  it("监听租户/小区变化，重置旧筛选并重新初始化", () => {
    expect(statisticsPage).toMatch(
      /watch\(\s*\(\) => \[scopeStore\.tenantId, scopeStore\.communityId\] as const/,
    );
    expect(statisticsPage).toContain("statisticsStore.resetForScopeChange();");
    expect(statisticsPage).toMatch(/void initialize\(\);/);
  });

  it("store 重置会清掉旧楼栋/车库筛选、筛选项和仪表盘", () => {
    const store = useStatisticsStore();
    store.filters = {
      year: 2026,
      month: 7,
      building_id: "building-old",
      parking_ledger_id: "ledger-old",
      data_type: "property_fee",
    };
    store.filterOptions = {
      years: [2026],
      buildings: [{ id: "building-old", label: "旧楼栋" }],
      parking_ledgers: [{ id: "ledger-old", label: "旧车库" }],
      data_types: ["all", "property_fee"],
      available_export_keys: [],
    };
    store.dashboard = { cards: [] } as never;

    store.resetForScopeChange();

    expect(store.filters).toEqual({ year: 2026, month: 7, data_type: "all" });
    expect(store.filterOptions).toBeNull();
    expect(store.dashboard).toBeNull();
  });
});

describe("独立商铺筛选", () => {
  it("选中期间循环加载后续分页，达到上限或请求失败时停止并如实说明", () => {
    expect(shopPage).toContain("const INDEPENDENT_SCAN_LIMIT = 200;");

    const scan = between(
      shopPage,
      "async function scanIndependentShopPages",
      "async function fetchShops",
    );
    expect(scan).toMatch(
      /while \(shopsStore\.hasMore && shopsStore\.items\.length < INDEPENDENT_SCAN_LIMIT\)/,
    );
    expect(scan).toMatch(/await shopsStore\.loadMore\(\)/);
    expect(scan).toMatch(/independentScanIncomplete\.value = true/);
    expect(shopPage).toMatch(/if \(scanning\) await scanIndependentShopPages\(\)/);
    expect(shopPage).toMatch(/if \(buildingFilter\.value === independentBuilding\) \{[\s\S]*?scanIndependentShopPages\(\)/);
    expect(shopPage).toContain("已扫描前 ${INDEPENDENT_SCAN_LIMIT} 间商铺");
    expect(shopPage).toMatch(/已扫描 \$\{shopsStore\.items\.length\} 间/);
  });
});

describe("全年物业费生成", () => {
  it("默认不再预填 1200 元，标签说明是每月固定金额", () => {
    expect(roomFeePage).not.toContain('"1200.00"');
    expect(roomFeePage).toMatch(/amount: "",/);
    expect(roomFeePage).toContain("每月固定金额（元）");
  });

  it("提交前显示每月 × 12 的合计预览，空值或 0 会被拦截", () => {
    expect(roomFeePage).toMatch(/const createMonthlyPreview = computed/);
    expect(roomFeePage).toContain("× 12 个月 = 合计");
    expect(roomFeePage).toContain('data-testid="room-fee-year-preview"');
    expect(roomFeePage).toContain("请填写每月固定金额，且必须大于 0");
  });
});

describe("商铺经营状态创建选项", () => {
  it("新建/批量不提供待核验，编辑存量待核验时仍能显示当前值", () => {
    expect(shopPage).toContain(
      'const creatableOperationOptions = SHOP_OPERATION_OPTIONS.filter(',
    );
    expect(shopPage).toContain('option.value !== "unverified"');
    expect(shopPage).toContain("draft.operationStatus === \"unverified\"");
    expect(shopPage).toContain(':options="creatableOperationOptions"');
    expect(shopPage).toContain(':options="formOperationOptions"');
  });
});
