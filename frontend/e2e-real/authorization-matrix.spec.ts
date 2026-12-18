import { expect, test, type Locator, type Page } from "@playwright/test";

const apiPrefix = "http://127.0.0.1:8000/api/v1";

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

async function loginAs(page: Page, persona: string, community: string) {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("本地开发会话", { exact: true })).toBeVisible();
  if (persona !== "负责人（专业版）") {
    await selectPickerOption(page, page.locator(".development-login uni-picker"), persona);
  }
  await agreeToPolicies(page);
  await page.getByText("以该身份登录", { exact: true }).click();
  await expect(page.getByText("选择当前工作小区", { exact: true })).toBeVisible();
  await page.locator(".scope-row", { hasText: community }).click();
  await expect(
    page.getByText(persona === "101 室业主" ? "我的房屋" : "楼栋管理", { exact: true }).first(),
  ).toBeVisible();
}

async function authenticatedHeaders(page: Page): Promise<Record<string, string>> {
  const request = await page.waitForRequest(
    (candidate) =>
      candidate.url().startsWith(apiPrefix) &&
      typeof candidate.headers()["authorization"] === "string",
  );
  const authorization = request.headers()["authorization"];
  expect(authorization).toBeTruthy();
  return { Authorization: authorization };
}

const personaCases = [
    {
      persona: "负责人（专业版）",
      community: "锦云府（演示）",
      rolesStatus: 200,
      auditStatus: 200,
      buildingStatus: 200,
    },
    {
      persona: "会计",
      community: "锦云府（演示）",
      rolesStatus: 403,
      auditStatus: 403,
      buildingStatus: 200,
    },
    {
      persona: "水电工",
      community: "锦云府（演示）",
      rolesStatus: 403,
      auditStatus: 403,
      buildingStatus: 200,
    },
    {
      persona: "保洁/保安",
      community: "锦云府（演示）",
      rolesStatus: 403,
      auditStatus: 403,
      buildingStatus: 200,
    },
    {
      persona: "101 室业主",
      community: "锦云府（演示）",
      rolesStatus: 403,
      auditStatus: 403,
      buildingStatus: 200,
    },
    {
      persona: "负责人（基础版）",
      community: "安和家园（基础版演示）",
      rolesStatus: 403,
      rolesCode: "ENTITLEMENT_REQUIRED",
      auditStatus: 200,
      buildingStatus: 200,
    },
  ] as const;

for (const scenario of personaCases) {
  test(`${scenario.persona}在真实 H5 会话中服从服务端联合门禁`, async ({ browser }) => {
    test.setTimeout(90_000);
    const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
    try {
      const page = await context.newPage();
      await loginAs(page, scenario.persona, scenario.community);
      const headersPromise = authenticatedHeaders(page);
      await page.reload();
      const headers = await headersPromise;

      const roles = await page.request.get(`${apiPrefix}/roles`, { headers });
      expect(roles.status(), `${scenario.persona} roles`).toBe(scenario.rolesStatus);
      if ("rolesCode" in scenario) {
        expect((await roles.json()).error.code).toBe(scenario.rolesCode);
      } else if (scenario.rolesStatus === 403) {
        expect((await roles.json()).error.code).toBe("PERMISSION_DENIED");
      }

      const audit = await page.request.get(`${apiPrefix}/audit-logs?page_size=10`, { headers });
      expect(audit.status(), `${scenario.persona} audit`).toBe(scenario.auditStatus);
      if (scenario.auditStatus === 403) {
        const error = (await audit.json()).error;
        expect(error.code).toBe("PERMISSION_DENIED");
        expect(error.details.authorization_stage).toBe("permission");
        expect(error.details.permission_code).toBe("member.manage");
      }

      const buildings = await page.request.get(`${apiPrefix}/buildings`, { headers });
      expect(buildings.status(), `${scenario.persona} buildings`).toBe(scenario.buildingStatus);
    } finally {
      await context.close();
    }
  });
}
