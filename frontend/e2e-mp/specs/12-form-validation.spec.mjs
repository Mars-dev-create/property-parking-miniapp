import {
  byClass,
  elementText,
  waitForSettled,
} from "../helpers.mjs";

export default {
  id: "form-validation",
  title: "车库必填校验与保存前拦截",
  async run(ctx) {
    const page = await ctx.reLaunch("/pages/parking-extra/ledger-form/index");
    await waitForSettled(page).catch(() => {});
    const nameInput = await byClass(page, "asset-input");
    if (!nameInput) {
      ctx.skip("车库表单不可用或当前账号没有车位写权限");
    }

    await nameInput.input("");
    const current = await ctx.currentPage();
    const bottomSave = await byClass(current, "bottom-button--primary");
    if (!bottomSave) {
      ctx.skip("找不到车库保存按钮");
    }
    await bottomSave.tap();
    await ctx.sleep(500);

    const error = await byClass(current, "asset-error");
    ctx.assert(Boolean(error), "车库名称为空时没有显示校验错误");
    const errorText = (await elementText(error)).trim();
    ctx.assert(
      errorText.includes("请填写车库名称"),
      `车库必填错误文案异常：${errorText}`,
    );

    await ctx.screenshot("form-validation-garage");
    ctx.note("车库名称为空时被客户端拦截");
  },
};
