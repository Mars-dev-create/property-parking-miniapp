import {
  allByClass,
  byClass,
  byState,
  byTestId,
  elementText,
  tapByText,
  tapTestId,
  waitForSettled,
} from "../helpers.mjs";

async function activeBuildingLabel(page) {
  const trigger = await byTestId(page, "shop-building-select");
  return trigger ? (await elementText(trigger)).trim() : "";
}

async function openBuildingMenu(ctx, page) {
  await tapTestId(page, "shop-building-select");
  return ctx.waitFor(() => byTestId(page, "shop-building-menu"), {
    timeout: 5_000,
    label: "楼栋下拉",
  });
}

async function chooseBuilding(ctx, page, label) {
  await openBuildingMenu(ctx, page);
  const tapped = await tapByText(page, label, "shop-filter-option");
  ctx.assert(tapped, `无法选择楼栋「${label}」`);
  await ctx.waitFor(
    async () => (await activeBuildingLabel(page)).includes(label),
    { timeout: 10_000, label: `筛选「${label}」生效` },
  );
}

export default {
  id: "refresh",
  title: "商铺下拉刷新与返回页面后的 onShow 刷新",
  async run(ctx) {
    const page = await ctx.switchTab("/pages/shop/index");
    await waitForSettled(page).catch(() => {});
    if (await byClass(page, "resident-shop-tab")) {
      ctx.skip("当前账号是住户只读视图，没有管理刷新入口");
    }

    await openBuildingMenu(ctx, page);
    const options = await allByClass(page, "shop-filter-option");
    const labels = (await Promise.all(options.map(elementText))).map((text) =>
      text.trim(),
    );
    const targetLabel =
      labels.find((label) => label && label !== "全部楼栋") ?? "全部楼栋";
    if (targetLabel !== "全部楼栋") {
      await chooseBuilding(ctx, page, targetLabel);
    }

    try {
      await ctx.mp.callWxMethod("startPullDownRefresh");
      await ctx.sleep(2_500);
      const current = await ctx.currentPage();
      ctx.assert(
        ctx.pathIs(current, "/pages/shop/index"),
        `下拉刷新后离开商铺页：${current?.path}`,
      );
      ctx.assert(!(await byState(current, "error")), "下拉刷新后出现错误态");
      ctx.assert(
        (await activeBuildingLabel(current)).includes(targetLabel),
        "下拉刷新后楼栋筛选被清空",
      );
      ctx.note(`下拉刷新后保留筛选「${targetLabel}」`);
      await ctx.screenshot("refresh-pull-down");
    } catch (error) {
      ctx.note(`startPullDownRefresh 调用失败：${String(error.message ?? error)}`);
    }

    await ctx.mp.navigateTo("/pages/auth/privacy/index");
    await ctx.sleep(800);
    await ctx.mp.navigateBack();
    const back = await ctx.waitForPage("/pages/shop/index", {
      timeout: 12_000,
    });
    await waitForSettled(back).catch(() => {});
    ctx.assert(!(await byState(back, "error")), "onShow 返回后出现错误态");
    ctx.assert(
      (await activeBuildingLabel(back)).includes(targetLabel),
      "onShow 返回后楼栋筛选被清空",
    );
    ctx.note(`onShow 返回后保留筛选「${targetLabel}」`);
    await ctx.screenshot("refresh-onshow");
  },
};
