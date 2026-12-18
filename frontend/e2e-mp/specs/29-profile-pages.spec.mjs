import {
  allByClass,
  allByTestIdPrefix,
  byClass,
  byState,
  byTestId,
  waitForSettled,
} from "../helpers.mjs";

const PAGES = [
  {
    label: "个人资料",
    url: "/pages/profile/account/index",
    path: "/pages/profile/account/index",
    marker: async (page) =>
      Boolean((await byClass(page, "account-identity")) && (await byClass(page, "account-form"))),
  },
  {
    label: "系统设置",
    url: "/pages/profile/settings/index",
    path: "/pages/profile/settings/index",
    marker: async (page) =>
      (await allByClass(page, "group-section")).length > 0 &&
      Boolean(await byTestId(page, "save-settings")),
  },
  {
    label: "消息通知",
    url: "/pages/profile/notifications/index",
    path: "/pages/profile/notifications/index",
    marker: async (page) =>
      (await allByTestIdPrefix(page, "notifications-filter-")).length >= 4,
  },
  {
    label: "角色与权限",
    url: "/pages/profile/roles/index",
    path: "/pages/profile/roles/index",
    marker: async (page) =>
      (await allByClass(page, "role-section")).length > 0 ||
      Boolean(await byClass(page, "role-empty")),
  },
  {
    label: "VIP会员",
    url: "/pages/profile/subscription/index",
    path: "/pages/profile/subscription/index",
    marker: async (page) => Boolean(await byClass(page, "vip-section")),
  },
  {
    label: "操作记录",
    url: "/pages/profile/audit/index",
    path: "/pages/profile/audit/index",
    marker: async (page) =>
      Boolean(await byClass(page, "audit-toolbar")) ||
      (await allByClass(page, "audit-entry")).length > 0,
  },
  {
    label: "批量导入",
    url: "/pages/profile/import/index",
    path: "/pages/profile/import/index",
    marker: async (page) =>
      (await allByClass(page, "import-flow__item")).length === 3,
  },
];

export default {
  id: "profile-pages",
  title: "我的子页：资料、设置、消息、角色、VIP、审计、导入",
  async run(ctx) {
    let visited = 0;
    for (const item of PAGES) {
      const page = await ctx.reLaunchAny(item.url);
      if (!ctx.pathIs(page, item.path)) {
        ctx.note(`${item.label}被重定向到 ${page?.path ?? "未知页面"}`);
        continue;
      }
      await waitForSettled(page).catch(() => {});
      if (await byState(page, "no-permission")) {
        ctx.note(`${item.label}无权限`);
        continue;
      }
      if (await byState(page, "error")) {
        ctx.assert(false, `${item.label}出现错误态`);
      }
      if (await byState(page, "empty")) {
        ctx.note(`${item.label}当前为空态`);
        visited += 1;
        continue;
      }
      await ctx
        .waitFor(() => item.marker(page), {
          timeout: 10_000,
          label: `${item.label}主体`,
        })
        .catch(() => {});
      ctx.assert(await item.marker(page), `${item.label}没有渲染主体`);
      visited += 1;
    }

    if (!visited) {
      ctx.skip("当前账号没有可访问的我的子页");
    }
    ctx.note(`我的子页 ${visited} 个加载正常`);
    await ctx.screenshot("profile-pages");
  },
};
