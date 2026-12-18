import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const statisticsPage = readFileSync(resolve(root, "src/pages/statistics/index.vue"), "utf8");
const arrearsPage = readFileSync(resolve(root, "src/pages/statistics/arrears/index.vue"), "utf8");

describe("欠费户列表可点进户详情", () => {
  it("统计页欠费行是可点按钮并跳转户详情", () => {
    expect(statisticsPage).toMatch(/payment-rooms__row"\s*\n?\s*role="button"/);
    expect(statisticsPage).toMatch(/openArrearsRoom\(room\.roomId\)/);
    expect(statisticsPage).toMatch(/\/pages\/building-extra\/room\/index\?room_id=/);
  });

  it("欠费模块页列表可点并跳转户详情", () => {
    expect(arrearsPage).toMatch(/class="arrears-item"\s+role="button"/);
    expect(arrearsPage).toMatch(/openRoom\(item\.room_id\)/);
    expect(arrearsPage).toMatch(/\/pages\/building-extra\/room\/index\?room_id=/);
  });
});
