import {
  byClass,
  byState,
  byTestId,
  elementText,
  waitForSettled,
} from "../helpers.mjs";

export default {
  id: "shell",
  title: "启动、登录态与首页外壳",
  async run(ctx) {
    const page = await ctx.reLaunch("/pages/building/index");
    await waitForSettled(page).catch(() => {});

    if (page.path.includes("auth/login")) {
      ctx.assert(false, "登录后仍停留在登录页");
    }
    ctx.assert(
      ctx.pathIs(page, "/pages/building/index"),
      `首页路径异常：${page.path}`,
    );
    ctx.assert(
      !(await byState(page, "error")),
      "楼栋首页出现错误态",
    );

    ctx.assert(
      !(await byTestId(page, "building-guest")),
      "楼栋首页仍是游客态，注入的登录态没有恢复",
    );
    const markers = [
      await byTestId(page, "community-workbench"),
      await byTestId(page, "resident-house-summary"),
      await byTestId(page, "workspace-community-first"),
      await byClass(page, "community-workbench"),
    ];
    ctx.assert(
      markers.some(Boolean),
      "首页没有渲染出工作台、住户视图或空工作区",
    );

    const scopeTrigger = await byTestId(page, "scope-context-trigger");
    if (scopeTrigger) {
      ctx.note(`小区入口：${(await elementText(scopeTrigger)).trim() || "已渲染"}`);
    }
    if (ctx.session.requiresOnboarding) {
      ctx.note("当前账号尚未完成初始化，依赖业务数据的用例会跳过");
    }
    await ctx.screenshot("building-home");
  },
};
