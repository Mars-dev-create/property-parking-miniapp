import {
  allByClass,
  byClass,
  byState,
  byTestId,
  elementText,
  tapButtonByText,
  tapByText,
  waitForSettled,
} from "../helpers.mjs";

async function fieldErrorText(page) {
  const errors = await allByClass(page, "app-field__message--error");
  for (const error of errors) {
    const text = (await elementText(error)).trim();
    if (text) return text;
  }
  return "";
}

export default {
  id: "owner-form",
  title: "业主信息表单：主体切换与必填/手机号校验",
  async run(ctx) {
    if (!ctx.sample.room) {
      ctx.skip("当前小区没有户号样本");
    }
    const url = `/pages/building-extra/room-owner/index?room_id=${encodeURIComponent(
      ctx.sample.room.room_id,
    )}`;
    const page = await ctx.reLaunchAny(url);
    if (!ctx.pathIs(page, "/pages/building-extra/room-owner/index")) {
      ctx.skip(`业主页被重定向到 ${page?.path ?? "未知页面"}`);
    }
    await waitForSettled(page).catch(() => {});
    if (await byState(page, "no-permission")) {
      ctx.skip("当前账号没有楼栋写权限");
    }
    ctx.assert(!(await byState(page, "error")), "业主信息页加载失败");

    const title = await byClass(page, "page-nav-header__title");
    const titleText = title ? (await elementText(title)).trim() : "";
    ctx.assert(
      titleText.includes("业主信息"),
      `业主页标题异常：${titleText}`,
    );

    const name = await byTestId(page, "owner-name");
    const phone = await byTestId(page, "owner-phone");
    ctx.assert(name, "自然人业主缺少姓名输入框");
    ctx.assert(phone, "自然人业主缺少手机号输入框");

    await tapByText(page, "企业主体", "subject-type-pill");
    await ctx
      .waitFor(() => byTestId(page, "owner-org-name"), {
        timeout: 5_000,
        label: "企业主体表单",
      })
      .catch(() => null);
    ctx.assert(
      Boolean(await byTestId(page, "owner-org-name")),
      "切换企业主体后没有企业名称输入框",
    );
    ctx.assert(
      Boolean(await byTestId(page, "owner-credit-code")),
      "切换企业主体后没有信用代码输入框",
    );
    await tapByText(page, "自然人", "subject-type-pill");
    await ctx
      .waitFor(() => byTestId(page, "owner-name"), {
        timeout: 5_000,
        label: "自然人业主表单",
      })
      .catch(() => null);
    ctx.assert(
      Boolean(await byTestId(page, "owner-name")),
      "切回自然人后姓名输入框消失",
    );

    const activeName = await byTestId(page, "owner-name");
    const activePhone = await byTestId(page, "owner-phone");
    await activeName.input("");
    ctx.assert(await tapButtonByText(page, "保存"), "找不到业主保存按钮");
    await ctx.sleep(400);
    const nameError = await fieldErrorText(page);
    ctx.assert(
      nameError.includes("请输入姓名"),
      `业主姓名为空时没有提示：${nameError}`,
    );

    await activeName.input(`业主校验-${Date.now().toString(36).slice(-5)}`);
    await activePhone.input("123");
    ctx.assert(await tapButtonByText(page, "保存"), "找不到业主保存按钮");
    await ctx.sleep(400);
    const phoneError = await fieldErrorText(page);
    ctx.assert(
      phoneError.includes("11 位手机号"),
      `业主手机号格式错误时没有提示：${phoneError}`,
    );

    ctx.note("业主主体切换、姓名必填、手机号格式校验通过；未保存");
    await ctx.screenshot("owner-form-validation");
  },
};
