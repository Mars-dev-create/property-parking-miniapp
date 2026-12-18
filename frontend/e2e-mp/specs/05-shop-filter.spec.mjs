import {
  allByClass,
  allBySelector,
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
    { timeout: 10_000, label: `${label} 选中` },
  );
}

export default {
  id: "shop-filter",
  title: "商铺楼栋下拉筛选、同页停留与空结果页面外壳",
  async run(ctx) {
    const page = await ctx.switchTab("/pages/shop/index");
    await waitForSettled(page).catch(() => {});
    if (await byClass(page, "resident-shop-tab")) {
      ctx.skip("当前账号是住户只读视图，没有管理筛选");
    }
    ctx.assert(!(await byState(page, "error")), "商铺页加载失败");

    await openBuildingMenu(ctx, page);
    const options = await allByClass(page, "shop-filter-option");
    ctx.assert(options.length >= 2, "商铺页没有楼栋下拉选项");
    const optionLabels = (await Promise.all(options.map(elementText))).map((text) =>
      text.trim(),
    );
    ctx.assert(optionLabels.includes("全部楼栋"), "缺少「全部楼栋」下拉项");

    const shops = ctx.sample.shops ?? [];
    const buildings = ctx.sample.buildings ?? [];
    const withShop = buildings.find((building) =>
      shops.some((shop) => shop.building_id === building.building_id),
    );
    const withoutShop = buildings.find(
      (building) =>
        !shops.some((shop) => shop.building_id === building.building_id),
    );
    const independent = shops.filter((shop) => shop.building_id === null);
    const withShopLabel =
      withShop?.name ?? (independent.length ? "独立商铺" : "");

    if (withShopLabel) {
      ctx.assert(
        optionLabels.includes(withShopLabel),
        `楼栋下拉缺少「${withShopLabel}」`,
      );
      const before = (await allBySelector(page, '[data-testid="shop-card"]'))
        .length;
      await chooseBuilding(ctx, page, withShopLabel);
      const current = await ctx.currentPage();
      ctx.assert(
        ctx.pathIs(current, "/pages/shop/index"),
        `选择楼栋后离开了商铺页：${current?.path}`,
      );
      ctx.assert(!(await byState(page, "error")), "楼栋筛选后出现错误态");
      await ctx
        .waitFor(
          async () =>
            (await allBySelector(page, '[data-testid="shop-card"]')).length > 0,
          { timeout: 15_000, label: "筛选结果商铺卡片" },
        )
        .catch(() => {});
      const after = (await allBySelector(page, '[data-testid="shop-card"]'))
        .length;
      ctx.assert(after > 0, "选中含商铺的楼栋后没有商铺卡片");
      ctx.note(`筛选「${withShopLabel}」：${before} → ${after} 张卡片`);
      await ctx.screenshot("shop-filter-building");
    } else {
      ctx.note("没有带商铺的楼栋/独立商铺样本，跳过有结果筛选断言");
    }

    let emptyLabel = withoutShop?.name ?? "";
    if (!emptyLabel && !shops.some((shop) => shop.building_id === null)) {
      emptyLabel = "独立商铺";
    }
    if (emptyLabel) {
      await chooseBuilding(ctx, page, emptyLabel);
      ctx.assert(
        Boolean(await byClass(page, "shop-toolbar")),
        "筛选为空时页面工具栏丢失",
      );
      const emptyHint = await byClass(page, "shop-filter-empty");
      const statusBar = await byClass(page, "shop-filter-status");
      ctx.assert(
        Boolean(emptyHint) || Boolean(statusBar),
        "筛选为空时既没有空态提示，也没有筛选状态条",
      );
      const current = await ctx.currentPage();
      ctx.assert(
        ctx.pathIs(current, "/pages/shop/index"),
        `筛选为空后离开了商铺页：${current?.path}`,
      );
      await ctx.screenshot("shop-filter-empty-chrome");
      ctx.note(`空结果筛选「${emptyLabel}」保留页面外壳`);
    } else {
      ctx.note("没有可用于空结果的楼栋/独立商铺样本，跳过空态断言");
    }

    await chooseBuilding(ctx, page, "全部楼栋");
  },
};
