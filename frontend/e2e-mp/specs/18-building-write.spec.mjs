import { randomUUID } from "node:crypto";

import {
  byState,
  byTestId,
  byText,
  tapButtonByText,
  waitForSettled,
} from "../helpers.mjs";

async function request(config, token, path, options = {}) {
  const response = await fetch(`${config.apiBaseUrl}${path}`, {
    ...options,
    headers: {
      Authorization: `Bearer ${token}`,
      ...(options.body
        ? {
            "Content-Type": "application/json",
            ...(options.method && options.method !== "GET"
              ? { "Idempotency-Key": randomUUID() }
              : {}),
          }
        : {}),
      ...(options.headers ?? {}),
    },
  });
  const text = await response.text();
  let payload = null;
  try {
    payload = text ? JSON.parse(text) : null;
  } catch {
    payload = null;
  }
  return { status: response.status, payload };
}

async function readBuilding(ctx, buildingId) {
  if (!ctx.session.accessToken || !buildingId) return null;
  const result = await request(
    ctx.config,
    ctx.session.accessToken,
    `/buildings/${encodeURIComponent(buildingId)}`,
  );
  return result.status === 200 ? (result.payload?.data ?? null) : null;
}

async function cleanupBuilding(ctx, buildingId) {
  const current = await readBuilding(ctx, buildingId);
  if (!current) return true;
  const result = await request(
    ctx.config,
    ctx.session.accessToken,
    `/buildings/${encodeURIComponent(buildingId)}`,
    {
      method: "DELETE",
      body: JSON.stringify({
        version: current.version,
        reason: "自动化测试清理",
      }),
    },
  );
  return result.status === 200;
}

export default {
  id: "building-write",
  title: "新建楼栋、编辑名称与删除闭环（受控写）",
  async run(ctx) {
    if (!ctx.config.writeEnabled) {
      ctx.skip("未启用 MP_UI_WRITE=1，跳过受控写用例");
    }
    if (!ctx.session.accessToken) {
      ctx.skip("缺少自动化只读会话，无法校验写入结果");
    }

    const stamp = Date.now().toString(36).slice(-6);
    const name = `${ctx.config.writePrefix}-楼栋-${stamp}`;
    const editedName = `${name}-改`;
    let buildingId = "";

    try {
      const page = await ctx.reLaunch("/pages/building-extra/create/index");
      await waitForSettled(page).catch(() => {});
      if (await byState(page, "no-permission")) {
        ctx.skip("当前账号没有楼栋写权限");
      }
      ctx.assert(!(await byState(page, "error")), "楼栋创建页加载失败");

      const setField = async (testId, value) => {
        const input = await byTestId(page, testId);
        ctx.assert(input, `缺少字段 ${testId}`);
        await input.input(value);
      };
      await setField("building-name", name);
      await setField("building-unit-count", "1");
      await setField("building-start-floor", "1");
      await setField("building-highest-floor", "1");
      await setField("building-rooms-per-floor", "1");
      await setField("building-refuge-floors", "");
      await setField("building-skipped-floors", "");
      await setField("building-excluded-rooms", "");

      ctx.assert(
        await tapButtonByText(page, "预览并保存"),
        "找不到「预览并保存」按钮",
      );
      const preview = await ctx.waitFor(
        () => byTestId(page, "building-create-preview"),
        { timeout: 10_000, label: "楼栋创建预览" },
      );
      const previewText = (await preview.text()).trim();
      ctx.assert(previewText.includes(name), "预览里没有楼栋名称");
      ctx.assert(
        await tapButtonByText(page, "确认创建"),
        "找不到「确认创建」按钮",
      );
      await ctx.waitFor(() => byTestId(page, "building-saved"), {
        timeout: 15_000,
        label: "楼栋创建成功",
      });

      buildingId = await ctx.mp.evaluate(function () {
        return (
          getApp()?.$vm?.$pinia?._s?.get("building-generation")?.savedBuilding
            ?.buildingId ?? ""
        );
      });
      ctx.assert(buildingId, "创建成功后没有拿到楼栋 ID");
      const created = await readBuilding(ctx, buildingId);
      ctx.assert(created?.name === name, "创建后 API 读回的楼栋名称不正确");
      ctx.assert(created?.room_count === 1, "创建后户号数量不是 1");
      await ctx.screenshot("building-created");

      ctx.assert(
        await tapButtonByText(page, "返回楼栋列表"),
        "找不到「返回楼栋列表」按钮",
      );
      await ctx.waitForPage("/pages/building/index", { timeout: 12_000 });

      const detail = await ctx.reLaunch(
        `/pages/building-extra/detail/index?building_id=${encodeURIComponent(
          buildingId,
        )}`,
      );
      await waitForSettled(detail).catch(() => {});
      const editLink = await ctx.waitFor(() => byText(detail, "修改名称"), {
        timeout: 10_000,
        label: "修改名称入口",
      });
      await editLink.tap();
      const editPage = await ctx.waitForPage(
        "/pages/building-extra/create/index",
        { timeout: 10_000 },
      );
      const nameInput = await byTestId(editPage, "building-name");
      ctx.assert(nameInput, "编辑楼栋缺少名称输入框");
      await nameInput.input(editedName);
      ctx.assert(await tapButtonByText(editPage, "保存"), "找不到保存按钮");
      await ctx.waitFor(() => byTestId(editPage, "building-saved"), {
        timeout: 12_000,
        label: "楼栋编辑保存成功",
      });
      ctx.assert(
        await tapButtonByText(editPage, "返回楼栋详情"),
        "找不到「返回楼栋详情」按钮",
      );
      await ctx.waitForPage("/pages/building-extra/detail/index", {
        timeout: 12_000,
      });
      const renamed = await readBuilding(ctx, buildingId);
      ctx.assert(renamed?.name === editedName, "编辑后 API 名称没有更新");
      await ctx.screenshot("building-edited");

      const current = await ctx.currentPage();
      const deleteLink = await ctx.waitFor(() => byText(current, "删除楼栋"), {
        timeout: 10_000,
        label: "删除楼栋入口",
      });
      // 开发者工具 native confirmModal 在页面自定义弹层上不稳定；
      // mock 系统确认结果，仍走真实删除按钮与 API。
      let mocked = false;
      try {
        await ctx.mp.mockWxMethod("showModal", { confirm: true, cancel: false });
        mocked = true;
        await deleteLink.tap();
        await ctx.waitFor(async () => !(await readBuilding(ctx, buildingId)), {
          timeout: 15_000,
          interval: 500,
          label: "删除楼栋完成",
        });
        await ctx
          .waitForPage("/pages/building/index", { timeout: 10_000 })
          .catch(() => {});
      } finally {
        if (mocked) await ctx.mp.restoreWxMethod("showModal").catch(() => {});
      }
      const afterDelete = await readBuilding(ctx, buildingId);
      ctx.assert(!afterDelete, "删除后 API 仍能读到楼栋");
      ctx.note(`已创建、改名并删除测试楼栋：${editedName}`);
      await ctx.screenshot("building-deleted");
    } finally {
      if (buildingId) {
        const cleaned = await cleanupBuilding(ctx, buildingId).catch(() => false);
        if (!cleaned) ctx.note("测试楼栋清理失败，请手动检查");
      }
    }
  },
};
