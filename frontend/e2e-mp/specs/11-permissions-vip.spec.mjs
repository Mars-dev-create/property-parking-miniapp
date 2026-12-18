import {
  allByClass,
  byClass,
  byState,
  elementText,
  waitForSettled,
} from "../helpers.mjs";

const PERMISSION_STATES = new Set([
  "可用",
  "角色未授权",
  "套餐未开通",
  "只读受限",
]);

export default {
  id: "permissions-vip",
  title: "权限状态展示与 VIP 只读锁定入口",
  async run(ctx) {
    const page = await ctx.reLaunch("/pages/profile/permissions/index");
    await waitForSettled(page).catch(() => {});
    if (await byState(page, "no-permission")) {
      ctx.skip("当前账号无权查看权限清单");
    }
    ctx.assert(!(await byState(page, "error")), "权限清单加载失败");

    const rows = await allByClass(page, "permission-row");
    ctx.assert(rows.length > 0, "权限清单没有渲染任何权限行");
    for (const row of rows) {
      const state = await row.$(".permission-row__state");
      ctx.assert(Boolean(state), "权限行缺少状态标签");
      const text = (await elementText(state)).trim();
      ctx.assert(
        PERMISSION_STATES.has(text),
        `权限状态文案不在预期集合内：${text}`,
      );
    }
    ctx.note(`权限清单 ${rows.length} 行，状态标签完整`);
    await ctx.screenshot("permission-states");

    if (!ctx.sample.space) {
      ctx.note("没有车位样本，跳过 VIP 只读锁定入口");
      return;
    }
    const operationsUrl = `/pages/parking-extra/operations/index?id=${encodeURIComponent(
      ctx.sample.space.space_id,
    )}`;
    const operations = await ctx.reLaunchAny(operationsUrl);
    if (!ctx.pathIs(operations, "/pages/parking-extra/operations/index")) {
      ctx.note(`车位操作页被重定向到 ${operations?.path ?? "未知页面"}`);
      return;
    }
    await waitForSettled(operations).catch(() => {});
    if (await byState(operations, "no-permission")) {
      ctx.note("车位操作页无权限，跳过 VIP 锁定入口");
      return;
    }

    const locked = await byClass(operations, "locked-action");
    if (!locked) {
      ctx.note("当前账号已具备车位写权限，未出现 VIP 只读锁定入口");
      return;
    }
    const lockedText = (await elementText(locked)).trim();
    ctx.assert(
      lockedText.includes("只读") || lockedText.includes("VIP"),
      `VIP 锁定入口文案异常：${lockedText}`,
    );
    await locked.tap();
    const vipPage = await ctx.waitForPage(
      (current) => !ctx.pathIs(current, "/pages/parking-extra/operations/index"),
      { timeout: 10_000, label: "VIP 权益页" },
    );
    ctx.assert(
      vipPage.path.includes("subscription") || vipPage.path.includes("vip"),
      `VIP 锁定入口没有进入权益页：${vipPage.path}`,
    );
    ctx.note(`VIP 锁定入口 → ${vipPage.path}`);
    await ctx.screenshot("vip-locked-entry");
    await ctx.mp.navigateBack().catch(() => {});
  },
};
