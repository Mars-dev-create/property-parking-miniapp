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
  id: "shop-fee",
  title: "商铺费身份、汇总与账单只读检查",
  async run(ctx) {
    const shop = ctx.sample.shop;
    if (!shop) {
      ctx.skip("当前小区没有商铺样本");
    }
    const url = `/pages/shop-extra/fee/index?shop_id=${encodeURIComponent(
      shop.shop_id,
    )}`;
    const page = await ctx.reLaunchAny(url);
    if (!ctx.pathIs(page, "/pages/shop-extra/fee/index")) {
      ctx.skip(`商铺费页被重定向到 ${page?.path ?? "未知页面"}`);
    }
    await waitForSettled(page).catch(() => {});
    if (await byState(page, "no-permission")) {
      ctx.skip("当前账号没有商铺费查看权限");
    }
    ctx.assert(!(await byState(page, "error")), "商铺费页面加载失败");

    const identity = await byTestId(page, "fee-identity");
    ctx.assert(Boolean(identity), "缺少商铺身份卡");
    ctx.assert(
      (await elementText(identity)).includes(shop.shop_no),
      "商铺身份卡没有显示门牌号",
    );

    const summary = await byTestId(page, "fee-summary");
    ctx.assert(Boolean(summary), "缺少费用汇总条");
    const summaryLabels = (
      await Promise.all(
        (await allByClass(page, "summary-cell__label")).map(elementText),
      )
    ).map((text) => text.trim());
    ctx.assert(summaryLabels.length === 3, "费用汇总不是三格");
    ctx.assert(
      ["应缴", "已缴", "未缴"].every((label) => summaryLabels.includes(label)),
      `费用汇总标签异常：${summaryLabels.join(",")}`,
    );

    const section = await byTestId(page, "shop-billing-section");
    ctx.assert(Boolean(section), "缺少商铺费账单区");
    const rows = await allByClass(page, "bill-row");
    if (rows.length) {
      await (await byClass(page, "bill-row__main")).tap();
      await ctx.waitFor(() => byClass(page, "bill-row__actions"), {
        timeout: 6_000,
        label: "账单操作区",
      });
      const payments = await allBySelector(
        page,
        '[data-testid^="record-shop-payment-"]',
      );
      ctx.assert(payments.length > 0, "展开账单后没有登记缴费入口");
      ctx.note(`商铺费账单 ${rows.length} 条，首条已展开检查`);
    } else {
      ctx.assert(
        Boolean(await byTestId(page, "shop-bill-empty")),
        "无账单时没有空态提示",
      );
      ctx.note("当前商铺暂无账单，空态正常");
    }
    await ctx.screenshot("shop-fee-readonly");
  },
};
