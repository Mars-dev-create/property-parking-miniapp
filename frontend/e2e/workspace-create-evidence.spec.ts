import { expect, test } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const evidenceDirectory = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/PHASE-1I-D/ui",
);

const uuidPattern =
  /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

function evidencePath(fileName: string): string {
  fs.mkdirSync(evidenceDirectory, { recursive: true });
  return path.join(evidenceDirectory, fileName);
}

test.describe("Phase 1I-D 创建物业 UI 验收", () => {
  test.use({
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 1,
    isMobile: true,
    hasTouch: true,
  });

  test("展示错误、阻止重复提交并使用服务端作用域进入楼栋模块", async ({
    page,
  }) => {
    let createRequestCount = 0;
    const capturedRequests: Array<{
      body: unknown;
      idempotencyKey: string;
    }> = [];

    await page.route("http://127.0.0.1:8000/api/v1/tenants", async (route) => {
      createRequestCount += 1;
      const request = route.request();
      capturedRequests.push({
        body: request.postDataJSON(),
        idempotencyKey: request.headers()["idempotency-key"] ?? "",
      });

      await new Promise((resolve) => setTimeout(resolve, 250));
      if (createRequestCount === 1) {
        await route.fulfill({
          status: 409,
          contentType: "application/json",
          body: JSON.stringify({
            error: {
              code: "STATE_CONFLICT",
              message: "该账号已经创建过物业工作空间",
              request_id: "evidence-create-conflict",
              details: {},
            },
          }),
        });
        return;
      }

      await route.fulfill({
        status: 201,
        contentType: "application/json",
        body: JSON.stringify({
          data: {
            tenant_id: "11111111-1111-4111-8111-111111111111",
            community_id: "22222222-2222-4222-8222-222222222222",
            group_id: "33333333-3333-4333-8333-333333333333",
            membership_id: "44444444-4444-4444-8444-444444444444",
            subscription_id: "55555555-5555-4555-8555-555555555555",
            trial_plan_code: "TRIAL",
            trial_starts_at: "2026-08-06T00:00:00Z",
            trial_ends_at: "2026-09-05T00:00:00Z",
            idempotency_replayed: false,
          },
          meta: { request_id: "evidence-create-success" },
        }),
      });
    });

    await page.goto("/#/pages/auth/login/index");
    await page.getByText("进入功能预览", { exact: true }).click();
    await expect(page.getByTestId("community-workbench")).toBeVisible();
    await page.evaluate(() => {
      window.location.hash = "#/pages/onboarding/index";
    });

    await expect(page.getByText("创建物业组织", { exact: true })).toBeVisible();
    const inputs = page.getByRole("textbox");
    await inputs.nth(0).fill("  晨光   物业  ");
    await inputs.nth(1).fill(" 晨光花园一期 ");
    await page.screenshot({
      path: evidencePath("01-create-workspace-form-mobile.png"),
      fullPage: true,
      animations: "disabled",
    });

    const createButton = page.getByText("创建工作空间", { exact: true });
    await createButton.click();
    const submittingButton = page.getByText("创建中…", { exact: true });
    await expect(submittingButton).toBeVisible();
    await expect(page.locator("uni-button.primary-button")).toHaveAttribute(
      "disabled",
      "true",
    );
    await expect.poll(() => createRequestCount).toBe(1);
    await submittingButton.click({ force: true });
    await page.waitForTimeout(50);
    expect(createRequestCount).toBe(1);
    await expect(
      page
        .locator(".form-error")
        .getByText("该账号已经创建过物业工作空间", { exact: true }),
    ).toBeVisible();
    await page.screenshot({
      path: evidencePath("02-create-workspace-api-error-mobile.png"),
      fullPage: true,
      animations: "disabled",
    });

    expect(capturedRequests[0]?.body).toEqual({
      tenant_name: "晨光 物业",
      community_name: "晨光花园一期",
    });
    expect(capturedRequests[0]?.idempotencyKey).toMatch(uuidPattern);

    await page.getByText("创建工作空间", { exact: true }).click();
    await expect(page.getByTestId("community-workbench")).toBeVisible();
    await expect(
      page
        .getByTestId("community-workbench")
        .getByText("晨光花园一期", { exact: true })
        .first(),
    ).toBeVisible();
    await page.screenshot({
      path: evidencePath("03-create-workspace-success-mobile.png"),
      fullPage: true,
      animations: "disabled",
    });

    expect(createRequestCount).toBe(2);
    expect(capturedRequests[1]?.body).toEqual(capturedRequests[0]?.body);
    expect(capturedRequests[1]?.idempotencyKey).toMatch(uuidPattern);
    expect(capturedRequests[1]?.idempotencyKey).not.toBe(
      capturedRequests[0]?.idempotencyKey,
    );
  });
});
