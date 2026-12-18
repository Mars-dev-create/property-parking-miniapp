import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const vue = readFileSync(resolve(root, "src/pages/shop/components/ShopFilesSection.vue"), "utf8");
const ledger = readFileSync(resolve(root, "src/pages/shop/index.vue"), "utf8");

describe("商铺门头图档案", () => {
  it("可写态用 4:3 加号占位而不是选择图片按钮", () => {
    expect(vue).toMatch(/data-testid="choose-shop-image"/);
    expect(vue).toMatch(/shop-file-tile--add/);
    expect(vue).toMatch(/shop-file-tile__plus/);
    expect(vue).not.toMatch(/选择图片/);
    expect(vue).not.toMatch(/重新选择/);
    const addSlice = vue.slice(
      vue.indexOf('data-testid="choose-shop-image"'),
      vue.indexOf('data-testid="choose-shop-image"') + 280,
    );
    expect(addSlice).not.toMatch(/<AppButton/);
    expect(addSlice).not.toMatch(/<button/);
    expect(vue).toMatch(/padding-top: 75%/);
  });

  it("已上传图在格子里可见，确认裁剪仍走 upload-shop-image", () => {
    expect(vue).toMatch(/shop-file-tile__image/);
    expect(vue).toMatch(/mode="aspectFill"/);
    expect(vue).toMatch(/data-testid="upload-shop-image"/);
    expect(vue).toMatch(/调整门头图/);
    expect(vue).toMatch(/使用此裁剪/);
    expect(vue).toMatch(/storefrontMatchesTarget/);
    expect(vue).toMatch(/exportStorefrontJpeg/);
  });

  it("列表行改为按楼栋分组的紧凑铺位行，不再加载门头图", () => {
    expect(ledger).toMatch(/shopGroups/);
    expect(ledger).toMatch(/shop-row--compact/);
    expect(ledger).toMatch(/shop-row__no-block/);
    expect(ledger).toMatch(/shop-row__sub/);
    expect(ledger).not.toMatch(/loadShopCover/);
    expect(ledger).not.toMatch(/shop-row__thumb-image/);
  });
});
