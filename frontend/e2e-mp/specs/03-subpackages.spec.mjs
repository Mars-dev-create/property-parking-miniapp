import {
  assertPageHasContent,
  byState,
  elementText,
  waitForContent,
  waitForSettled,
} from "../helpers.mjs";

async function expectMissingIdState(ctx, options) {
  const page = await ctx.reLaunchAny(options.url);
  if (!page) {
    ctx.assert(false, `${options.label} 没有可用页面`);
  }
  if (!ctx.pathIs(page, options.expectedPath)) {
    ctx.note(`${options.label} 被重定向到 ${page.path}，跳过缺参断言`);
    return;
  }
  await waitForSettled(page).catch(() => {});
  const state = await ctx
    .waitFor(() => byState(page, "error"), {
      timeout: 10_000,
      interval: 300,
      label: `${options.label} 错误态`,
    })
    .catch(() => null);
  if (!state) {
    const current = await ctx.currentPage();
    if (current && !ctx.pathIs(current, options.expectedPath)) {
      ctx.note(`${options.label} 被重定向到 ${current.path}，跳过缺参断言`);
      return;
    }
    ctx.assert(false, `${options.label} 缺少参数时没有显示错误态`);
  }

  const text = (await elementText(state)).trim();
  ctx.assert(
    text.includes(options.keyword),
    `${options.label} 错误文案缺少「${options.keyword}」：${text}`,
  );
  await ctx.screenshot(options.name);
}

export default {
  id: "subpackages",
  title: "分包页面加载与缺参错误态",
  async run(ctx) {
    await expectMissingIdState(ctx, {
      label: "车位详情",
      url: "/pages/parking-extra/detail/index",
      expectedPath: "/pages/parking-extra/detail/index",
      keyword: "缺少车位编号",
      name: "missing-parking-detail",
    });

    await expectMissingIdState(ctx, {
      label: "车位主体",
      url: "/pages/parking-extra/subjects/index",
      expectedPath: "/pages/parking-extra/subjects/index",
      keyword: "缺少车位编号",
      name: "missing-parking-subjects",
    });

    await expectMissingIdState(ctx, {
      label: "车位收费与预留",
      url: "/pages/parking-extra/operations/index",
      expectedPath: "/pages/parking-extra/operations/index",
      keyword: "缺少车位编号",
      name: "missing-parking-operations",
    });

    await expectMissingIdState(ctx, {
      label: "户号详情",
      url: "/pages/building-extra/room/index",
      expectedPath: "/pages/building-extra/room/index",
      keyword: "缺少户号编号",
      name: "missing-room-detail",
    });

    const statsPath = "/pages/statistics/parking/index";
    const statsPage = await ctx.reLaunchAny(statsPath);
    if (!statsPage || !ctx.pathIs(statsPage, statsPath)) {
      ctx.note(`车位统计分包被重定向到 ${statsPage?.path ?? "未知页面"}`);
    } else {
      await waitForSettled(statsPage).catch(() => {});
      ctx.assert(
        !(await byState(statsPage, "error")),
        "车位统计分包页出现错误态",
      );
      await waitForContent(statsPage, "车位统计分包");
      await assertPageHasContent(statsPage, "车位统计分包");
      await ctx.screenshot("statistics-parking-subpackage");
    }

    await ctx.switchTab("/pages/building/index");
    await ctx.mp.navigateTo("/pages/parking-extra/detail/index");
    await ctx.sleep(1_500);
    const opened = await ctx.currentPage();
    ctx.assert(
      ctx.pathIs(opened, "/pages/parking-extra/detail/index"),
      `分包 navigateTo 未进入目标页：${opened?.path ?? "无页面"}`,
    );
    await ctx.mp.navigateBack();
    const back = await ctx.waitForPage("/pages/building/index", {
      timeout: 12_000,
    });
    ctx.assert(
      ctx.pathIs(back, "/pages/building/index"),
      `分包返回后未回到楼栋 Tab：${back.path}`,
    );
  },
};
