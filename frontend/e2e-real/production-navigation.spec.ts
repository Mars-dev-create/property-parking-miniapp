import { expect, test, type Locator, type Page } from "@playwright/test";

type PersonaCase = {
  persona: string;
  community: string;
  resident?: boolean;
};

const allProfileActionIds = [
  "account",
  "vip",
  "notifications",
  "groups",
  "members",
  "buildings",
  "parking",
  "shops",
  "statistics",
  "settings",
  "permissions",
  "privacy",
] as const;

const directProfileActionRoutes: Readonly<Record<string, string>> = {
  account: "/pages/profile/account/index",
  vip: "/pages/profile/subscription/index",
  notifications: "/pages/profile/notifications/index",
  groups: "/pages/profile/groups/index",
  settings: "/pages/profile/settings/index",
  permissions: "/pages/profile/permissions/index",
  privacy: "/pages/auth/privacy/index",
};

const businessProfileActionRoutes: Readonly<Record<string, string>> = {
  buildings: "/pages/building/index",
  parking: "/pages/parking/index",
  shops: "/pages/shop/index",
  statistics: "/pages/statistics/index",
};

const personaCases: readonly PersonaCase[] = [
  {
    persona: "负责人（专业版）",
    community: "锦云府（演示）",
  },
  {
    persona: "总经理（专业版）",
    community: "锦云府（演示）",
  },
  {
    persona: "小区经理",
    community: "锦云府（演示）",
  },
  {
    persona: "楼栋文员",
    community: "锦云府（演示）",
  },
  {
    persona: "会计",
    community: "锦云府（演示）",
  },
  {
    persona: "水电工",
    community: "锦云府（演示）",
  },
  {
    persona: "保洁/保安",
    community: "锦云府（演示）",
  },
  {
    persona: "101 室业主",
    community: "锦云府（演示）",
    resident: true,
  },
  {
    persona: "负责人（基础版）",
    community: "安和家园（基础版演示）",
  },
] as const;

async function selectPickerOption(page: Page, picker: Locator, optionLabel: string) {
  const originalViewport = page.viewportSize() ?? { width: 390, height: 844 };
  await page.setViewportSize({ width: 844, height: Math.max(originalViewport.height, 600) });
  await picker.click();
  await page
    .locator(".uni-picker-container:visible .uni-picker-select .uni-picker-item")
    .filter({ hasText: new RegExp(`^${optionLabel.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}$`) })
    .click();
  await page.locator(".uni-picker-container:visible").waitFor({ state: "hidden" });
  await page.setViewportSize(originalViewport);
}

async function loginAs(page: Page, scenario: PersonaCase) {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("本地开发会话", { exact: true })).toBeVisible();
  if (scenario.persona !== "负责人（专业版）") {
    await selectPickerOption(page, page.locator(".development-login uni-picker"), scenario.persona);
  }
  await page.locator("uni-checkbox .uni-checkbox-input").click();
  await page.getByText("以该身份登录", { exact: true }).click();
  await expect(page.getByText("选择当前工作小区", { exact: true })).toBeVisible();
  await page.locator(".scope-row", { hasText: scenario.community }).click();
  if (scenario.resident) {
    await expect(page.getByTestId("resident-house-summary")).toBeVisible();
  } else {
    await expect(page.getByText("楼栋管理", { exact: true }).first()).toBeVisible();
  }
}

async function assertNoTerminalPageFailure(page: Page) {
  await expect(page.locator(".app-state--loading")).toHaveCount(0, { timeout: 15_000 });
  await expect(page.locator(".app-state--error")).toHaveCount(0);
  await expect(page.locator(".app-state--no-permission")).toHaveCount(0);
}

async function openAndCheck(page: Page, locator: Locator, route: string) {
  await locator.click();
  await expect(page).toHaveURL(new RegExp(`#${route.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}`));
  await assertNoTerminalPageFailure(page);
}

test.describe.configure({ mode: "serial" });

for (const scenario of personaCases) {
  test(`${scenario.persona}看到固定我的入口且状态跳转没有死链`, async ({ browser }) => {
    test.setTimeout(120_000);
    const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
    const page = await context.newPage();
    try {
      await loginAs(page, scenario);

      for (const label of ["楼栋", "商铺", "车位", "统计", "我的"]) {
        await expect(page.locator("uni-tabbar").getByText(label, { exact: true })).toBeVisible();
      }
      for (const label of ["首页", "房产", "概览", "房屋", "工作台", "数据"]) {
        await expect(page.locator("uni-tabbar").getByText(label, { exact: true })).toHaveCount(0);
      }

      await page.goto("/#/pages/profile/index");
      await assertNoTerminalPageFailure(page);
      for (const id of allProfileActionIds) {
        await expect(page.getByTestId(`profile-action-${id}`)).toHaveCount(1);
      }

      await openAndCheck(
        page,
        page.getByTestId("profile-scope-selector"),
        "/pages/onboarding/scopes/index",
      );

      for (const [id, route] of Object.entries(directProfileActionRoutes)) {
        await page.goto("/#/pages/profile/index");
        const action = page.getByTestId(`profile-action-${id}`);
        await expect(action).toBeVisible();
        await openAndCheck(page, action, route);
      }

      for (const [id, availableRoute] of Object.entries(businessProfileActionRoutes)) {
        await page.goto("/#/pages/profile/index");
        const action = page.getByTestId(`profile-action-${id}`);
        await expect(action).toBeVisible();
        await expect(action).not.toContainText("待同步", { timeout: 15_000 });
        const text = await action.innerText();
        const expectedRoute = text.includes("无权限")
          ? "/pages/profile/permissions/index"
          : text.includes("开通VIP")
            ? "/pages/profile/subscription/index"
            : availableRoute;
        await openAndCheck(page, action, expectedRoute);
      }
    } finally {
      await context.close();
    }
  });
}

test("关键视口、键盘焦点、reduced-motion、大字体与触控目标通过预检", async ({ page }) => {
  test.setTimeout(90_000);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await loginAs(page, personaCases[0]);

  for (const viewport of [
    { width: 320, height: 740 },
    { width: 375, height: 812 },
    { width: 390, height: 844 },
    { width: 768, height: 1024 },
    { width: 844, height: 390 },
    { width: 1440, height: 900 },
  ]) {
    await page.setViewportSize(viewport);
    await page.goto("/#/pages/building/index");
    await expect(page.getByText("楼栋管理", { exact: true }).first()).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow, `${viewport.width}x${viewport.height} horizontal overflow`).toBeLessThanOrEqual(1);

    const undersized = await page.locator("uni-button:visible").evaluateAll((elements) =>
      elements
        .map((element) => {
          const rect = element.getBoundingClientRect();
          return { text: element.textContent?.trim() ?? "", width: rect.width, height: rect.height };
        })
        .filter((item) => item.width < 44 || item.height < 44),
    );
    expect(undersized, `${viewport.width}x${viewport.height} undersized controls`).toEqual([]);
  }

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#/pages/profile/index");
  const focusTarget = page.locator('[data-testid="profile-action-account"]');
  await focusTarget.evaluate((element) => {
    element.setAttribute("tabindex", "0");
    (element as HTMLElement).focus();
  });
  const focusStyle = await focusTarget.evaluate((element) => {
    const style = getComputedStyle(element);
    return {
      focused: document.activeElement === element,
      shadow: style.boxShadow,
      outline: style.outlineStyle,
    };
  });
  expect(focusStyle.focused).toBe(true);
  expect(focusStyle.shadow !== "none" || focusStyle.outline !== "none").toBe(true);

  await page.evaluate(() => {
    document.body.style.zoom = "1.25";
  });
  const largeTextOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(largeTextOverflow).toBeLessThanOrEqual(1);
});
