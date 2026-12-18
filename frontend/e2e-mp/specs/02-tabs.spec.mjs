import {
  assertPageHasContent,
  byState,
  waitForContent,
  waitForSettled,
} from "../helpers.mjs";

const TABS = [
  { path: "/pages/building/index", name: "building", label: "楼栋" },
  { path: "/pages/shop/index", name: "shop", label: "商铺" },
  { path: "/pages/parking/index", name: "parking", label: "车位" },
  { path: "/pages/statistics/index", name: "statistics", label: "统计" },
  { path: "/pages/profile/index", name: "profile", label: "我的" },
];

export default {
  id: "tabs",
  title: "五个 TabBar 路由与基础渲染",
  async run(ctx) {
    for (const tab of TABS) {
      const page = await ctx.switchTab(tab.path);
      await waitForSettled(page).catch(() => {});

      ctx.assert(
        ctx.pathIs(page, tab.path),
        `${tab.label} Tab 未停在目标页：${page.path}`,
      );
      ctx.assert(
        !(await byState(page, "error")),
        `${tab.label} Tab 出现错误态`,
      );
      ctx.assert(
        !page.path.includes("auth/login"),
        `${tab.label} Tab 被重定向到登录页`,
      );
      await waitForContent(page, `${tab.label} Tab`);
      await assertPageHasContent(page, `${tab.label} Tab`);
      await ctx.screenshot(`tab-${tab.name}`);
    }
  },
};
