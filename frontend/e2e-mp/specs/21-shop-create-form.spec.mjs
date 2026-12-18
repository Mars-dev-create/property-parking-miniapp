import {
  allByClass,
  byClass,
  byState,
  byTestId,
  elementText,
  tapClass,
  tapTestId,
  waitForSettled,
} from "../helpers.mjs";

export default {
  id: "shop-create-form",
  title: "新建商铺表单结构与必填拦截",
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

    const create = await byClass(page, "shop-toolbar__create");
    if (!create) {
      ctx.skip("当前账号没有新建商铺入口");
    }
    ctx.assert(await tapClass(page, "shop-toolbar__create"), "无法点击新建商铺");
    await ctx.waitFor(() => byClass(page, "shop-panel--create"), {
      timeout: 10_000,
      label: "新建商铺面板",
    });

    ctx.assert(Boolean(await byClass(page, "shop-form")), "缺少商铺表单");
    ctx.assert(
      Boolean(await byTestId(page, "submit-shop")),
      "缺少创建按钮",
    );
    const errorsBefore = await allByClass(page, "app-field__message--error");
    ctx.assert(errorsBefore.length === 0, "初始表单不应有错误");

    await tapTestId(page, "submit-shop");
    await ctx.waitFor(
      async () => (await allByClass(page, "app-field__message--error")).length > 0,
      { timeout: 6_000, label: "商铺必填错误" },
    );
    const errors = await allByClass(page, "app-field__message--error");
    const texts = (await Promise.all(errors.map(elementText))).map((text) =>
      text.trim(),
    );
    ctx.assert(
      texts.some(
        (text) =>
          text.includes("请输入商户门牌号") || text.includes("商铺面积"),
      ),
      `商铺必填错误未出现：${texts.join(" | ")}`,
    );

    const back = await byClass(page, "shop-panel__back");
    if (back) {
      await back.tap();
      await ctx
        .waitFor(async () => !(await byClass(page, "shop-panel--create")), {
          timeout: 8_000,
          label: "关闭新建商铺",
        })
        .catch(() => {});
    }
    ctx.note("新建商铺空表单被客户端校验拦截，未提交");
    await ctx.screenshot("shop-create-validation");
  },
};
