import {
  allByClass,
  byClass,
  byState,
  byTestId,
  elementText,
  waitForSettled,
} from "../helpers.mjs";

export default {
  id: "shop-utility",
  title: "商铺水电类型切换与表计记录只读检查",
  async run(ctx) {
    const shop = ctx.sample.shop;
    if (!shop) {
      ctx.skip("当前小区没有商铺样本");
    }
    const url = `/pages/shop-extra/utility/index?shop_id=${encodeURIComponent(
      shop.shop_id,
    )}`;
    const page = await ctx.reLaunchAny(url);
    if (!ctx.pathIs(page, "/pages/shop-extra/utility/index")) {
      ctx.skip(`商铺水电页被重定向到 ${page?.path ?? "未知页面"}`);
    }
    await waitForSettled(page).catch(() => {});
    if (await byState(page, "no-permission")) {
      ctx.skip("当前账号没有商铺水电查看权限");
    }
    ctx.assert(!(await byState(page, "error")), "商铺水电页加载失败");

    ctx.assert(
      Boolean(await byTestId(page, "utilities-section")),
      "缺少表计组件",
    );
    ctx.assert(
      Boolean(await byTestId(page, "utility-summary")),
      "缺少水电汇总条",
    );
    const water = await byTestId(page, "utility-type-water");
    const electricity = await byTestId(page, "utility-type-electricity");
    ctx.assert(Boolean(water && electricity), "缺少水电类型切换");

    await electricity.tap();
    await ctx.sleep(500);
    const activeElectricity = await byClass(
      page,
      "utility-type-switch__button--active",
    );
    ctx.assert(
      activeElectricity &&
        (await elementText(activeElectricity)).includes("电"),
      "电表切换后激活态没有迁移",
    );

    const meter = await byClass(page, "meter-card");
    const meterEmpty = await byClass(page, "meter-empty");
    ctx.assert(
      Boolean(meter || meterEmpty),
      "水电页既没有表计卡也没有未登记提示",
    );
    const records = await allByClass(page, "utility-record");
    if (records.length) {
      const count = await byClass(page, "utility-history__count");
      ctx.assert(Boolean(count), "有水电记录但缺少记录数量");
      ctx.note(
        `电表记录 ${records.length} 条，数量文案：${(await elementText(count)).trim()}`,
      );
    } else {
      ctx.note("当前账期没有水电记录");
    }
    await ctx.screenshot("shop-utility-readonly");
  },
};
