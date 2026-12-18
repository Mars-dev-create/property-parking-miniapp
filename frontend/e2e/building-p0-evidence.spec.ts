import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const evidence = path.resolve(process.cwd(), "../harness/evidence/runs/20260905-building-ui-optimization/ui-h5");
const buildingId = "11111111-1111-4111-8111-111111111111";
const tenantId = "22222222-2222-4222-8222-222222222222";
const communityId = "33333333-3333-4333-8333-333333333333";
async function screenshot(page: Page, name: string) {
  fs.mkdirSync(evidence, { recursive: true });
  await page.screenshot({ path: path.join(evidence, name + ".png"), fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
}

async function prepare(page: Page) {
  const state = {
    mode: "ready",
    deletes: 0,
    query: "",
    roomsFail: false,
    customerNatureScore: null as number | null,
    customerType: null as "A" | "B" | "C" | "D" | null,
    livingStatus: "unknown" as string,
    roomPatches: 0,
    featurePatches: 0,
  };
  const permissions = [
    "building.read",
    "building.write",
    "building.delete",
    "utility_fee.write",
    "property_fee.record",
    "room_feature.read",
    "room_feature.write",
  ];
  const summary = { session_id: "test-session", user_id: "test-user", tenant_id: tenantId, community_id: communityId, community_timezone: "Asia/Shanghai", business_date: "2026-09-05", business_year: 2026, role_codes: ["OWNER"], permissions, expires_at: "2099-01-01T00:00:00Z" };
  const building = { building_id: buildingId, name: "虚构验收楼", status: "active", unit_count: 1, room_count: 1, version: 1, completeness_status: "incomplete", overdue_count: 0 };
  await page.addInitScript(() => localStorage.setItem("property-auth-refresh-v1", JSON.stringify({ type: "object", data: { refreshToken: "fake-building-ui-refresh-for-test-only", refreshExpiresAt: Date.now() + 86400000 } })));
  await page.route("http://127.0.0.1:8000/api/v1/**", async route => {
    const url = new URL(route.request().url());
    const api = url.pathname.replace("/api/v1", "");
    let data: unknown;
    let status = 200;
    if (api === "/auth/refresh") data = { access_token: "fake-ui-access", refresh_token: "fake-building-ui-refresh-for-test-only", expires_at: summary.expires_at, refresh_expires_at: summary.expires_at, session: summary };
    else if (api === "/auth/session") data = summary;
    else if (api === "/auth/session/scopes") data = [{ ...summary, tenant_name: "虚构验收物业", community_name: "虚构验收小区" }];
    else if (api === "/buildings") {
      state.query = url.searchParams.get("query") || "";
      status = state.mode === "error" ? 503 : state.mode === "permission" ? 403 : 200;
      data = { items: state.mode === "empty" || state.query ? [] : [building], next_cursor: null, has_more: false };
    } else if (api === `/buildings/${buildingId}`) {
      if (route.request().method() === "DELETE") {
        state.deletes += 1;
        expect(route.request().postDataJSON()).toEqual({ version: 1 });
        expect(route.request().headers()["idempotency-key"]).toBeTruthy();
        state.mode = "empty";
        data = { building_id: buildingId, deleted: true, idempotency_replayed: false };
      } else data = { ...building, tenant_id: tenantId, community_id: communityId, floor_count: 1, generation: { version: 2, mode: "rules", start_floor: 1, highest_floor: 1, default_rooms_per_floor: 1, numbering_style: "floor_dash_sequence", units: [{ unit_no: 1, name: "1单元" }], skipped_floors: [], floor_overrides: [] }, units: [{ unit_id: "unit-test", unit_no: 1, name: "1单元", status: "active", room_count: 1 }] };
    } else if (api.startsWith("/units/unit-test/rooms")) {
      status = state.roomsFail ? 503 : 200;
      data = { unit_id: "unit-test", building_id: buildingId, items: [{ room_id: "room-test", floor_no: 1, room_no: "01", display_name: "1-01", status: "active", living_status: state.livingStatus, billing_status: "not_created", owner_registration_status: "not_registered", customer_type: state.customerType ?? "A", version: 1, feature_summary: [{ code: "party_member", label: "党员", quantity: 1, unit: "人" }], feature_extra_count: 0 }], next_cursor: null, has_more: false };
    } else if (api === "/rooms/room-test") {
      if (route.request().method() !== "GET") {
        state.roomPatches += 1;
        const body = (route.request().postDataJSON() ?? {}) as {
          customer_nature_score?: number | null;
          customer_type?: "A" | "B" | "C" | "D" | null;
          living_status?: string;
        };
        if ("customer_nature_score" in body) state.customerNatureScore = body.customer_nature_score ?? null;
        if ("customer_type" in body) state.customerType = body.customer_type ?? null;
        if ("living_status" in body) state.livingStatus = body.living_status ?? "unknown";
      }
      data = {
        room_id: "room-test",
        tenant_id: tenantId,
        community_id: communityId,
        building_id: buildingId,
        building_name: "虚构验收楼",
        unit_id: "unit-test",
        unit_no: 1,
        unit_name: "1单元",
        floor_no: 1,
        room_no: "01",
        display_name: "1-01",
        status: "active",
        version: 1,
        area_sqm: null,
        living_status: state.livingStatus,
        room_tags: [],
        usage_purpose: "unknown",
        customer_nature_score: state.customerNatureScore,
        customer_type: state.customerType,
        property_fee_mode: "prepay",
        property_fee_months: 0,
        property_fee_monthly_fee: "0.00",
        property_fee_period_start: null,
        property_fee_period_end: null,
        owner_voice: "",
      };
    } else if (api.startsWith("/rooms/room-test/features")) {
      if (route.request().method() !== "GET") state.featurePatches += 1;
      data = {
        room_id: "room-test",
        items: [
          {
            code: "party_member",
            label: "党员",
            group: "people",
            value_kind: "quantity",
            unit: "人",
            definition: "党员",
            display_order: 40,
            grid_visible: true,
            presence: "present",
            quantity: 1,
            flag_value: null,
            has_note: false,
            note: null,
            verified_at: null,
            verified_by_member_id: null,
            verified_by_name: null,
            version: 1,
          },
        ],
        total: 1,
      };
    } else if (api === "/subjects/sub-tenant-test") {
      data = {
        subject_id: "sub-tenant-test",
        tenant_id: tenantId,
        subject_type: "individual",
        display_name: "李四",
        individual_name: "李四",
        organization_name: null,
        display_credit_code: null,
        full_credit_code: null,
        status: "active",
        version: 1,
        contacts: [
          {
            contact_id: "c-tenant-test",
            contact_type: "phone",
            label: "mobile",
            is_primary: true,
            display_value: "13900002222",
            full_value: "13900002222",
          },
        ],
        assets: [],
        has_note: false,
        note: null,
        idempotency_replayed: false,
      };
    } else if (api === "/subjects/sub-owner-test") {
      data = {
        subject_id: "sub-owner-test",
        tenant_id: tenantId,
        subject_type: "individual",
        display_name: "张三",
        individual_name: "张三",
        organization_name: null,
        display_credit_code: null,
        full_credit_code: null,
        status: "active",
        version: 1,
        contacts: [
          {
            contact_id: "c-owner-test",
            contact_type: "phone",
            label: "mobile",
            is_primary: true,
            display_value: "13800001111",
            full_value: "+8613800001111",
          },
        ],
        assets: [],
        has_note: false,
        note: null,
        idempotency_replayed: false,
      };
    } else if (api.startsWith("/rooms/room-test/subjects")) {
      const tenantSubject = {
        subject_id: "sub-tenant-test",
        tenant_id: tenantId,
        subject_type: "individual",
        display_name: "李四",
        individual_name: "李四",
        organization_name: null,
        display_credit_code: null,
        full_credit_code: null,
        status: "active",
        version: 1,
        contacts: [
          {
            contact_id: "c-tenant-test",
            contact_type: "phone",
            label: "mobile",
            is_primary: true,
            display_value: "13900002222",
            full_value: "13900002222",
          },
        ],
        assets: [],
        has_note: false,
        note: null,
        idempotency_replayed: false,
      };
      const tenantBinding = (bindingId: string, bindingStatus: string, ended: string | null) => ({
        binding_id: bindingId,
        room_id: "room-test",
        relation_type: "tenant",
        source: "manual",
        status: bindingStatus,
        started_at: "2026-02-01T00:00:00Z",
        ended_at: ended,
        version: 1,
        idempotency_replayed: false,
        subject: tenantSubject,
      });
      data = {
        room_id: "room-test",
        items: [
          ...[tenantBinding("bind-tenant-active", "active", null)],
          tenantBinding("bind-tenant-ended-1", "inactive", "2026-03-01T00:00:00Z"),
          tenantBinding("bind-tenant-ended-2", "inactive", "2026-04-01T00:00:00Z"),
        ],
        total: 3,
      };
      data.items.push({
        binding_id: "bind-owner-test",
        room_id: "room-test",
        relation_type: "primary_owner",
        source: "manual",
        status: "active",
        started_at: "2026-01-01T00:00:00Z",
        ended_at: null,
        version: 1,
        idempotency_replayed: false,
        subject: {
          subject_id: "sub-owner-test",
          tenant_id: tenantId,
          subject_type: "individual",
          display_name: "张三",
          individual_name: "张三",
          organization_name: null,
          display_credit_code: null,
          full_credit_code: null,
          status: "active",
          version: 1,
          contacts: [
            {
              contact_id: "c-owner-test",
              contact_type: "phone",
              label: "mobile",
              is_primary: true,
              display_value: "13800001111",
              full_value: "13800001111",
            },
          ],
          assets: [],
          has_note: false,
          note: null,
          idempotency_replayed: false,
        },
      });
    } else if (api === "/rooms/room-test/property-fee-years") {
      data = { room_id: "room-test", items: [], total: 0 };
    } else if (api === "/rooms/room-test/bills") {
      data = { room_id: "room-test", items: [], total: 0 };
    } else if (api === "/rooms/room-test/utility-meters" || api === "/rooms/room-test/utility-records") {
      data = { room_id: "room-test", items: [], total: 0 };
    } else status = 404;
    await route.fulfill({ status, contentType: "application/json", body: JSON.stringify(status >= 400 ? { error: { code: status === 403 ? "FORBIDDEN" : "TEST_UNAVAILABLE", message: status === 403 ? "无权查看楼栋" : "验收模拟：服务暂不可用", request_id: "p0-test", details: {} } } : { data, meta: { request_id: "p0-test" } }) });
  });
  return state;
}

test("楼栋详情入口、取消删除与确认删除", async ({ page }) => {
  const state = await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/building/index");
  await expect(page.getByText("1-01", { exact: true })).toBeVisible();
  await expect(page.getByTestId("open-building-menu")).toContainText("虚构验收楼");
  await expect(page.getByTestId("open-unit-menu")).toContainText("1单元");
  await screenshot(page, "p0-list-ready-390");

  // 楼栋详情入口：齿轮统一管理面板里的「修改楼栋」
  const manage = page.getByTestId("open-community-menu");
  await expect(manage).toBeVisible();
  await manage.click();
  await expect(page.getByTestId("open-building-detail")).toBeVisible();
  await page.getByTestId("open-building-detail").click();
  await expect(page).toHaveURL(/pages\/building-extra\/detail\/index/);
  await expect(page.getByText("物业费批量生成", { exact: true })).toBeVisible();
  await expect(page.getByText("批量抄表", { exact: true })).toBeVisible();
  await expect(page.getByText("表计初始化", { exact: true })).toBeVisible();

  // 详情页用原生导航栏，没有页内返回控件，直接回到列表
  await page.goto("/#/pages/building/index");
  await expect(page.getByText("1-01", { exact: true })).toBeVisible();

  // 删除入口同样在统一管理面板里：先取消再确认
  await manage.click();
  await page.getByTestId("delete-selected-building").click();
  const confirmModal = page.locator(".uni-modal");
  await expect(confirmModal).toBeVisible();
  await screenshot(page, "p0-delete-confirm-390");
  expect(state.deletes).toBe(0);
  await confirmModal.locator(".uni-modal__btn_default").click();
  // uni 的 H5 弹窗关闭后是隐藏而不是从 DOM 移除
  await expect(confirmModal).toBeHidden();
  expect(state.deletes).toBe(0);
  // 取消后管理面板已收起，重新打开再走确认分支
  await manage.click();
  await page.getByTestId("delete-selected-building").click();
  await expect(page.locator(".uni-modal")).toBeVisible();
  await page.locator(".uni-modal__btn_primary").click();
  await expect(page.getByText("1-01", { exact: true })).toHaveCount(0);
  await expect(page.getByTestId("open-building-create")).toBeVisible();
  expect(state.deletes).toBe(1);
  await screenshot(page, "p0-list-empty-390");
  await page.getByTestId("open-building-create").click();
  await expect(page.getByTestId("building-create-sheet")).toBeVisible();
  await expect(page.getByText("新建楼栋", { exact: true })).toBeVisible();
  // 向导三视口与校验截图在 building-slice-evidence.spec.ts 覆盖
});

test("户号弹层左上角完整显示楼栋与户号", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/building/index");
  await expect(page.getByText("1-01", { exact: true })).toBeVisible();
  await page.locator(".outer-room-cell").click();
  const identity = page.getByTestId("room-sheet-identity");
  await expect(identity).toBeVisible();
  await expect(identity.getByText("虚构验收楼", { exact: true })).toBeVisible();
  await expect(identity.getByText("1-01", { exact: true })).toBeVisible();
  const inline = await identity.evaluate((node) => {
    const building = node.querySelector(".room-quick-sheet__building-name");
    const roomNo = node.querySelector(".room-quick-sheet__room-no");
    if (!building || !roomNo) return false;
    const title = building.getBoundingClientRect();
    const number = roomNo.getBoundingClientRect();
    return (
      building.textContent?.trim() === "虚构验收楼" &&
      roomNo.textContent?.trim() === "1-01" &&
      number.left >= title.right - 2 &&
      number.top < title.bottom
    );
  });
  expect(inline).toBe(true);
  await screenshot(page, "p0-room-sheet-identity-390");
  // 弹层不再提供「查看户号完整详情」入口，直接进入户号详情页继续同一批断言
  await page.goto("/#/pages/building-extra/room/index?room_id=room-test");
  await expect(page).toHaveURL(/pages\/building-extra\/room\/index\?room_id=room-test/);
  await expect(page.getByTestId("edit-room-profile")).toBeVisible();
  await expect(page.getByTestId("room-sheet-nature")).toHaveText(/未设置/);
  await expect(page.getByTestId("room-sheet-type")).toHaveText(/未设置/);
  await page.getByTestId("room-sheet-nature").click();
  await expect(page.getByText("选择客户性质", { exact: true })).toBeVisible();
  await expect(page.getByText("5分 · 忠实客户", { exact: true })).toBeVisible();
  await expect(page.getByText("1分 · 极其负向客户", { exact: true })).toBeVisible();
  const natureGreen = await page.getByTestId("room-sheet-class-option").filter({ hasText: "5分 · 忠实客户" }).locator(".picker-option__mark").evaluate((node) => getComputedStyle(node).backgroundColor);
  expect(natureGreen.replace(/\s/g, "")).toMatch(/rgb\(34,197,94\)|#22c55e/i);
  const natureRed = await page.getByTestId("room-sheet-class-option").filter({ hasText: "1分 · 极其负向客户" }).locator(".picker-option__mark").evaluate((node) => getComputedStyle(node).backgroundColor);
  expect(natureRed.replace(/\s/g, "")).toMatch(/rgb\(239,68,68\)|#ef4444/i);
  const naturePatch = page.waitForResponse(
    (response) =>
      response.url().includes("/rooms/room-test") &&
      ["POST", "PATCH"].includes(response.request().method()),
  );
  await page.getByText("3分 · 中立客户", { exact: true }).click();
  await naturePatch;
  await expect(page.getByTestId("room-sheet-nature")).toHaveText(/3分/);
  await page.getByTestId("room-sheet-nature").click();
  const natureDot = await page.locator(".picker-option--selected .picker-option__mark").evaluate((node) => getComputedStyle(node).backgroundColor);
  expect(natureDot.replace(/\s/g, "")).toMatch(/rgb\(148,163,184\)|#94a3b8/i);
  await page.locator(".picker-sheet__backdrop").click();
  await page.getByTestId("room-sheet-type").click();
  await expect(page.getByText("选择客户类型", { exact: true })).toBeVisible();
  await expect(page.getByText("A类 · 重点客户", { exact: true })).toBeVisible();
  await expect(page.getByText("D类 · 争取客户", { exact: true })).toBeVisible();
  const typeGreen = await page.getByTestId("room-sheet-class-option").filter({ hasText: "A类 · 重点客户" }).locator(".picker-option__mark").evaluate((node) => getComputedStyle(node).backgroundColor);
  expect(typeGreen.replace(/\s/g, "")).toMatch(/rgb\(22,163,74\)|#16a34a/i);
  const typeRed = await page.getByTestId("room-sheet-class-option").filter({ hasText: "D类 · 争取客户" }).locator(".picker-option__mark").evaluate((node) => getComputedStyle(node).backgroundColor);
  expect(typeRed.replace(/\s/g, "")).toMatch(/rgb\(239,68,68\)|#ef4444/i);
  const typePatch = page.waitForResponse(
    (response) =>
      response.url().includes("/rooms/room-test") &&
      ["POST", "PATCH"].includes(response.request().method()),
  );
  await page.getByText("B类 · 优质客户", { exact: true }).click();
  await typePatch;
  await expect(page.getByTestId("room-sheet-type")).toHaveText(/B/);
  await page.getByTestId("room-sheet-type").click();
  const typeBadge = await page.locator(".picker-option--selected .picker-option__mark").evaluate((node) => getComputedStyle(node).backgroundColor);
  expect(typeBadge.replace(/\s/g, "")).toMatch(/rgb\(37,99,235\)|#2563eb/i);
  await page.locator(".picker-sheet__backdrop").click();
});

test("户号弹层展示四块摘要并跳转独立登记页", async ({ page }) => {
  const state = await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/building/index");
  await expect(page.getByText("1-01", { exact: true })).toBeVisible();
  const livingFill = await page.locator(".outer-room-cell").first().evaluate((node) => getComputedStyle(node).backgroundColor);
  expect(livingFill.replace(/\s/g, "")).toMatch(/rgb\(231,226,219\)|#e7e2db/i);
  await expect(page.locator(".outer-room-cell__mark")).toHaveCount(1);
  await expect(page.locator(".outer-room-cell__mark-glyph")).toHaveText("党");
  await expect(page.locator(".outer-room-cell__type")).toHaveText("A");
  const typeOnGrid = await page.locator(".outer-room-cell__type").evaluate((node) => {
    const styled = node.querySelector("[style]") ?? node.firstElementChild ?? node;
    return getComputedStyle(styled).color;
  });
  expect(typeOnGrid.replace(/\s/g, "")).toMatch(/rgb\(22,163,74\)|#16a34a/i);
  await page.locator(".outer-room-cell").click();
  await expect(page.getByTestId("room-sheet-add-owner")).toBeVisible();
  await expect(page.getByTestId("room-sheet-add-owner")).toContainText("张三");
  await expect(page.getByTestId("room-sheet-add-owner")).toContainText("138****1111");
  await expect(page.getByTestId("room-sheet-fee-row")).toBeVisible();
  await expect(page.getByTestId("room-sheet-add-tenant")).toContainText("李四");
  await expect(page.getByTestId("room-sheet-content")).toContainText("水电费");
  // 备注与保存按钮都已在早前改版里移出弹层
  await expect(page.getByTestId("room-sheet-remark")).toHaveCount(0);
  await expect(page.getByTestId("room-sheet-save")).toHaveCount(0);
  await screenshot(page, "p0-room-sheet-register-summary-390");

  // 物业费摘要行 → 独立物业费页
  const feeWait = page.waitForURL(/pages\/building-extra\/room-fee\/index\?room_id=room-test/);
  await page.getByTestId("room-sheet-fee-row").click();
  await feeWait;
  await expect(page.getByTestId("period-picker")).toBeVisible();
  await expect(page.getByTestId("room-fee-period")).toBeVisible();
  await expect(page.getByText("按年预存", { exact: true })).toHaveCount(0);
  await page.getByTestId("page-nav-header-back").click();
  await expect(page.getByTestId("room-sheet-fee-row")).toBeVisible();

  // 住户行 → 住户与居住详情（备注、业主原声、居住状态都在这里维护）
  const residentWait = page.waitForURL(/pages\/building-extra\/room-resident\/index\?room_id=room-test/);
  await page.getByTestId("room-sheet-add-owner").click();
  await residentWait;
  await expect(page.getByText("住户与居住详情", { exact: true })).toBeVisible();
  await expect(page.getByText("沟通记录", { exact: true })).toBeVisible();
  await page.locator(".resident-header__back").click();
  await expect(page.getByTestId("room-sheet-add-owner")).toBeVisible();

  // 表计行 → 独立水电费页
  const utilityWait = page.waitForURL(/pages\/building-extra\/room-utility\/index\?room_id=room-test/);
  const meterRow = page.locator(".room-quick-sheet__meter").first();
  if (await meterRow.count()) await meterRow.click();
  else await page.getByTestId("room-sheet-utility-empty").click();
  await utilityWait;
  await expect(page.getByTestId("utility-type-switch")).toBeVisible();
  await expect(page.getByText("水表号", { exact: true })).toHaveCount(0);
  await page.getByTestId("page-nav-header-back").click();
  await expect(page.getByTestId("room-sheet-content")).toBeVisible();
});

test("列表异常重试、户号异常重试及无权限", async ({ page }) => {
  const state = await prepare(page);
  state.mode = "error";
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/building/index");
  await expect(page.getByText("楼栋加载失败", { exact: true })).toBeVisible();
  await screenshot(page, "p0-list-error-390");
  state.mode = "ready"; state.roomsFail = true;
  await page.getByText("重新加载", { exact: true }).click();
  await expect(page.getByText("户号加载失败", { exact: true })).toBeVisible();
  state.roomsFail = false;
  await page.getByText("重新加载户号", { exact: true }).click();
  await expect(page.getByText("1-01", { exact: true })).toBeVisible();
  state.mode = "permission";
  await page.reload();
  await expect(page.getByText("无权查看楼栋", { exact: true }).first()).toBeVisible();
  await screenshot(page, "p0-list-no-permission-390");
});

test("户弹层识别标注保存后重开仍保持选中", async ({ page }) => {
  const baseFeatures = [
    ["party_member", "党员", "people", "quantity", "人", 40],
    ["elderly", "老人", "people", "quantity", "人", 10],
    ["child", "小孩", "people", "quantity", "人", 20],
    ["pet", "宠物", "pets", "quantity", "只", 5],
    ["pet_dog", "狗", "pets", "quantity", "只", 50],
    ["pet_cat", "猫", "pets", "quantity", "只", 60],
    ["pet_other", "其他宠物", "pets", "quantity", "只", 70],
    ["disabled", "残障", "people", "quantity", "人", 30],
    ["low_income_household", "低保", "household", "flag", null, 80],
    ["for_sale", "在售", "household", "flag", null, 90],
    ["vehicle", "车辆", "household", "quantity", "辆", 100],
  ] as const;
  const savedFeatures = new Map<string, { presence: string; quantity: number | null; version: number }>();
  function featureItems() {
    return baseFeatures.map(([code, label, group, valueKind, unit, order]) => {
      const saved = savedFeatures.get(code);
      return {
        code,
        label,
        group,
        value_kind: valueKind,
        unit,
        definition: label,
        display_order: order,
        grid_visible: true,
        presence: saved?.presence ?? "unregistered",
        quantity: saved?.quantity ?? null,
        flag_value: null,
        has_note: false,
        note: null,
        verified_at: null,
        verified_by_member_id: null,
        verified_by_name: null,
        version: saved?.version ?? 0,
      };
    });
  }
  await prepare(page);
  let updatePayload: unknown = null;
  await page.route(/\/api\/v1\/rooms\/room-test\/features(?:\?.*)?$/, async (route) => {
    if (route.request().method() !== "GET") {
      updatePayload = route.request().postDataJSON();
      for (const item of (updatePayload as { items: Array<{ code: string; version: number; presence: string; quantity: number | null }> }).items) {
        savedFeatures.set(item.code, {
          presence: item.presence,
          quantity: item.quantity,
          version: item.version + 1,
        });
      }
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: {
            room_id: "room-test",
            items: baseFeatures
              .filter(([code]) => savedFeatures.has(code))
              .map(([code, , , , , order]) => ({
                code,
                presence: savedFeatures.get(code)?.presence,
                quantity: savedFeatures.get(code)?.quantity,
                version: savedFeatures.get(code)?.version,
                display_order: order,
              })),
            total: savedFeatures.size,
            idempotency_replayed: false,
          },
          meta: { request_id: "room-feature-persist" },
        }),
      });
      return;
    }
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        data: { room_id: "room-test", items: featureItems(), total: baseFeatures.length },
        meta: { request_id: "room-feature-list" },
      }),
    });
  });

  await page.setViewportSize({ width: 390, height: 844 });
  // 居住特征现在在户号详情页维护（弹层不再有「户号设置」入口）
  await page.goto("/#/pages/building-extra/room/index?room_id=room-test");
  await expect(page.getByTestId("room-features-section")).toBeVisible();
  const petRow = page.getByTestId("room-feature-row-pet");
  await expect(petRow).toBeVisible();
  await expect(petRow).toContainText("未登记");

  await petRow.click();
  const editSheet = page.getByTestId("room-feature-edit-sheet");
  await expect(editSheet).toBeVisible();

  const patchWait = page.waitForResponse(
    (response) =>
      response.url().match(/\/rooms\/room-test\/features/) &&
      ["PATCH", "POST"].includes(response.request().method()) &&
      response.status() === 200,
  );
  await editSheet.getByText("有", { exact: true }).click();
  await page.getByTestId("room-feature-save-item").click();
  await patchWait;
  expect(updatePayload).toEqual({
    items: [
      {
        code: "pet",
        version: 0,
        presence: "present",
        quantity: 1,
        flag_value: null,
        note: null,
      },
    ],
  });

  // 重新进入页面后仍然是「有」
  await page.goto("/#/pages/building/index");
  await expect(page.getByText("1-01", { exact: true })).toBeVisible();
  await page.goto("/#/pages/building-extra/room/index?room_id=room-test");
  // 行上以「宠物 1只」呈现已确认与数量
  await expect(page.getByTestId("room-feature-row-pet")).toContainText("1只");
  await screenshot(page, "p0-room-sheet-mark-persisted-390");
});

test("户号设置改居住状态保存后网格同步刷新", async ({ page }) => {
  const state = await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/building/index");
  await expect(page.getByText("1-01", { exact: true })).toBeVisible();
  await page.locator(".outer-room-cell").first().click();
  // 居住状态现在在「住户与居住详情」页维护，弹层住户行就是入口
  const residentWait = page.waitForURL(/pages\/building-extra\/room-resident\/index\?room_id=room-test/);
  await page.getByTestId("room-sheet-add-owner").click();
  await residentWait;
  await expect(page.getByText("居住状态", { exact: true })).toBeVisible();
  await page.locator(".status-option").filter({ hasText: "装修中" }).click();
  const patchWait = page.waitForRequest((req) => {
    const url = req.url();
    return (
      url.includes("/rooms/room-test") &&
      req.method() === "POST" &&
      (req.headers()["x-http-method-override"] ?? "") === "PATCH"
    );
  });
  await page.locator(".bottom-button--save").click();
  const patch = await patchWait;
  expect(patch.postDataJSON()).toMatchObject({
    living_status: "renovating",
  });
  expect(state.livingStatus).toBe("renovating");
  await expect(page.locator(".outer-room-cell").first()).toContainText("装修中");
  await expect(page.locator(".outer-room-cell").first()).not.toContainText("长住");
});

test("租户卡只统计有效租户关系", async ({ page }) => {
  await prepare(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/building/index");
  await expect(page.getByText("1-01", { exact: true })).toBeVisible();
  await page.locator(".outer-room-cell").first().click();
  const tenantCard = page.getByTestId("room-sheet-add-tenant");
  await expect(tenantCard).toContainText("李四");
  await expect(tenantCard).not.toContainText("等");
  const ownerCard = page.getByTestId("room-sheet-add-owner");
  await expect(ownerCard).toContainText("张三");
});
