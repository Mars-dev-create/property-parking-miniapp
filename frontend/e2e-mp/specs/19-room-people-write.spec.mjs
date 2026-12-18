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

async function listSubjects(ctx, roomId) {
  const result = await request(
    ctx.config,
    ctx.session.accessToken,
    `/rooms/${encodeURIComponent(roomId)}/subjects`,
  );
  return result.status === 200 ? (result.payload?.data?.items ?? []) : [];
}

async function unbind(ctx, roomId, bindingId, version) {
  const result = await request(
    ctx.config,
    ctx.session.accessToken,
    `/rooms/${encodeURIComponent(roomId)}/subjects/${encodeURIComponent(
      bindingId,
    )}`,
    {
      method: "DELETE",
      body: JSON.stringify({ version, reason: "自动化测试清理" }),
    },
  );
  return result.status === 200;
}

export default {
  id: "room-people-write",
  title: "测试户号添加业主与租户并清理（受控写）",
  async run(ctx) {
    if (!ctx.config.writeEnabled) {
      ctx.skip("未启用 MP_UI_WRITE=1，跳过受控写用例");
    }
    if (!ctx.config.testRoomId) {
      ctx.skip("未设置 MP_UI_TEST_ROOM_ID，跳过户号人员写入");
    }
    if (!ctx.session.accessToken) {
      ctx.skip("缺少自动化只读会话，无法校验写入结果");
    }

    const roomId = ctx.config.testRoomId;
    const before = await listSubjects(ctx, roomId);
    if (before.some((item) => item.status === "active" && item.relation_type === "primary_owner")) {
      ctx.skip("测试户号已有主业主，避免修改真实数据");
    }
    if (before.some((item) => item.status === "active" && item.relation_type === "tenant")) {
      ctx.skip("测试户号已有租户，避免修改真实数据");
    }

    const stamp = Date.now().toString(36).slice(-6);
    const ownerName = `${ctx.config.writePrefix}-业主-${stamp}`;
    const tenantName = `${ctx.config.writePrefix}-租户-${stamp}`;
    const phone = `139${String(Date.now()).slice(-8)}`;
    const tenantPhone = `138${String(Date.now()).slice(-8)}`;
    const createdBindings = [];

    const roomUrl = `/pages/building-extra/room/index?room_id=${encodeURIComponent(
      roomId,
    )}`;
    const openForm = async (url, expectedPath) => {
      await ctx.mp.navigateTo(url);
      return ctx.waitForPage(expectedPath, { timeout: 12_000 });
    };

    try {
      const roomPage = await ctx.reLaunch(roomUrl);
      await waitForSettled(roomPage).catch(() => {});
      if (await byState(roomPage, "no-permission")) {
        ctx.skip("当前账号没有楼栋写权限");
      }

      const ownerPage = await openForm(
        `/pages/building-extra/room-owner/index?room_id=${encodeURIComponent(
          roomId,
        )}`,
        "/pages/building-extra/room-owner/index",
      );
      await waitForSettled(ownerPage).catch(() => {});
      const ownerTitle = await byText(ownerPage, "添加业主信息");
      ctx.assert(ownerTitle, "测试户号没有处于「添加业主信息」状态");
      await (await byTestId(ownerPage, "owner-name")).input(ownerName);
      await (await byTestId(ownerPage, "owner-phone")).input(phone);
      ctx.assert(await tapButtonByText(ownerPage, "保存"), "找不到业主保存按钮");
      await ctx.waitForPage(roomUrl.split("?")[0], { timeout: 12_000 });

      const afterOwner = await ctx.waitFor(
        async () => {
          const items = await listSubjects(ctx, roomId);
          const match = items.find(
            (item) =>
              item.status === "active" &&
              item.relation_type === "primary_owner" &&
              item.subject?.display_name === ownerName,
          );
          return match ?? null;
        },
        { timeout: 10_000, interval: 500, label: "业主关系创建" },
      );
      createdBindings.push(afterOwner);

      const tenantPage = await openForm(
        `/pages/building-extra/room-tenant/index?room_id=${encodeURIComponent(
          roomId,
        )}`,
        "/pages/building-extra/room-tenant/index",
      );
      await waitForSettled(tenantPage).catch(() => {});
      const tenantTitle = await byText(tenantPage, "添加租户信息");
      ctx.assert(tenantTitle, "测试户号没有处于「添加租户信息」状态");
      await (await byTestId(tenantPage, "tenant-name")).input(tenantName);
      await (await byTestId(tenantPage, "tenant-phone")).input(tenantPhone);
      ctx.assert(await tapButtonByText(tenantPage, "保存"), "找不到租户保存按钮");
      await ctx.waitForPage(roomUrl.split("?")[0], { timeout: 12_000 });

      const afterTenant = await ctx.waitFor(
        async () => {
          const items = await listSubjects(ctx, roomId);
          const match = items.find(
            (item) =>
              item.status === "active" &&
              item.relation_type === "tenant" &&
              item.subject?.display_name === tenantName,
          );
          return match ?? null;
        },
        { timeout: 10_000, interval: 500, label: "租户关系创建" },
      );
      createdBindings.push(afterTenant);

      ctx.note(`测试户号已添加业主「${ownerName}」和租户「${tenantName}」`);
      await ctx.screenshot("room-people-created");
    } finally {
      for (const binding of [...createdBindings].reverse()) {
        const cleaned = await unbind(
          ctx,
          roomId,
          binding.binding_id,
          binding.version,
        ).catch(() => false);
        if (!cleaned) {
          ctx.note(`主体关系 ${binding.binding_id} 清理失败，请手动检查`);
        }
      }
      const leftovers = (await listSubjects(ctx, roomId).catch(() => [])).filter(
        (item) =>
          item.status === "active" &&
          [ownerName, tenantName].includes(item.subject?.display_name),
      );
      for (const item of leftovers) {
        await unbind(ctx, roomId, item.binding_id, item.version).catch(() => {});
      }
    }
  },
};
