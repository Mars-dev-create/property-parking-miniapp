import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const page = readFileSync(resolve(root, "src/pages/shop/index.vue"), "utf8");
const model = readFileSync(resolve(root, "src/pages/shop/model.ts"), "utf8");

describe("商铺筛选面板", () => {
  it("用底部弹层展示关键词、楼栋、经营状态和经营类型", () => {
    const markup = page.slice(
      page.indexOf('class="shop-filter-layer"'),
      page.indexOf('class="shop-notice"'),
    );
    expect(markup).toContain('aria-label="商铺筛选"');
    expect(markup).toContain("搜索商户门牌号/名称/楼栋名或联系人");
    expect(markup).toContain("所属楼栋");
    expect(markup).toContain("经营状态");
    expect(markup).toContain("经营类型");
    expect(markup).toContain("独立商铺");
    expect(markup).toContain("SHOP_OPERATION_FILTER_OPTIONS");
    expect(markup).toContain("SHOP_BUSINESS_FILTER_OPTIONS");
    expect(model).toContain('label: "全部经营状态"');
    expect(model).toContain('label: "全部经营类型"');
    expect(markup).toContain(">清除<");
    expect(markup).toContain("应用筛选");
    expect(markup).not.toContain("shop-filters__grid");
    expect(markup).not.toContain("AppSelectField");

    const css = page.slice(page.indexOf(".shop-filter-layer {"), page.indexOf(".shop-notice {"));
    expect(css).toMatch(/align-items: flex-end/);
    expect(css).toMatch(/border-radius: \$radius-pill/);
    expect(css).toMatch(/shop-filter-chip--active/);
    expect(page).not.toMatch(
      /@media \(max-width: 360px\) \{[\s\S]*\.shop-filters__actions[\s\S]*grid-template-columns: 1fr/,
    );
  });
});
