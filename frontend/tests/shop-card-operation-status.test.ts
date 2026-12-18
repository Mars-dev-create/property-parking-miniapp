import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const page = readFileSync(resolve(root, "src/pages/shop/index.vue"), "utf8");

describe("商铺资料卡片展示经营状态", () => {
  it("列表徽章和编辑副标题用 operation_status，不再把 active 标成使用中", () => {
    expect(page).toMatch(
      /shop-row__status--\$\{shop\.operation_status\}[\s\S]*shopListStatusLabel\(shop\.operation_status\)/,
    );
    expect(page).toMatch(/shopOperationLabel\(selectedShop\.operation_status\)/);
    expect(page).not.toMatch(/shopStatusLabel\(shop\.status\)/);
    expect(page).not.toMatch(/shopStatusLabel\(selectedShop\.status\)/);
    expect(page).not.toMatch(/shop-row__status--\$\{shop\.status\}/);

    const css = page.slice(page.indexOf(".shop-row__status {"), page.indexOf(".shop-more {"));
    expect(css).toMatch(/shop-row__status--renovating/);
    expect(css).toMatch(/shop-row__status--leased/);
    expect(css).not.toMatch(/shop-row__status--active/);
  });
});
