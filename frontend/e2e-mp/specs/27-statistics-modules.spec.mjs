import {
  allByClass,
  byClass,
  byState,
  elementText,
  waitForSettled,
} from "../helpers.mjs";

export default {
  id: "statistics-modules",
  title: "统计模块、详情、欠费、趋势与居住特征",
  async run(ctx) {
    const year = new Date().getFullYear();
    const cases = [
      {
        label: "楼栋与水电",
        url: `/pages/statistics/building-utilities/index?year=${year}`,
        path: "/pages/statistics/building-utilities/index",
        marker: async (page) => (await allByClass(page, "module-card")).length > 0,
      },
      {
        label: "物业费",
        url: `/pages/statistics/property-fee/index?year=${year}`,
        path: "/pages/statistics/property-fee/index",
        marker: async (page) => (await allByClass(page, "module-card")).length > 0,
      },
      {
        label: "车位统计",
        url: `/pages/statistics/parking/index?year=${year}`,
        path: "/pages/statistics/parking/index",
        marker: async (page) => (await allByClass(page, "module-card")).length > 0,
      },
      {
        label: "商铺统计",
        url: `/pages/statistics/shop/index?year=${year}`,
        path: "/pages/statistics/shop/index",
        marker: async (page) => (await allByClass(page, "module-card")).length > 0,
      },
      {
        label: "统计详情",
        url: `/pages/statistics/detail/index?type=property_fee&year=${year}`,
        path: "/pages/statistics/detail/index",
        marker: async (page) => Boolean(await byClass(page, "detail-page")),
      },
      {
        label: "欠费明细",
        url: `/pages/statistics/arrears/index?year=${year}`,
        path: "/pages/statistics/arrears/index",
        marker: async (page) => Boolean(await byClass(page, "arrears-page")),
      },
      {
        label: "趋势分析",
        url: `/pages/statistics/trend/index?year=${year}&type=utilities`,
        path: "/pages/statistics/trend/index",
        marker: async (page) => Boolean(await byClass(page, "trend-page")),
      },
    ];

    let visited = 0;
    for (const item of cases) {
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
        ctx.note(`${item.label}当前范围暂无数据`);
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

    const features = await ctx.reLaunchAny(
      "/pages/statistics/room-features/index?feature_code=pet",
    );
    if (ctx.pathIs(features, "/pages/statistics/room-features/index")) {
      await waitForSettled(features).catch(() => {});
      const chips = await allByClass(features, "feature-chip");
      ctx.assert(chips.length === 8, `居住特征 chip 不是 8 个：${chips.length}`);
      const labels = (
        await Promise.all(chips.map(elementText))
      ).map((text) => text.trim());
      ctx.assert(
        ["老人", "小孩", "宠物", "残障", "党员", "低保", "在售", "车辆"].every(
          (label) => labels.includes(label),
        ),
        `居住特征标签异常：${labels.join(",")}`,
      );
      visited += 1;
    } else {
      ctx.note(`居住特征页被重定向到 ${features?.path ?? "未知页面"}`);
    }

    if (!visited) {
      ctx.skip("当前账号没有可访问的统计子页");
    }
    ctx.note(`统计子页 ${visited} 个加载正常`);
    await ctx.screenshot("statistics-modules");
  },
};
