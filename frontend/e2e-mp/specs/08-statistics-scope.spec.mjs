import {
  allByClass,
  byClass,
  elementText,
  waitForSettled,
} from "../helpers.mjs";

async function scopeId(ctx) {
  return ctx.mp.evaluate(function () {
    const scope = getApp()?.$vm?.$pinia?._s?.get("scope");
    return scope?.communityId ?? null;
  });
}

async function openScopeMenu(ctx) {
  const page = await ctx.switchTab("/pages/building/index");
  await waitForSettled(page).catch(() => {});
  const trigger = await byClass(page, "community-dropdown__trigger");
  if (!trigger) return null;
  await trigger.tap();
  return ctx
    .waitFor(() => byClass(page, "community-dropdown__panel"), {
      timeout: 8_000,
      label: "小区切换菜单",
    })
    .catch(() => null);
}

async function chooseScopeOption(ctx, predicate) {
  const page = await ctx.currentPage();
  const options = await allByClass(page, "community-dropdown__option");
  for (const option of options) {
    const text = (await elementText(option)).trim();
    if (predicate(text)) {
      await option.tap();
      return text;
    }
  }
  return "";
}

export default {
  id: "statistics-scope",
  title: "切换小区后统计筛选与看板重置",
  async run(ctx) {
    const scopes = ctx.sample.scopes ?? [];
    if (scopes.length < 2) {
      ctx.skip("当前账号只有一个可用小区，无法验证切小区重置");
    }
    const originalId = await scopeId(ctx);
    const originalScope = scopes.find(
      (scope) => scope.community_id === originalId,
    );
    if (!originalId || !originalScope) {
      ctx.skip("无法读取当前小区作用域");
    }

    const statsPage = await ctx.switchTab("/pages/statistics/index");
    await waitForSettled(statsPage).catch(() => {});
    const seeded = await ctx.mp.evaluate(
      function (buildingId, ledgerId) {
        const store = getApp()?.$vm?.$pinia?._s?.get("statistics");
        if (!store) return null;
        store.filters = {
          ...store.filters,
          building_id: buildingId,
          parking_ledger_id: ledgerId,
        };
        return {
          building_id: store.filters.building_id,
          ledger_id: store.filters.parking_ledger_id,
        };
      },
      ctx.sample.building?.building_id ?? "",
      ctx.sample.ledger?.ledger_id ?? "",
    );
    ctx.assert(seeded?.building_id, "无法写入统计页的楼栋筛选状态");

    let switched = false;
    try {
      const drawer = await openScopeMenu(ctx);
      ctx.assert(Boolean(drawer), "楼栋页没有小区切换入口");
      const targetText = await chooseScopeOption(
        ctx,
        (text) => !text.includes(originalScope.community_name),
      );
      ctx.assert(Boolean(targetText), "没有可切换的第二个小区");
      await ctx.waitFor(async () => (await scopeId(ctx)) !== originalId, {
        timeout: 20_000,
        interval: 500,
        label: "小区切换完成",
      });
      switched = true;

      const afterPage = await ctx.switchTab("/pages/statistics/index");
      await waitForSettled(afterPage).catch(() => {});
      await ctx.sleep(2_000);
      const after = await ctx.mp.evaluate(function () {
        const store = getApp()?.$vm?.$pinia?._s?.get("statistics");
        return store
          ? {
              building_id: store.filters.building_id ?? "",
              ledger_id: store.filters.parking_ledger_id ?? "",
              year: store.filters.year,
              data_type: store.filters.data_type,
            }
          : null;
      });
      ctx.assert(after, "统计 store 不存在");
      ctx.assert(!after.building_id, "切换小区后楼栋筛选没有清空");
      ctx.assert(!after.ledger_id, "切换小区后车库筛选没有清空");
      ctx.assert(after.data_type === "all", "切换小区后统计数据类型没有重置");
      ctx.note(`已从「${originalScope.community_name}」切换到「${targetText}」并清空筛选`);
      await ctx.screenshot("statistics-scope-reset");
    } finally {
      if (switched) {
        const drawer = await openScopeMenu(ctx).catch(() => null);
        if (drawer) {
          await chooseScopeOption(ctx, (text) =>
            text.includes(originalScope.community_name),
          ).catch(() => {});
          await ctx
            .waitFor(async () => (await scopeId(ctx)) === originalId, {
              timeout: 20_000,
              interval: 500,
              label: "恢复原小区",
            })
            .catch(() => ctx.note("恢复原小区失败，请手动切回"));
        }
        await ctx.switchTab("/pages/statistics/index").catch(() => {});
      }
    }
  },
};
