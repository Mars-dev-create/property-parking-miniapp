import {
  allByClass,
  byClass,
  byTestId,
  elementText,
  waitForSettled,
} from "../helpers.mjs";

async function ledgerName(ctx) {
  const element = await ctx
    .waitFor(async () => {
      const page = await ctx.currentPage();
      return byClass(page, "filter-breadcrumb__seg--ledger");
    }, { timeout: 8_000, interval: 300, label: "当前车库名称" })
    .catch(() => null);
  return element ? (await elementText(element)).trim() : "";
}

async function waitForLedgerName(ctx, expected, label) {
  return ctx.waitFor(
    async () => (await ledgerName(ctx)) === expected,
    { timeout: 10_000, interval: 400, label },
  );
}

async function waitForParkingPage(ctx) {
  const page = await ctx.waitForPage(
    (page) =>
      ctx.pathIs(page, "/pages/parking/index") ||
      ctx.pathIs(page, "/pages/parking/layout/index"),
    { timeout: 15_000, label: "返回车位布局" },
  );
  await waitForSettled(page).catch(() => {});
  return page;
}

async function tapBottom(ctx, label) {
  const page = await ctx.currentPage();
  const buttons = await allByClass(page, "bottom-button");
  for (const button of buttons) {
    if ((await elementText(button)).trim() === label) {
      await button.tap();
      return true;
    }
  }
  return false;
}

async function openManage(ctx) {
  const page = await ctx.currentPage();
  const manage = await byClass(page, "ledger-row__manage");
  if (!manage) return false;
  await manage.tap();
  await ctx.waitForPage("/pages/parking-extra/ledger-form/index", {
    timeout: 12_000,
  });
  return true;
}

async function deleteCurrentLedger(ctx) {
  // 删除确认带必填原因，开发者工具的 native confirmModal 无法输入文本。
  // 用运行时 mock 返回确认结果，仍走页面按钮和真实删除 API。
  let mocked = false;
  try {
    await ctx.mp.mockWxMethod("showModal", {
      confirm: true,
      cancel: false,
      content: "自动化测试清理",
    });
    mocked = true;
    if (!(await tapBottom(ctx, "删除车库"))) return false;
    await waitForParkingPage(ctx);
    return true;
  } finally {
    if (mocked) {
      await ctx.mp.restoreWxMethod("showModal").catch(() => {});
    }
  }
}

export default {
  id: "garage-write",
  title: "新建车库回显、改名与删除闭环（受控写）",
  async run(ctx) {
    if (!ctx.config.writeEnabled) {
      ctx.skip("未启用 MP_UI_WRITE=1，跳过受控写用例");
    }

    const parking = await ctx.switchTab("/pages/parking/index");
    await waitForSettled(parking).catch(() => {});
    const createButton = await byTestId(parking, "create-parking-ledger");
    if (!createButton) {
      ctx.skip("当前账号没有新增车库入口（权限或 VIP 限制）");
    }

    const stamp = Date.now().toString(36).slice(-6);
    const createdName = `${ctx.config.writePrefix}-${stamp.slice(-4)}`;
    const editedName = `${createdName}-改`;
    const floorNo = `B${stamp.slice(-2)}`;
    const zoneCode = `Z${stamp.slice(-2).toUpperCase()}`;
    let created = false;

    try {
      await createButton.tap();
      const form = await ctx.waitForPage(
        "/pages/parking-extra/ledger-form/index",
        { timeout: 12_000 },
      );
      await waitForSettled(form).catch(() => {});

      await ctx.mp.evaluate(function (uniqueFloor, uniqueZone) {
        const store = getApp()?.$vm?.$pinia?._s?.get("parking-draft");
        const floor = store?.draft?.floors?.[0];
        const zone = floor?.zones?.[0];
        if (floor) floor.floorNo = uniqueFloor;
        if (zone) {
          zone.zoneCode = uniqueZone;
          zone.count = 1;
        }
        return Boolean(zone);
      }, floorNo, zoneCode);

      const nameInput = await byClass(form, "asset-input");
      ctx.assert(nameInput, "车库表单缺少名称输入框");
      await nameInput.input(createdName);
      ctx.assert(await tapBottom(ctx, "保存"), "找不到车库保存按钮");
      await waitForParkingPage(ctx);
      created = true;

      await waitForLedgerName(ctx, createdName, "新建车库选中");
      await ctx.screenshot("garage-create-selected");

      ctx.assert(await openManage(ctx), "找不到车库管理入口");
      const editForm = await ctx.currentPage();
      const editInput = await byClass(editForm, "asset-input");
      ctx.assert(editInput, "车库编辑表单缺少名称输入框");
      await editInput.input(editedName);
      ctx.assert(await tapBottom(ctx, "保存"), "找不到车库保存按钮");
      await waitForParkingPage(ctx);
      await waitForLedgerName(ctx, editedName, "车库改名回显");
      await ctx.screenshot("garage-edited");

      ctx.assert(await openManage(ctx), "删除前找不到车库管理入口");
      ctx.assert(await deleteCurrentLedger(ctx), "删除车库失败");
      await ctx.waitFor(
        async () => (await ledgerName(ctx)) !== editedName,
        { timeout: 10_000, interval: 400, label: "测试车库已移出当前选择" },
      );
      ctx.note(`已创建、改名并删除测试车库：${editedName}`);
      await ctx.screenshot("garage-deleted");
    } finally {
      if (created) {
        const page = await ctx.currentPage().catch(() => null);
        const remaining = await ledgerName(ctx).catch(() => "");
        if (remaining === editedName || remaining === createdName) {
          if (ctx.pathIs(page, "/pages/parking-extra/ledger-form/index")) {
            await deleteCurrentLedger(ctx).catch(() => {});
          } else if (page && (await openManage(ctx).catch(() => false))) {
            await deleteCurrentLedger(ctx).catch(() => {});
          }
        }
      }
    }
  },
};
