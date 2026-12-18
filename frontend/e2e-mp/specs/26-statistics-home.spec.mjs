import {
  allByClass,
  allBySelector,
  byClass,
  byState,
  byTestId,
  elementText,
  waitForSettled,
} from "../helpers.mjs";

async function tapOption(page, selector, label) {
  for (const option of await allBySelector(page, selector)) {
    if ((await elementText(option)).trim() === label) {
      await option.tap();
      return true;
    }
  }
  return false;
}

export default {
  id: "statistics-home",
  title: "统计首页指标、模块、范围与导出菜单",
  async run(ctx) {
    const page = await ctx.switchTab("/pages/statistics/index");
    await waitForSettled(page).catch(() => {});
    if (await byState(page, "no-permission")) {
      ctx.skip("当前账号无权查看统计");
    }
    ctx.assert(!(await byState(page, "error")), "统计首页加载失败");

    const metrics = await allByClass(page, "overview-metric");
    ctx.assert(metrics.length === 4, `概览指标不是 4 项：${metrics.length}`);
    const labels = (
      await Promise.all((await allByClass(page, "overview-metric__label")).map(elementText))
    ).map((text) => text.trim());
    ctx.assert(
      ["总户数", "出租率", "收缴率", "入住率"].every((label) =>
        labels.includes(label),
      ),
      `概览指标标签异常：${labels.join(",")}`,
    );
    ctx.assert(
      Boolean(await byTestId(page, "statistics-modules")),
      "缺少统计模块入口",
    );

    ctx.assert(
      await tapOption(page, '[data-testid="statistics-view-switch-option"]', "明细"),
      "找不到「明细」视图切换",
    );
    await ctx.sleep(500);
    ctx.assert(
      Boolean(await byTestId(page, "statistics-detail-rooms")),
      "明细视图缺少欠费明细",
    );
    ctx.assert(
      Boolean(await byTestId(page, "statistics-remark-search")),
      "明细视图缺少备注搜索",
    );
    await tapOption(page, '[data-testid="statistics-view-switch-option"]', "概览");

    const scopeToggle = await byTestId(page, "statistics-scope-toggle");
    ctx.assert(Boolean(scopeToggle), "缺少统计范围入口");
    await scopeToggle.tap();
    await ctx.waitFor(() => byTestId(page, "statistics-scope-panel"), {
      timeout: 6_000,
      label: "统计范围面板",
    });
    ctx.note("统计范围面板可展开");
    await scopeToggle.tap();

    const exportButton = await byTestId(page, "statistics-quick-export");
    if (exportButton) {
      await exportButton.tap();
      const menu = await ctx
        .waitFor(() => byClass(page, "export-menu"), {
          timeout: 8_000,
          label: "导出菜单",
        })
        .catch(() => null);
      if (menu) {
        const items = await allByClass(page, "export-item");
        ctx.assert(items.length > 0, "导出菜单没有可选项");
        ctx.assert(
          Boolean(await byClass(page, "export-item__check--selected")),
          "导出菜单默认没有勾选任何类型",
        );
        const close = await byTestId(page, "export-menu-close");
        if (close) await close.tap();
        ctx.note(`导出菜单 ${items.length} 项，已打开并关闭，未提交`);
      } else {
        ctx.note("导出目录不可用或当前账号无导出权限，跳过导出菜单断言");
      }
    }

    await ctx.screenshot("statistics-home");
  },
};
