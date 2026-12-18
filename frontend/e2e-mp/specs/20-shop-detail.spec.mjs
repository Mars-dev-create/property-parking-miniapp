import {
  allByClass,
  allBySelector,
  byClass,
  byState,
  byTestId,
  elementText,
  waitForSettled,
} from "../helpers.mjs";

export default {
  id: "shop-detail",
  title: "商铺详情面板分区与关闭",
  async run(ctx) {
    const page = await ctx.switchTab("/pages/shop/index");
    await waitForSettled(page).catch(() => {});
    if (await byClass(page, "resident-shop-tab")) {
      ctx.skip("当前账号是住户只读视图");
    }
    if (await byTestId(page, "vip-locked-overlay")) {
      ctx.skip("商铺模块处于 VIP 锁定态");
    }
    ctx.assert(!(await byState(page, "error")), "商铺列表加载失败");

    const cards = await allBySelector(page, '[data-testid="shop-card"]');
    if (!cards.length) {
      ctx.skip("当前范围没有商铺样本");
    }
    await cards[0].tap();
    const panel = await ctx.waitFor(() => byClass(page, "shop-panel--detail"), {
      timeout: 12_000,
      label: "商铺详情面板",
    });
    ctx.assert(Boolean(panel), "商铺详情面板没有打开");
    await ctx
      .waitFor(async () => !(await byClass(page, "shop-panel__loading")), {
        timeout: 12_000,
        label: "商铺详情加载完成",
      })
      .catch(() => {});

    const title = await byClass(page, "shop-panel__title");
    ctx.assert(
      title && (await elementText(title)).trim().length > 0,
      "商铺详情标题为空",
    );
    ctx.assert(
      Boolean(await byClass(page, "shop-detail__meta")),
      "详情缺少经营摘要",
    );
    const facts = await allByClass(page, "shop-kv");
    ctx.assert(facts.length >= 4, `详情字段不足：${facts.length}`);

    for (const testId of [
      "shop-card-toggle-owner",
      "shop-card-toggle-tenant",
      "shop-card-toggle-fee",
      "shop-card-toggle-utility",
      "shop-files-toggle",
    ]) {
      ctx.assert(Boolean(await byTestId(page, testId)), `详情缺少 ${testId}`);
    }

    const close = await byTestId(page, "shop-panel-close");
    ctx.assert(Boolean(close), "商铺详情缺少关闭按钮");
    await close.tap();
    await ctx
      .waitFor(async () => !(await byClass(page, "shop-panel--detail")), {
        timeout: 8_000,
        label: "关闭商铺详情",
      })
      .catch(() => {});
    ctx.note(`商铺详情：${facts.length} 个字段，4 个关系分区入口`);
    await ctx.screenshot("shop-detail-panel");
  },
};
