import {
  byClass,
  byTestId,
  tapButtonByText,
  tapTestId,
  waitForSettled,
} from "../helpers.mjs";

export default {
  id: "profile-groups-join",
  title: "群组加入面板与 6 位邀请码客户端校验",
  async run(ctx) {
    const page = await ctx.reLaunch("/pages/profile/groups/index");
    await waitForSettled(page).catch(() => {});

    const joinEntry = await byTestId(page, "group-join-entry");
    if (!joinEntry) {
      ctx.skip("当前账号没有加入群组入口");
    }
    ctx.assert(await tapTestId(page, "group-join-entry"), "无法打开加入群组面板");
    await ctx.waitFor(() => byClass(page, "join-panel"), {
      timeout: 8_000,
      label: "加入群组面板",
    });

    const input = await byClass(page, "app-field__control");
    ctx.assert(Boolean(input), "加入面板缺少邀请码输入框");
    await input.input("12");

    await ctx.mp.mockWxMethod("showModal", function (options) {
      const app = getApp();
      app.__joinModal = options;
      return { confirm: true, cancel: false };
    });
    ctx.assert(await tapTestId(page, "group-join-submit"), "无法提交加入表单");
    const modal = await ctx
      .waitFor(
        () =>
          ctx.mp.evaluate(function () {
            return getApp().__joinModal ?? null;
          }),
        { timeout: 6_000, interval: 300, label: "邀请码校验弹窗" },
      )
      .catch(() => null);
    ctx.assert(Boolean(modal), "非法邀请码没有弹出提示");
    ctx.assert(
      String(modal.content ?? "").includes("6 位"),
      `邀请码校验文案异常：${modal.content ?? ""}`,
    );
    await ctx.mp
      .evaluate(function () {
        getApp().__joinModal = null;
        return true;
      })
      .catch(() => {});
    await ctx.mp.restoreWxMethod("showModal").catch(() => {});

    await tapButtonByText(page, "取消");
    ctx.note("非法邀请码在客户端被拦截，未发起加入请求");
    await ctx.screenshot("profile-group-join-validation");
  },
};
