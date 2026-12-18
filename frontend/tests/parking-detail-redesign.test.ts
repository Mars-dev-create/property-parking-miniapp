import { describe, expect, it } from "vitest";

import detailPage from "@/pages/parking-extra/detail/index.vue?raw";
import quickSheet from "@/pages/parking-extra/components/ParkingQuickSheet.vue?raw";

describe("车位详情改版（第三轮）", () => {
  it("基础信息网格只上屏契约里存在的字段", () => {
    for (const key of ["车位编号", "车位类型", "区域位置", "使用状态", "车位费状态", "显示顺序"]) {
      expect(detailPage).toContain(`{ key: "${key}"`);
    }
    // 稿子里有「产权性质」，但车位数据里没有这个字段：不允许把它加成一行
    expect(detailPage).not.toContain('{ key: "产权性质"');
  });

  it("底部只剩一个主入口，编辑入口保留在基础信息卡", () => {
    const bar = detailPage.slice(detailPage.indexOf("<BottomActionBar"), detailPage.indexOf("<ParkingQuickSheet"));
    expect(bar).toContain("车位操作");
    expect(bar).not.toContain("编辑车位");
    expect(quickSheet).not.toContain('data-testid="parking-quick-row-edit"');
    expect(quickSheet).not.toMatch(/edit:\s*\[\];/);
    expect(detailPage).not.toMatch(/@edit="quickSheetOpen = false; edit\(\)"/);
    expect(detailPage).toContain('data-testid="parking-detail-edit"');
  });

  it("车辆独立成段，读不到摘要时给出中性文案", () => {
    expect(detailPage).toContain("绑定车辆");
    expect(detailPage).toContain("暂无绑定车辆");
  });
});
