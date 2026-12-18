import { expect, test, type Browser, type Locator, type Page, type Response } from "@playwright/test";

import manifestData from "../../backend/.data/h5-demo-manifest.json";

type GroupOverviewPayload = {
  data: {
    groups: Array<{
      group_id: string;
      name: string;
      version: number;
      default_role_code: string;
      invite_expires_in_hours: number;
      invite_max_uses: number;
    }>;
  };
};

type H5DemoManifest = {
  buildings: Record<string, { id: string; name: string }>;
  shops: Record<string, { id: string; shop_no: string }>;
};

const manifest = manifestData as H5DemoManifest;
const apiBaseUrl = "http://127.0.0.1:8000/api/v1";

async function selectPickerOption(page: Page, picker: Locator, optionLabel: string) {
  const originalViewport = page.viewportSize() ?? { width: 390, height: 844 };
  await page.setViewportSize({ width: 844, height: Math.max(originalViewport.height, 600) });
  await picker.click();
  await page
    .locator(".uni-picker-container:visible .uni-picker-select .uni-picker-item")
    .filter({ hasText: optionLabel })
    .click();
  await page.locator(".uni-picker-container:visible").waitFor({ state: "hidden" });
  await page.setViewportSize(originalViewport);
}

async function loginAs(page: Page, persona: string, community?: string) {
  await page.goto("/#/pages/auth/login/index");
  if (persona !== "负责人（专业版）") {
    await selectPickerOption(page, page.locator(".development-login uni-picker"), persona);
  }
  await page.locator("uni-checkbox .uni-checkbox-input").click();
  await page.getByText("以该身份登录", { exact: true }).click();
  if (community) {
    await expect(page.getByText("选择当前工作小区", { exact: true })).toBeVisible();
    await page.locator(".scope-row", { hasText: community }).click();
    await expect(page.getByText("楼栋管理", { exact: true }).first()).toBeVisible();
  }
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

async function openGroups(page: Page) {
  const responsePromise = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/v1/profile/groups") &&
      response.request().method() === "GET",
  );
  if (page.url().includes("/#/pages/profile/groups/index")) {
    await page.reload();
  } else {
    await page.goto("/#/pages/profile/groups/index");
  }
  const response = await responsePromise;
  await expect(page.getByText("我的群组", { exact: true }).first()).toBeVisible();
  return response;
}

async function createParkingLedger(page: Page, headers: Record<string, string>) {
  const name = `TEAM 车库 ${Date.now()}`;
  const previewPayload = {
    ledger_name: name,
    generation_mode: "rules",
    rules: {
      defaults: {
        space_type: "normal",
        charging_enabled: false,
        mechanical_level: null,
      },
      segments: [
        {
          floor_label: "B1",
          zone_name: "TEAM 区",
          count: 1,
          number_prefix: "T-",
          start_number: 1,
          number_width: 3,
        },
      ],
      floor_overrides: [],
      zone_overrides: [],
      intersection_overrides: [],
    },
  };
  const preview = await page.request.post(`${apiBaseUrl}/parking-ledgers/actions/preview`, {
    headers,
    data: previewPayload,
  });
  expect(preview.status()).toBe(200);
  const fingerprint = (await preview.json()).data.fingerprint as string;
  const created = await page.request.post(`${apiBaseUrl}/parking-ledgers`, {
    headers: { ...headers, "Idempotency-Key": crypto.randomUUID() },
    data: { ...previewPayload, preview_fingerprint: fingerprint },
  });
  expect(created.status()).toBe(201);
  const ledger = (await created.json()).data as { ledger_id: string; version: number };
  const activated = await page.request.post(
    `${apiBaseUrl}/parking-ledgers/${ledger.ledger_id}/actions/activate`,
    {
      headers: { ...headers, "Idempotency-Key": crypto.randomUUID() },
      data: { version: ledger.version },
    },
  );
  expect(activated.status()).toBe(200);
  return { id: ledger.ledger_id, name };
}

async function createMemberContext(browser: Browser) {
  return browser.newContext({
    baseURL: "http://127.0.0.1:4174",
    locale: "zh-CN",
    timezoneId: "Asia/Shanghai",
    colorScheme: "light",
    reducedMotion: "reduce",
    viewport: { width: 390, height: 844 },
  });
}

test("群组映射、默认邀请策略与 TEAM_SET 服务端范围形成真实闭环", async ({
  page: ownerPage,
  browser,
}) => {
  test.setTimeout(180_000);
  const groupName = `夜班协作组 ${Date.now()}`;

  await loginAs(ownerPage, "负责人（专业版）", "锦云府（演示）");
  let groupResponse = await openGroups(ownerPage);
  const ownerHeaders = await runtimeApiHeaders(groupResponse);
  const parkingLedger = await createParkingLedger(ownerPage, ownerHeaders);

  await openGroups(ownerPage);
  await ownerPage.getByTestId("group-create-entry").click();
  const createSection = ownerPage.locator(".group-section", {
    has: ownerPage.getByText("创建协作群组", { exact: true }),
  });
  await createSection.locator(".app-field", { hasText: "群组名称" }).locator("input").fill(groupName);
  await createSection.locator(".app-field", { hasText: "创建原因" }).locator("input").fill("建立夜班资产边界");
  const createResponse = ownerPage.waitForResponse(
    (response) =>
      response.url().endsWith("/api/v1/groups") && response.request().method() === "POST",
  );
  await createSection.getByText("创建群组", { exact: true }).click();
  const createdGroupResponse = await createResponse;
  expect(createdGroupResponse.status()).toBe(201);
  const createdGroupId = (
    (await createdGroupResponse.json()) as { data: { group_id: string } }
  ).data.group_id;

  const editor = ownerPage.getByTestId("group-editor");
  await expect(editor).toBeVisible();
  await selectPickerOption(
    ownerPage,
    editor.locator(".app-select", { hasText: "默认有效期" }).locator("uni-picker"),
    "12 小时",
  );
  await selectPickerOption(
    ownerPage,
    editor.locator(".app-select", { hasText: "默认使用次数" }).locator("uni-picker"),
    "5 次",
  );
  const initialAssetResponses = ["building", "shop", "parking_ledger"].map((assetType) =>
    ownerPage.waitForResponse(
      (response) =>
        response.url().includes(`/api/v1/groups/${createdGroupId}/assets?`) &&
        response.url().includes(`asset_type=${assetType}`) &&
        response.request().method() === "GET",
    ),
  );
  await editor.locator("uni-button.advanced-toggle").click();
  await Promise.all(initialAssetResponses);
  await editor
    .getByTestId("group-assets-building")
    .locator(".asset-option", { hasText: "1号楼" })
    .first()
    .click();
  const shopSelector = editor.getByTestId("group-assets-shop");
  await shopSelector.locator(".app-field", { hasText: "搜索商铺" }).locator("input").fill("A101");
  const shopSearchResponse = ownerPage.waitForResponse(
    (response) =>
      response.url().includes(`/api/v1/groups/${createdGroupId}/assets?`) &&
      response.url().includes("asset_type=shop") &&
      response.url().includes("query=A101"),
  );
  await shopSelector.getByText("搜索", { exact: true }).click();
  expect((await shopSearchResponse).status()).toBe(200);
  await shopSelector.locator(".asset-option", { hasText: "A101" }).click();
  const selectedOnlyResponse = ownerPage.waitForResponse(
    (response) =>
      response.url().includes(`/api/v1/groups/${createdGroupId}/assets?`) &&
      response.url().includes("asset_type=shop") &&
      response.url().includes("selected_only=true"),
  );
  await shopSelector.getByText("只看已选", { exact: true }).click();
  expect((await selectedOnlyResponse).status()).toBe(200);
  await expect(shopSelector.locator(".asset-option", { hasText: "A101" })).toBeVisible();
  await editor
    .getByTestId("group-assets-parking_ledger")
    .locator(".asset-option", { hasText: parkingLedger.name })
    .click();
  await editor.locator(".app-field", { hasText: "调整原因" }).locator("input").fill("限定夜班楼栋商铺和车库");
  const updateResponse = ownerPage.waitForResponse(
    (response) =>
      response.url().includes("/api/v1/groups/") &&
      response.request().method() === "POST" &&
      response.request().headers()["x-http-method-override"] === "PATCH",
  );
  await editor.getByText("保存配置", { exact: true }).click();
  await ownerPage.locator(".uni-modal__btn_primary").click();
  expect((await updateResponse).status()).toBe(200);
  await expect(ownerPage.locator(".group-row", { hasText: groupName })).toContainText(
    "1 栋楼 · 1 间商铺 · 1 个车位台账",
  );

  const memberResponsePromise = ownerPage.waitForResponse(
    (response) =>
      new URL(response.url()).pathname.endsWith("/api/v1/members") &&
      response.request().method() === "GET",
  );
  await ownerPage.goto("/#/pages/profile/members/index");
  await memberResponsePromise;
  // 邀请表单已下沉到贴底弹层
  await ownerPage.getByTestId("member-invite-open").click();
  const inviteSection = ownerPage.getByTestId("member-invite-sheet");
  await expect(inviteSection).toBeVisible();
  const groupSelector = inviteSection.locator(".app-search", {
    hasText: "邀请加入群组",
  });
  await groupSelector.locator("input").fill(groupName);
  const groupOptionsResponse = ownerPage.waitForResponse((response) => {
    const url = new URL(response.url());
    return (
      url.pathname.endsWith("/api/v1/members/group-options") &&
      url.searchParams.get("query") === groupName &&
      response.request().method() === "GET"
    );
  });
  await groupSelector.getByText("搜索", { exact: true }).click();
  expect((await groupOptionsResponse).status()).toBe(200);
  const groupOption = groupSelector.locator(".app-search__result", {
    hasText: groupName,
  });
  await expect(groupOption).toBeVisible();
  await groupOption.click();
  await expect(groupOption).toHaveClass(/app-search__result--selected/);
  await expect(inviteSection.locator(".invite-settings-toggle")).toContainText("12 小时 · 5 次");
  const inviteResponse = ownerPage.waitForResponse(
    (response) =>
      response.url().endsWith("/api/v1/invites") && response.request().method() === "POST",
  );
  await inviteSection.getByText("创建邀请码", { exact: true }).click();
  const invitation = (await (await inviteResponse).json()).data as { code: string };
  await expect(ownerPage.locator(".invite-code__value")).toHaveText(invitation.code);

  const memberContext = await createMemberContext(browser);
  const memberPage = await memberContext.newPage();
  try {
    await loginAs(memberPage, "班组成员（待邀请）");
    await expect(memberPage.getByText("建立你的物业工作空间", { exact: true })).toBeVisible();
    await memberPage
      .locator("uni-button.mode-switch__button")
      .filter({ hasText: "加入物业" })
      .click();
    await memberPage.locator(".app-field", { hasText: "6 位邀请码" }).locator("input").fill(invitation.code);
    const acceptResponsePromise = memberPage.waitForResponse(
      (response) =>
        response.url().endsWith("/api/v1/invites/actions/accept") &&
        response.request().method() === "POST",
    );
    await memberPage.locator("uni-button.app-button").filter({ hasText: "加入物业" }).click();
    const acceptResponse = await acceptResponsePromise;
    expect(acceptResponse.status()).toBe(200);
    await expect(memberPage.getByText("楼栋管理", { exact: true }).first()).toBeVisible();

    const scopedBuildingsResponse = memberPage.waitForResponse(
      (response) =>
        new URL(response.url()).pathname.endsWith("/api/v1/buildings") &&
        response.request().method() === "GET",
    );
    await memberPage.goto("/#/pages/building/index");
    const memberHeaders = await runtimeApiHeaders(await scopedBuildingsResponse);

    const buildings = await memberPage.request.get(`${apiBaseUrl}/buildings`, {
      headers: memberHeaders,
    });
    expect(buildings.status()).toBe(200);
    expect(
      (await buildings.json()).data.items.map(
        (item: { building_id: string }) => item.building_id,
      ),
    ).toEqual([manifest.buildings["jinyun-b1"].id]);
    const shops = await memberPage.request.get(`${apiBaseUrl}/shops?page_size=20`, {
      headers: memberHeaders,
    });
    expect(shops.status()).toBe(200);
    expect((await shops.json()).data.items.map((item: { shop_id: string }) => item.shop_id)).toEqual([
      manifest.shops["jinyun-self"].id,
    ]);
    const parking = await memberPage.request.get(`${apiBaseUrl}/parking-ledgers`, {
      headers: memberHeaders,
    });
    expect(parking.status()).toBe(200);
    expect((await parking.json()).data.items.map((item: { ledger_id: string }) => item.ledger_id)).toEqual([
      parkingLedger.id,
    ]);

    expect(
      (
        await memberPage.request.get(
          `${apiBaseUrl}/shops/${manifest.shops["jinyun-leased"].id}`,
          { headers: memberHeaders },
        )
      ).status(),
    ).toBe(404);
    expect(
      (
        await memberPage.request.get(
          `${apiBaseUrl}/buildings/${manifest.buildings["jinyun-b2"].id}`,
          { headers: memberHeaders },
        )
      ).status(),
    ).toBe(404);
    expect((await memberPage.request.get(`${apiBaseUrl}/groups`, { headers: memberHeaders })).status())
      .toBe(403);

    groupResponse = await openGroups(ownerPage);
    const currentOwnerHeaders = await runtimeApiHeaders(groupResponse);
    const managementResponse = await ownerPage.request.get(
      `${apiBaseUrl}/groups?page_size=20`,
      { headers: currentOwnerHeaders },
    );
    expect(managementResponse.status()).toBe(200);
    const groupsPayload = (await managementResponse.json()) as GroupOverviewPayload;
    const group = groupsPayload.data.groups.find((item) => item.name === groupName);
    expect(group).toBeDefined();
    const crossTenant = await ownerPage.request.post(`${apiBaseUrl}/groups/${group?.group_id}`, {
      headers: {
        ...currentOwnerHeaders,
        "Content-Type": "application/json",
        "Idempotency-Key": crypto.randomUUID(),
        "X-HTTP-Method-Override": "PATCH",
      },
      data: {
        expected_version: group?.version,
        name: groupName,
        default_role_code: group?.default_role_code,
        invite_expires_in_hours: group?.invite_expires_in_hours,
        invite_max_uses: group?.invite_max_uses,
        all_community: false,
        building_ids: [manifest.buildings["basic-b1"].id],
        shop_ids: [],
        parking_ledger_ids: [],
        reason: "验证跨租户资产拒绝",
      },
    });
    expect(crossTenant.status()).toBe(400);

    const shrink = await ownerPage.request.post(`${apiBaseUrl}/groups/${group?.group_id}`, {
      headers: {
        ...currentOwnerHeaders,
        "Content-Type": "application/json",
        "Idempotency-Key": crypto.randomUUID(),
        "X-HTTP-Method-Override": "PATCH",
      },
      data: {
        expected_version: group?.version,
        name: groupName,
        default_role_code: group?.default_role_code,
        invite_expires_in_hours: group?.invite_expires_in_hours,
        invite_max_uses: group?.invite_max_uses,
        all_community: false,
        building_ids: [manifest.buildings["jinyun-b1"].id],
        shop_ids: [],
        parking_ledger_ids: [],
        reason: "完成班组阶段后收窄范围",
      },
    });
    expect(shrink.status()).toBe(200);
    expect(
      (
        await ownerPage.request.post(`${apiBaseUrl}/groups/${group?.group_id}`, {
          headers: {
            ...currentOwnerHeaders,
            "Content-Type": "application/json",
            "Idempotency-Key": crypto.randomUUID(),
            "X-HTTP-Method-Override": "PATCH",
          },
          data: {
            expected_version: group?.version,
            name: groupName,
            default_role_code: group?.default_role_code,
            invite_expires_in_hours: group?.invite_expires_in_hours,
            invite_max_uses: group?.invite_max_uses,
            all_community: false,
            building_ids: [manifest.buildings["jinyun-b1"].id],
            shop_ids: [],
            parking_ledger_ids: [],
            reason: "验证旧版本拒绝",
          },
        })
      ).status(),
    ).toBe(409);
    expect((await memberPage.request.get(`${apiBaseUrl}/buildings`, { headers: memberHeaders })).status())
      .toBe(401);
  } finally {
    await memberPage.close({ runBeforeUnload: false });
    await memberContext.close();
  }
});

test("群组页在四档视口无横向溢出且基础版服务端拒绝", async ({ page }) => {
  await loginAs(page, "负责人（专业版）", "锦云府（演示）");
  await openGroups(page);
  for (const viewport of [
    { width: 320, height: 740 },
    { width: 390, height: 844 },
    { width: 844, height: 390 },
    { width: 1440, height: 900 },
  ]) {
    await page.setViewportSize(viewport);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      ),
    ).toBeLessThanOrEqual(1);
    const undersized = await page
      .locator(
        ".app-button, .advanced-toggle, .all-scope-toggle, .asset-option, " +
          ".app-field__control, .app-select__control",
      )
      .evaluateAll(
      (nodes) =>
        nodes
          .filter((node) => {
            const rect = node.getBoundingClientRect();
            const style = getComputedStyle(node);
            return style.display !== "none" && rect.width > 0 && rect.height > 0;
          })
          .filter((node) => {
            const rect = node.getBoundingClientRect();
            return rect.width < 44 || rect.height < 44;
          })
          .map((node) => {
            const rect = node.getBoundingClientRect();
            return {
              tag: node.tagName,
              classes: node.className,
              text: node.textContent?.trim().slice(0, 40) ?? "",
              width: rect.width,
              height: rect.height,
            };
          }),
    );
    expect(undersized).toEqual([]);
  }

  await loginAs(page, "负责人（基础版）", "安和家园（基础版演示）");
  const response = await openGroups(page);
  expect(response.status()).toBe(200);
  await expect(page.getByTestId("group-create-entry")).toContainText("仅物业负责人可创建");
  await page.getByTestId("group-create-entry").click();
  await expect(page.getByText("权限说明", { exact: true }).first()).toBeVisible();

  const headers = await runtimeApiHeaders(response);
  const management = await page.request.get(`${apiBaseUrl}/groups?page_size=20`, { headers });
  expect(management.status()).toBe(403);
  expect(((await management.json()) as { error: { code: string } }).error.code).toBe(
    "ENTITLEMENT_REQUIRED",
  );
});
