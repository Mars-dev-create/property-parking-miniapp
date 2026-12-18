import {
  allByClass,
  byClass,
  byTestId,
  elementText,
  waitForSettled,
} from "../helpers.mjs";

export default {
  id: "profile-home",
  title: "我的首页账号、套餐与菜单入口",
  async run(ctx) {
    const page = await ctx.switchTab("/pages/profile/index");
    await waitForSettled(page).catch(() => {});
    if (await byTestId(page, "profile-guest-login")) {
      ctx.skip("当前处于未登录游客态");
    }

    ctx.assert(Boolean(await byClass(page, "me-card")), "缺少账号卡片");
    const name = await byClass(page, "me__name");
    ctx.assert(
      name && (await elementText(name)).trim().length > 0,
      "账号名称为空",
    );
    ctx.assert(
      Boolean(await byTestId(page, "profile-vip-card")),
      "缺少套餐卡片",
    );

    const rows = await allByClass(page, "profile-menu__row");
    ctx.assert(rows.length === 6, `菜单行不是 6 个：${rows.length}`);
    for (const testId of [
      "profile-action-groups",
      "profile-action-members",
      "profile-action-settings",
      "profile-action-notifications",
      "profile-action-permissions",
    ]) {
      ctx.assert(Boolean(await byTestId(page, testId)), `缺少菜单 ${testId}`);
    }
    const headings = (
      await Promise.all(
        (await allByClass(page, "profile-menu__heading")).map(elementText),
      )
    ).map((text) => text.trim());
    ctx.assert(
      headings.includes("账户管理") && headings.includes("设置与支持"),
      `菜单分组异常：${headings.join(",")}`,
    );

    ctx.note(`我的首页：${rows.length} 个菜单入口，账号与套餐卡正常`);
    await ctx.screenshot("profile-home");
  },
};
