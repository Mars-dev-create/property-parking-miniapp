import {
  expect,
  test,
  type Browser,
  type Locator,
  type Page,
  type Response,
} from "@playwright/test";

import manifestData from "../../backend/.data/h5-demo-manifest.json";

type H5DemoManifest = {
  rooms: Record<string, string>;
};

type RoleOverviewPayload = {
  data: {
    permissions: Array<{ code: string }>;
    custom_roles: Array<{
      role_id: string;
      code: string;
      name: string;
      permissions: string[];
      version: number;
    }>;
  };
};

type MemberPagePayload = {
  data: {
    items: Array<{
      membership_id: string;
      display_name: string;
      version: number;
    }>;
  };
};

const manifest = manifestData as H5DemoManifest;
const apiBaseUrl = "http://127.0.0.1:8000/api/v1";
const evidenceDir = "../harness/evidence/runs/NIGHT-11/ui";

async function agreeToPolicies(page: Page) {
  await page.locator("uni-checkbox .uni-checkbox-input").click();
}

async function selectPickerOption(page: Page, picker: Locator, optionLabel: string) {
  const originalViewport = page.viewportSize() ?? { width: 390, height: 844 };
  await page.setViewportSize({ width: 844, height: Math.max(originalViewport.height, 600) });
  await picker.click();
  await page
    .locator(".uni-picker-container:visible .uni-picker-select .uni-picker-item")
    .filter({ hasText: optionLabel })
    .click();
  await page.setViewportSize(originalViewport);
}

async function loginAs(page: Page, persona: string, community = "锦云府（演示）") {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("本地开发会话", { exact: true })).toBeVisible();
  if (persona !== "负责人（专业版）") {
    await selectPickerOption(page, page.locator(".development-login uni-picker"), persona);
  }
  await agreeToPolicies(page);
  await page.getByText("以该身份登录", { exact: true }).click();
  const scopeTitle = page.getByText("选择当前工作小区", { exact: true });
  const landing = page
    .getByText(persona === "101 室业主" ? "我的房屋" : "楼栋管理", { exact: true })
    .first();
  await expect(scopeTitle.or(landing)).toBeVisible();
  if (await scopeTitle.isVisible()) {
    await page.locator(".scope-row", { hasText: community }).click();
  }
  await expect(landing).toBeVisible();
}

async function expectLoginRequired(page: Page) {
  await page.reload();
  await expect(page.getByText("进入工作空间", { exact: true })).toBeVisible();
}

async function openRoles(page: Page) {
  const responsePromise = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/v1/roles") && response.request().method() === "GET",
  );
  await page.goto("/#/pages/profile/roles/index");
  const response = await responsePromise;
  await expect(page.getByText("角色与权限", { exact: true }).first()).toBeVisible();
  return response;
}

async function fillField(container: Locator, label: string, value: string) {
  await container.locator(".app-field", { hasText: label }).locator("input").fill(value);
}

async function prepareEvidence(page: Page) {
  await page.locator("uni-toast").waitFor({ state: "hidden" }).catch(() => undefined);
  await page.evaluate(() => window.scrollTo(0, 0));
}

async function createBlankRole(page: Page, name: string) {
  await page.getByText("新建角色", { exact: true }).click();
  const editor = page.locator(".role-editor");
  await fillField(editor, "角色名称", name);
  await editor.locator(".permission-toggle").click();
  await editor.locator(".permission-row", { hasText: "楼栋查看" }).click();
  await editor.locator(".permission-row", { hasText: "楼栋编辑" }).click();
  await fillField(editor, "变更原因", "建立限定楼栋协作岗位");
  const responsePromise = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/v1/roles") && response.request().method() === "POST",
  );
  await editor.getByText("保存角色", { exact: true }).click();
  expect((await responsePromise).status()).toBe(201);
  await expect(page.locator(".role-row", { hasText: name })).toBeVisible();
}

async function copyAndDeactivateTemporaryRole(page: Page) {
  const clerk = page.locator(".role-row", { hasText: "CLERK" });
  await clerk.getByText("复制", { exact: true }).click();
  let editor = page.locator(".role-editor");
  await fillField(editor, "角色名称", "Night 11 临时文员");
  await fillField(editor, "变更原因", "验证角色模板复制");
  const copyResponse = page.waitForResponse(
    (response) =>
      response.url().includes("/actions/copy") && response.request().method() === "POST",
  );
  await editor.getByText("保存角色", { exact: true }).click();
  expect((await copyResponse).status()).toBe(201);

  const temporary = page.locator(".role-row", { hasText: "Night 11 临时文员" });
  await temporary.getByText("编辑", { exact: true }).click();
  editor = page.locator(".role-editor");
  await fillField(editor, "变更原因", "临时模板验证完成");
  await editor.getByText("停用此角色", { exact: true }).click();
  const deactivateResponse = page.waitForResponse(
    (response) =>
      response.url().includes("/actions/deactivate") && response.request().method() === "POST",
  );
  await page.locator(".uni-modal__btn_primary").click();
  expect((await deactivateResponse).status()).toBe(200);
  await expect(temporary).toHaveCount(0);
}

async function runtimeApiHeaders(response: Response): Promise<Record<string, string>> {
  const headers = await response.request().allHeaders();
  expect(headers.authorization).toBeTruthy();
  expect(headers["x-tenant-id"]).toBeTruthy();
  expect(headers["x-community-id"]).toBeTruthy();
  return {
    Authorization: headers.authorization ?? "",
    "X-Tenant-ID": headers["x-tenant-id"] ?? "",
    "X-Community-ID": headers["x-community-id"] ?? "",
  };
}

async function saveMemberEditor(page: Page) {
  const responsePromise = page.waitForResponse(
    (response) =>
      response.url().includes("/api/v1/members/") &&
      response.request().method() === "POST" &&
      response.request().headers()["x-http-method-override"] === "PATCH",
  );
  await page.locator(".member-editor").getByText("保存调整", { exact: true }).click();
  await page.locator(".uni-modal__btn_primary").click();
  expect((await responsePromise).status()).toBe(200);
  await expect(page.locator(".member-editor")).toBeHidden();
}

async function createBrowserPage(browser: Browser) {
  const context = await browser.newContext({
    baseURL: "http://127.0.0.1:4174",
    locale: "zh-CN",
    timezoneId: "Asia/Shanghai",
    colorScheme: "light",
    reducedMotion: "reduce",
    viewport: { width: 390, height: 844 },
  });
  return { context, page: await context.newPage() };
}

test("专业版角色 CRUD、409 保留、楼栋范围和会话失效形成真实闭环", async ({
  page: ownerPage,
  browser,
}) => {
  test.setTimeout(180_000);
  const roleName = "Night 11 楼栋协管";
  const finalRoleName = "Night 11 楼栋运营";

  await loginAs(ownerPage, "负责人（专业版）");
  let rolesResponse = await openRoles(ownerPage);
  await createBlankRole(ownerPage, roleName);
  await copyAndDeactivateTemporaryRole(ownerPage);

  rolesResponse = await openRoles(ownerPage);
  let payload = (await rolesResponse.json()) as RoleOverviewPayload;
  const role = payload.data.custom_roles.find((item) => item.name === roleName);
  expect(role).toBeDefined();
  const headers = await runtimeApiHeaders(rolesResponse);
  const permissionMap = Object.fromEntries(
    payload.data.permissions.map((permission) => [
      permission.code,
      role?.permissions.includes(permission.code) ?? false,
    ]),
  );

  const roleRow = ownerPage.locator(".role-row", { hasText: roleName });
  await roleRow.getByText("编辑", { exact: true }).click();
  let editor = ownerPage.locator(".role-editor");
  await fillField(editor, "角色名称", "Night 11 界面草稿");
  await fillField(editor, "变更原因", "验证版本冲突保留表单");

  const concurrentUpdate = await ownerPage.request.post(`${apiBaseUrl}/roles/${role?.role_id}`, {
    headers: {
      ...headers,
      "Content-Type": "application/json",
      "Idempotency-Key": crypto.randomUUID(),
      "X-HTTP-Method-Override": "PATCH",
    },
    data: {
      expected_version: role?.version,
      name: "Night 11 服务端版本",
      permissions: permissionMap,
      reason: "制造可验证的并发版本变化",
    },
  });
  expect(concurrentUpdate.status()).toBe(200);

  const conflictResponse = ownerPage.waitForResponse(
    (response) =>
      response.url().endsWith(`/api/v1/roles/${role?.role_id}`) &&
      response.request().method() === "POST" &&
      response.request().headers()["x-http-method-override"] === "PATCH",
  );
  await editor.getByText("保存角色", { exact: true }).click();
  expect((await conflictResponse).status()).toBe(409);
  await expect(editor.getByText("刷新最新版本", { exact: true })).toBeVisible();
  await expect(editor.locator(".app-field", { hasText: "角色名称" }).locator("input"))
    .toHaveValue("Night 11 界面草稿");
  await prepareEvidence(ownerPage);
  await ownerPage.screenshot({
    path: `${evidenceDir}/02-role-conflict-mobile-390.png`,
    fullPage: true,
  });

  await editor.getByText("刷新最新版本", { exact: true }).click();
  editor = ownerPage.locator(".role-editor");
  await fillField(editor, "角色名称", finalRoleName);
  await fillField(editor, "变更原因", "采用最新版本完成角色更新");
  const updateResponse = ownerPage.waitForResponse(
    (response) =>
      response.url().endsWith(`/api/v1/roles/${role?.role_id}`) &&
      response.request().method() === "POST" &&
      response.request().headers()["x-http-method-override"] === "PATCH",
  );
  await editor.getByText("保存角色", { exact: true }).click();
  expect((await updateResponse).status()).toBe(200);
  await expect(ownerPage.locator(".role-row", { hasText: finalRoleName })).toBeVisible();
  await prepareEvidence(ownerPage);
  await ownerPage.screenshot({
    path: `${evidenceDir}/01-role-list-mobile-390.png`,
    fullPage: true,
  });

  const manager = await createBrowserPage(browser);
  try {
    await loginAs(manager.page, "小区经理");

    let buildingOptionRequestCount = 0;
    ownerPage.on("request", (request) => {
      if (new URL(request.url()).pathname.endsWith("/api/v1/members/building-options")) {
        buildingOptionRequestCount += 1;
      }
    });
    await ownerPage.goto("/#/pages/profile/members/index");
    await expect(ownerPage.getByText("成员与权限", { exact: true }).first()).toBeVisible();
    expect(buildingOptionRequestCount).toBe(0);
    const managerRow = ownerPage.locator(".record-row--member", { hasText: "锦云府经理" });
    await managerRow.getByText("管理", { exact: true }).click();
    const memberEditor = ownerPage.locator(".member-editor");
    expect(buildingOptionRequestCount).toBe(0);
    await selectPickerOption(
      ownerPage,
      memberEditor.locator(".app-select", { hasText: "成员角色" }).locator("uni-picker"),
      finalRoleName,
    );
    const buildingOptionsResponse = ownerPage.waitForResponse((response) => {
      const url = new URL(response.url());
      return (
        url.pathname.endsWith("/api/v1/members/building-options") &&
        Boolean(url.searchParams.get("membership_id")) &&
        response.request().method() === "GET"
      );
    });
    await selectPickerOption(
      ownerPage,
      memberEditor.locator(".app-select", { hasText: "数据范围" }).locator("uni-picker"),
      "指定楼栋",
    );
    expect((await buildingOptionsResponse).status()).toBe(200);
    expect(buildingOptionRequestCount).toBe(1);
    const buildingSelector = memberEditor.getByTestId("member-building-selector");
    const firstBuilding = buildingSelector.locator(".building-option", { hasText: "1号楼" });
    await expect(firstBuilding).toBeVisible();
    await firstBuilding.click();
    await expect(firstBuilding).toContainText("已选择");
    await fillField(memberEditor, "调整原因", "仅负责锦云府 1号楼");
    await prepareEvidence(ownerPage);
    await ownerPage.screenshot({
      path: `${evidenceDir}/03-member-building-scope-mobile-390.png`,
      fullPage: true,
    });
    await saveMemberEditor(ownerPage);
    await expectLoginRequired(manager.page);

    const reopenedOptionsResponse = ownerPage.waitForResponse((response) => {
      const url = new URL(response.url());
      return (
        url.pathname.endsWith("/api/v1/members/building-options") &&
        url.searchParams.get("selected_only") !== "true" &&
        response.request().method() === "GET"
      );
    });
    await managerRow.getByText("管理", { exact: true }).click();
    const reopenedSelector = ownerPage.getByTestId("member-building-selector");
    await expect(reopenedSelector).toBeVisible();
    expect((await reopenedOptionsResponse).status()).toBe(200);
    const selectedOnlyResponse = ownerPage.waitForResponse((response) => {
      const url = new URL(response.url());
      return (
        url.pathname.endsWith("/api/v1/members/building-options") &&
        url.searchParams.get("selected_only") === "true" &&
        response.request().method() === "GET"
      );
    });
    await reopenedSelector.getByText("只看已选", { exact: true }).click();
    expect((await selectedOnlyResponse).status()).toBe(200);
    const selectedBuilding = reopenedSelector.locator(".building-option", {
      hasText: "1号楼",
    });
    await expect(selectedBuilding).toContainText("已选择");
    await expect(selectedBuilding).toHaveAttribute("aria-pressed", "true");
    for (const viewport of [
      { width: 320, height: 740 },
      { width: 390, height: 844 },
      { width: 844, height: 390 },
      { width: 1440, height: 900 },
    ]) {
      await ownerPage.setViewportSize(viewport);
      const overflow = await ownerPage.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(overflow).toBeLessThanOrEqual(1);
      const sizes = await reopenedSelector
        .locator("uni-button, uni-input.app-field__control")
        .evaluateAll((nodes) =>
          nodes.map((node) => {
            const rect = node.getBoundingClientRect();
            return { width: rect.width, height: rect.height };
          }),
        );
      expect(sizes.length).toBeGreaterThan(0);
      for (const size of sizes) {
        expect(size.width).toBeGreaterThanOrEqual(44);
        expect(size.height).toBeGreaterThanOrEqual(44);
      }
    }
    await ownerPage.setViewportSize({ width: 390, height: 844 });
    await memberEditor
      .locator("uni-button.app-button--secondary", { hasText: "取消" })
      .click();

    await loginAs(manager.page, "小区经理");
    await ownerPage.goto("/#/pages/profile/roles/index");
    const referencedRole = ownerPage.locator(".role-row", { hasText: finalRoleName });
    await expect(referencedRole).toContainText("使用中");
    await referencedRole.getByText("编辑", { exact: true }).click();
    editor = ownerPage.locator(".role-editor");
    await editor.locator(".permission-toggle").click();
    await editor.locator(".permission-row", { hasText: "统计查看" }).click();
    await fillField(editor, "变更原因", "增加只读统计职责");
    const referencedUpdate = ownerPage.waitForResponse(
      (response) =>
        response.url().includes("/api/v1/roles/") &&
        response.request().method() === "POST" &&
        response.request().headers()["x-http-method-override"] === "PATCH",
    );
    await editor.getByText("保存角色", { exact: true }).click();
    expect((await referencedUpdate).status()).toBe(200);
    await expectLoginRequired(manager.page);

    await loginAs(manager.page, "小区经理");
    await manager.page.goto("/#/pages/building/index");
    await expect(manager.page.locator("uni-button.building-row", { hasText: "1号楼" })).toBeVisible();
    await expect(manager.page.locator("uni-button.building-row", { hasText: "2号楼" })).toHaveCount(0);
  } finally {
    await manager.context.close();
  }

  await ownerPage.goto("/#/pages/profile/roles/index");
  for (const viewport of [
    { width: 320, height: 740, file: "06-role-list-small-mobile-320.png" },
    { width: 844, height: 390, file: "07-role-list-landscape-844x390.png" },
    { width: 1440, height: 900, file: "08-role-list-desktop-1440.png" },
  ]) {
    await ownerPage.setViewportSize(viewport);
    const overflow = await ownerPage.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(1);
    await prepareEvidence(ownerPage);
    await ownerPage.screenshot({ path: `${evidenceDir}/${viewport.file}`, fullPage: true });
  }
});

test("基础版入口与角色接口均显示服务端权益拒绝", async ({ page }) => {
  await loginAs(page, "负责人（基础版）", "安和家园（基础版演示）");
  await page.goto("/#/pages/profile/index");
  await page.getByTestId("profile-action-permissions").click();
  await expect(page.getByText("权限说明", { exact: true }).first()).toBeVisible();
  await expect(page.getByTestId("permission-manage-roles")).toHaveCount(0);
  await expect(page.locator(".permission-row__state", { hasText: "套餐未开通" }).first())
    .toBeVisible();

  const responsePromise = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/v1/roles") && response.request().method() === "GET",
  );
  await page.goto("/#/pages/profile/roles/index");
  const response = await responsePromise;
  expect(response.status()).toBe(403);
  expect(((await response.json()) as { error: { code: string } }).error.code)
    .toBe("ENTITLEMENT_REQUIRED");
  await expect(page.locator(".app-state__title")).toHaveText("专业版未包含");
  await prepareEvidence(page);
  await page.screenshot({
    path: `${evidenceDir}/04-basic-entitlement-mobile-390.png`,
    fullPage: true,
  });
});

test("SELF 忽略客户端 room ID，旧会话失效且重登后仍仅可见本人户号", async ({
  page: ownerPage,
  browser,
}) => {
  test.setTimeout(120_000);
  const resident = await createBrowserPage(browser);
  try {
    await loginAs(resident.page, "101 室业主");
    await resident.page.goto("/#/pages/building/index");
    await expect(resident.page.getByTestId("resident-house-list")).toContainText(
      "1号楼 1单元 1-101",
    );
    await expect(resident.page.getByTestId("resident-house-list")).not.toContainText("1-102");

    await loginAs(ownerPage, "负责人（专业版）");
    const responsePromise = ownerPage.waitForResponse(
      (response) =>
        new URL(response.url()).pathname.endsWith("/api/v1/members") &&
        response.request().method() === "GET",
    );
    await ownerPage.goto("/#/pages/profile/members/index");
    const response = await responsePromise;
    const payload = (await response.json()) as MemberPagePayload;
    const member = payload.data.items.find((item) => item.display_name === "101室业主");
    expect(member).toBeDefined();
    const headers = await runtimeApiHeaders(response);

    const attack = await ownerPage.request.post(
      `${apiBaseUrl}/members/${member?.membership_id}`,
      {
        headers: {
          ...headers,
          "Content-Type": "application/json",
          "Idempotency-Key": crypto.randomUUID(),
          "X-HTTP-Method-Override": "PATCH",
        },
        data: {
          version: member?.version,
          role_code: "RESIDENT",
          data_scope_type: "SELF",
          community_ids: [],
          building_ids: [],
          room_ids: [manifest.rooms["jinyun-b1-u1-f1-102"]],
          status: "active",
          reason: "验证客户端户号不能扩大本人范围",
        },
      },
    );
    expect(attack.status()).toBe(200);
    const attackPayload = (await attack.json()) as {
      data: { data_scope_type: string; community_ids: string[]; building_ids: string[] };
    };
    expect(attackPayload.data.data_scope_type).toBe("SELF");
    expect(attackPayload.data.community_ids).toEqual([]);
    expect(attackPayload.data.building_ids).toEqual([]);

    const residentRow = ownerPage.locator(".record-row--member", { hasText: "101室业主" });
    await residentRow.getByText("管理", { exact: true }).click();
    await expect(ownerPage.getByText("本人资产由服务端识别", { exact: true })).toBeVisible();
    await prepareEvidence(ownerPage);
    await ownerPage.screenshot({
      path: `${evidenceDir}/05-self-scope-mobile-390.png`,
      fullPage: true,
    });

    await expectLoginRequired(resident.page);
    await loginAs(resident.page, "101 室业主");
    await resident.page.goto(
      `/#/pages/building-extra/room/index?room_id=${encodeURIComponent(
        manifest.rooms["jinyun-b1-u1-f1-102"],
      )}`,
    );
    await expect(resident.page.getByText("当前小区中不存在该户号", { exact: true }))
      .toBeVisible();
  } finally {
    await resident.context.close();
  }
});
