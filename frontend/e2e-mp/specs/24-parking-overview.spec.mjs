import {
  allByClass,
  byClass,
  byState,
  byTestId,
  elementText,
  waitForSettled,
} from "../helpers.mjs";

async function activeChip(page) {
  return byClass(page, "chip--active");
}

export default {
  id: "parking-overview",
  title: "车位首页摘要、筛选、搜索与选中面板",
  async run(ctx) {
    const page = await ctx.switchTab("/pages/parking/index");
    await waitForSettled(page).catch(() => {});
    if (await byTestId(page, "vip-locked-overlay")) {
      ctx.skip("车位模块处于 VIP 锁定态");
    }

    ctx.assert(Boolean(await byClass(page, "layout-page")), "车位工作台未渲染");
    const breadcrumb = await byClass(page, "filter-breadcrumb");
    ctx.assert(Boolean(breadcrumb), "缺少车库/楼层面包屑");
    const summaryItems = await allByClass(page, "summary-item");
    ctx.assert(summaryItems.length === 3, `摘要不是三格：${summaryItems.length}`);
    const summaryText = (await Promise.all(summaryItems.map(elementText))).join(" ");
    ctx.assert(
      summaryText.includes("总数") &&
        summaryText.includes("登记率") &&
        summaryText.includes("空置率"),
      "摘要缺少总数/登记率/空置率",
    );

    const chips = await allByClass(page, "chip");
    ctx.assert(chips.length >= 2, "缺少车位状态筛选");
    let tappedVacant = false;
    for (const chip of chips) {
      if ((await elementText(chip)).trim() === "空位") {
        await chip.tap();
        tappedVacant = true;
        break;
      }
    }
    if (tappedVacant) {
      await ctx.sleep(400);
      const active = await activeChip(page);
      ctx.assert(
        active && (await elementText(active)).trim() === "空位",
        "空位筛选没有高亮",
      );
      for (const chip of await allByClass(page, "chip")) {
        if ((await elementText(chip)).trim() === "全部") {
          await chip.tap();
          break;
        }
      }
    }

    const search = await byClass(page, "asset-search__input");
    if (search) {
      await search.input("ZZZ9999");
      await ctx.sleep(700);
      const emptyTitle = await byClass(page, "state-title");
      ctx.assert(
        emptyTitle && (await elementText(emptyTitle)).includes("没有匹配的车位"),
        "搜索不存在的车位时没有空态",
      );
      await search.input("");
      await ctx.sleep(500);
    }

    const slots = await allByClass(page, "parking-slot");
    if (slots.length) {
      const firstNo = await slots[0].$(".parking-no");
      const expectedNo = firstNo ? (await elementText(firstNo)).trim() : "";
      await slots[0].tap();
      await ctx.waitFor(() => byClass(page, "selection-panel"), {
        timeout: 8_000,
        label: "车位选中面板",
      });
      const selectedNo = await byClass(page, "selection-no");
      ctx.assert(
        selectedNo && (await elementText(selectedNo)).trim() === expectedNo,
        "选中面板车位号与点击的车位不一致",
      );
      const close = await byClass(page, "selection-close");
      if (close) await close.tap();
    } else {
      ctx.note("当前筛选/视图下没有可点选的车位");
    }

    const viewSwitch = await byClass(page, "view-switch");
    if (viewSwitch) {
      await viewSwitch.tap();
      await ctx.sleep(800);
      ctx.assert(
        Boolean((await byClass(page, "map-view")) || (await byClass(page, "map-shell"))),
        "切换布局图后没有地图视图",
      );
      ctx.note("列表/布局图切换正常");
    }

    ctx.assert(!(await byState(page, "error")), "车位工作台出现错误态");
    await ctx.screenshot("parking-overview");
  },
};
