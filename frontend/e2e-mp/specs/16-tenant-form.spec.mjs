import {
  allByClass,
  byClass,
  byState,
  byTestId,
  elementText,
  tapButtonByText,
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
  id: "tenant-form",
  title: "租户信息表单：标题、必填与手机号校验",
  async run(ctx) {
    if (!ctx.sample.room) {
      ctx.skip("当前小区没有户号样本");
    }
    const url = `/pages/building-extra/room-tenant/index?room_id=${encodeURIComponent(
      ctx.sample.room.room_id,
    )}`;
    const page = await ctx.reLaunchAny(url);
    if (!ctx.pathIs(page, "/pages/building-extra/room-tenant/index")) {
      ctx.skip(`租户页被重定向到 ${page?.path ?? "未知页面"}`);
    }
    await waitForSettled(page).catch(() => {});
    if (await byState(page, "no-permission")) {
      ctx.skip("当前账号没有楼栋写权限");
    }
    ctx.assert(!(await byState(page, "error")), "租户信息页加载失败");

    const title = await byClass(page, "page-nav-header__title");
    const titleText = title ? (await elementText(title)).trim() : "";
    ctx.assert(
      titleText === "添加租户信息" || titleText === "修改租户信息",
      `租户页标题异常：${titleText}`,
    );

    const name = await byTestId(page, "tenant-name");
    const phone = await byTestId(page, "tenant-phone");
    ctx.assert(name, "租户表单缺少姓名输入框");
    ctx.assert(phone, "租户表单缺少手机号输入框");

    await name.input("");
    ctx.assert(await tapButtonByText(page, "保存"), "找不到租户保存按钮");
    await ctx.sleep(400);
    const nameError = await fieldErrorText(page);
    ctx.assert(
      nameError.includes("请输入姓名"),
      `租户姓名为空时没有提示：${nameError}`,
    );

    await name.input(`租户校验-${Date.now().toString(36).slice(-5)}`);
    await phone.input("123");
    ctx.assert(await tapButtonByText(page, "保存"), "找不到租户保存按钮");
    await ctx.sleep(400);
    const phoneError = await fieldErrorText(page);
    ctx.assert(
      phoneError.includes("11 位手机号"),
      `租户手机号格式错误时没有提示：${phoneError}`,
    );

    ctx.note(`租户表单「${titleText}」必填与手机号校验通过；未保存`);
    await ctx.screenshot("tenant-form-validation");
  },
};
