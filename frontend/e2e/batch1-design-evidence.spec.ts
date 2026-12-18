import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const evidenceDirectory = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/PHASE-1K-C/ui",
);

function evidencePath(fileName: string): string {
  fs.mkdirSync(evidenceDirectory, { recursive: true });
  return path.join(evidenceDirectory, fileName);
}

async function saveEvidence(
  page: Page,
  fileName: string,
  options: { fullPage?: boolean } = {},
) {
  await page.screenshot({
    path: evidencePath(fileName),
    fullPage: options.fullPage ?? true,
    animations: "disabled",
  });
}

async function enableDevelopmentPreview(page: Page) {
  await page.goto("/#/pages/auth/login/index");
  await page.getByText("进入功能预览", { exact: true }).click();
  await expect(page.getByTestId("community-workbench")).toBeVisible();
}

type ScopeResponseMode = "success" | "empty" | "error" | "permission";

async function prepareAuthenticatedScopePage(
  page: Page,
  getMode: () => ScopeResponseMode,
) {
  const refreshExpiresAt = Date.now() + 86_400_000;
  await page.addInitScript(
    ({ expiresAt }) => {
      localStorage.setItem(
        "property-auth-refresh-v1",
        JSON.stringify({
          type: "object",
          data: {
            refreshToken: "refresh-token-for-batch-one-evidence-000001",
            refreshExpiresAt: expiresAt,
          },
        }),
      );
    },
    { expiresAt: refreshExpiresAt },
  );

  await page.route(
    "http://127.0.0.1:8000/api/v1/auth/refresh",
    async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: {
            access_token: "batch-one-access-token",
            refresh_token: "refresh-token-for-batch-one-evidence-000002",
            expires_at: new Date(Date.now() + 3_600_000).toISOString(),
            refresh_expires_at: new Date(Date.now() + 86_400_000).toISOString(),
            session: {
              session_id: "11111111-1111-4111-8111-111111111111",
              user_id: "22222222-2222-4222-8222-222222222222",
              tenant_id: null,
              community_id: null,
              role_codes: ["ADMIN"],
              permissions: ["community.read"],
              expires_at: new Date(Date.now() + 3_600_000).toISOString(),
            },
          },
          meta: { request_id: "batch-one-refresh" },
        }),
      });
    },
  );

  await page.route(
    "http://127.0.0.1:8000/api/v1/auth/session/scopes",
    async (route) => {
      const mode = getMode();
      if (mode === "error" || mode === "permission") {
        const permissionDenied = mode === "permission";
        await route.fulfill({
          status: permissionDenied ? 403 : 503,
          contentType: "application/json",
          body: JSON.stringify({
            error: {
              code: permissionDenied ? "FORBIDDEN" : "SERVICE_UNAVAILABLE",
              message: permissionDenied
                ? "当前角色没有查看小区列表的权限"
                : "小区服务暂时不可用，请稍后重试",
              request_id: `batch-one-scope-${mode}`,
              details: {},
            },
          }),
        });
        return;
      }

      await new Promise((resolve) => setTimeout(resolve, 500));
      const scopes =
        mode === "empty"
          ? []
          : [
              {
                tenant_id: "33333333-3333-4333-8333-333333333333",
                tenant_name: "晨光物业",
                community_id: "44444444-4444-4444-8444-444444444444",
                community_name: "晨光花园一期",
                role_codes: ["管理员"],
                permissions: Array.from({ length: 14 }, (_, index) =>
                  `permission.${index + 1}`,
                ),
              },
              {
                tenant_id: "33333333-3333-4333-8333-333333333333",
                tenant_name: "晨光物业",
                community_id: "55555555-5555-4555-8555-555555555555",
                community_name: "晨光花园二期",
                role_codes: ["财务", "只读成员"],
                permissions: Array.from({ length: 6 }, (_, index) =>
                  `permission.${index + 1}`,
                ),
              },
            ];
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: scopes,
          meta: { request_id: `batch-one-scope-${mode}` },
        }),
      });
    },
  );

  // 小区选择页会顺带读取资料和小区档案；未拦截时会打到真实后端拿 401，
  // 触发自动刷新失败并清掉登录态，页面就被重定向回登录页。
  await page.route("http://127.0.0.1:8000/api/v1/profile", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        data: {
          id: "22222222-2222-4222-8222-222222222222",
          display_name: "晨光管理员",
          default_scope: null,
        },
        meta: { request_id: "batch-one-profile" },
      }),
    });
  });

  await page.route("http://127.0.0.1:8000/api/v1/communities", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        data: { items: [] },
        meta: { request_id: "batch-one-communities" },
      }),
    });
  });
}

test.describe("Phase 1K-C 批次一设计系统 UI 验收", () => {
  test("登录页在桌面、普通手机、小屏手机和横屏首屏展示不可用状态", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 1000 });
    await page.goto("/#/pages/auth/login/index");
    await expect(page.getByText("物业管理助手", { exact: true })).toBeVisible();
    await expect(page.getByText("微信登录暂不可用", { exact: true })).toBeVisible();
    await expect(page.locator("uni-button.wechat-action")).toHaveAttribute(
      "disabled",
      "true",
    );
    await expect(page.getByText("进入功能预览", { exact: true })).toBeVisible();
    await saveEvidence(page, "01-login-unavailable-desktop-1440.png", {
      fullPage: false,
    });

    await page.setViewportSize({ width: 390, height: 844 });
    await saveEvidence(page, "02-login-unavailable-mobile-390.png", {
      fullPage: false,
    });

    await page.setViewportSize({ width: 320, height: 720 });
    await saveEvidence(page, "03-login-unavailable-small-mobile-320.png", {
      fullPage: false,
    });

    await page.setViewportSize({ width: 844, height: 390 });
    await saveEvidence(page, "04-login-unavailable-landscape-844x390.png", {
      fullPage: true,
    });
  });

  test("初始化创建、加入和接口错误状态可交互", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.route("http://127.0.0.1:8000/api/v1/tenants", async (route) => {
      await route.fulfill({
        status: 409,
        contentType: "application/json",
        body: JSON.stringify({
          error: {
            code: "STATE_CONFLICT",
            message: "该账号已经创建过物业工作空间",
            request_id: "batch-one-create-conflict",
            details: {},
          },
        }),
      });
    });

    await enableDevelopmentPreview(page);
    await page.evaluate(() => {
      window.location.hash = "#/pages/onboarding/index";
    });
    await expect(
      page.getByText("建立你的物业工作空间", { exact: true }),
    ).toBeVisible();
    await saveEvidence(page, "05-onboarding-create-mobile-390.png");

    await page.getByText("加入物业", { exact: true }).click();
    await expect(page.getByText("加入已有物业", { exact: true })).toBeVisible();
    await saveEvidence(page, "06-onboarding-join-mobile-390.png");

    await page.getByText("创建物业", { exact: true }).click();
    const inputs = page.getByRole("textbox");
    await inputs.nth(0).fill("晨光物业");
    await inputs.nth(1).fill("晨光花园一期");
    await page.getByText("创建工作空间", { exact: true }).click();
    await expect(page.getByText("创建失败", { exact: true })).toBeVisible();
    await saveEvidence(page, "07-onboarding-error-mobile-390.png");
  });

  test("小区选择覆盖加载、默认、空、错误和无权限状态", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    let mode: ScopeResponseMode = "success";
    await prepareAuthenticatedScopePage(page, () => mode);

    await page.goto("/#/pages/onboarding/scopes/index");
    await expect(page.getByText("正在加载可用小区", { exact: true })).toBeVisible();
    await saveEvidence(page, "08-scope-loading-mobile-390.png");
    await expect(page.getByText("晨光花园一期", { exact: true })).toBeVisible();
    await saveEvidence(page, "09-scope-default-mobile-390.png");

    mode = "empty";
    await page.reload();
    await expect(page.getByText("暂无可用小区", { exact: true })).toBeVisible();
    await saveEvidence(page, "10-scope-empty-mobile-390.png");

    mode = "error";
    await page.reload();
    await expect(page.getByText("暂时无法加载小区", { exact: true })).toBeVisible();
    await saveEvidence(page, "11-scope-error-mobile-390.png");

    mode = "permission";
    await page.reload();
    await expect(page.getByText("无权访问小区列表", { exact: true })).toBeVisible();
    await saveEvidence(page, "12-scope-no-permission-mobile-390.png");
  });
});
