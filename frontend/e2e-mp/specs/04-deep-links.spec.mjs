import {
  byClass,
  byState,
  byTestId,
  elementText,
  waitForSettled,
} from "../helpers.mjs";

async function openSample(ctx, options) {
  const page = await ctx.reLaunchAny(options.url);
  if (!page) {
    ctx.note(`${options.label} 没有可用页面`);
    return false;
  }
  if (!ctx.pathIs(page, options.expectedPath)) {
    ctx.note(`${options.label} 被重定向到 ${page.path}`);
    return false;
  }
  await waitForSettled(page).catch(() => {});

  const permission = await byState(page, "no-permission");
  if (permission) {
    ctx.note(`${options.label} 当前角色无权限`);
    return false;
  }
  const error = await byState(page, "error");
  if (error) {
    ctx.assert(
      false,
      `${options.label} 加载失败：${(await elementText(error)).trim()}`,
    );
  }

  await ctx
    .waitFor(() => options.marker(page), {
      timeout: 20_000,
      interval: 300,
      label: `${options.label} 页面主体`,
    })
    .catch(() => {});
  const marker = await options.marker(page);
  ctx.assert(Boolean(marker), `${options.label} 未渲染页面主体`);
  await ctx.screenshot(options.name);
  return true;
}

export default {
  id: "deep-links",
  title: "真实样本的详情深链",
  async run(ctx) {
    const { sample } = ctx;
    let attempted = 0;
    let opened = 0;

    if (sample.building) {
      attempted += 1;
      const ok = await openSample(ctx, {
        label: "楼栋详情",
        url: `/pages/building-extra/detail/index?building_id=${encodeURIComponent(
          sample.building.building_id,
        )}`,
        expectedPath: "/pages/building-extra/detail/index",
        marker: (page) => byClass(page, "detail-summary"),
        name: "deep-building-detail",
      });
      opened += ok ? 1 : 0;
    }

    if (sample.room) {
      attempted += 1;
      const ok = await openSample(ctx, {
        label: "户号详情",
        url: `/pages/building-extra/room/index?room_id=${encodeURIComponent(
          sample.room.room_id,
        )}`,
        expectedPath: "/pages/building-extra/room/index",
        marker: (page) => byClass(page, "room-hero"),
        name: "deep-room-detail",
      });
      opened += ok ? 1 : 0;
    }

    if (sample.space) {
      attempted += 1;
      const ok = await openSample(ctx, {
        label: "车位详情",
        url: `/pages/parking-extra/detail/index?id=${encodeURIComponent(
          sample.space.space_id,
        )}`,
        expectedPath: "/pages/parking-extra/detail/index",
        marker: async (page) => {
          const card = await byClass(page, "space-card");
          if (!card) return null;
          const text = await elementText(card);
          return text.includes("车位基础信息") ? card : null;
        },
        name: "deep-parking-detail",
      });
      opened += ok ? 1 : 0;
    }

    if (sample.ledger) {
      attempted += 1;
      const ok = await openSample(ctx, {
        label: "车位布局",
        url: `/pages/parking/layout/index?id=${encodeURIComponent(
          sample.ledger.ledger_id,
        )}`,
        expectedPath: "/pages/parking/layout/index",
        marker: (page) => byClass(page, "layout-page"),
        name: "deep-parking-layout",
      });
      opened += ok ? 1 : 0;
    }

    if (sample.shop) {
      attempted += 1;
      const ok = await openSample(ctx, {
        label: "商铺费",
        url: `/pages/shop-extra/fee/index?shop_id=${encodeURIComponent(
          sample.shop.shop_id,
        )}`,
        expectedPath: "/pages/shop-extra/fee/index",
        marker: (page) => byTestId(page, "fee-identity"),
        name: "deep-shop-fee",
      });
      opened += ok ? 1 : 0;
    }

    if (!attempted) {
      ctx.skip("当前小区没有可用于深链验证的样本数据");
    }
    if (!opened) {
      ctx.skip("样本页面均被重定向或无权限，当前会话可能未绑定工作小区");
    }
    ctx.note(`深链验证 ${opened}/${attempted}`);
  },
};
