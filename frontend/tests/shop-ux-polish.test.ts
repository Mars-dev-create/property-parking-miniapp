import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");

function read(relativePath: string): string {
  return readFileSync(resolve(root, relativePath), "utf8");
}

const utility = read("src/pages/shop-extra/utility/index.vue");
const owner = read("src/pages/shop-extra/owner/index.vue");
const tenant = read("src/pages/shop-extra/tenant/index.vue");
const subjects = read("src/pages/shop-extra/components/ShopSubjectsSection.vue");

describe("商铺二级页文案一致性", () => {
  it("水电页与商铺费页一样标记独立商铺", () => {
    expect(utility).toContain('next.building_name || "独立商铺"');
    expect(utility).toContain("${next.area_sqm} ㎡");
  });

  it("业主和租户未登记时给出空态说明", () => {
    expect(owner).toContain('empty-hint="还没有登记业主。可以先添加业主信息，或绑定已有主体。"');
    expect(tenant).toContain('empty-hint="还没有登记租户。可以先添加租户信息，或绑定已有主体。"');
    expect(subjects).toContain("emptyHint?: string");
    expect(subjects).toContain('class="shop-section__empty-hint"');
  });
});
