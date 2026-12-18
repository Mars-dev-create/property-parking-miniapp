import { expect, test } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const evidenceDirectory = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/PHASE-1J-D/ui",
);

const uuidPattern =
  /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

function evidencePath(fileName: string): string {
  fs.mkdirSync(evidenceDirectory, { recursive: true });
  return path.join(evidenceDirectory, fileName);
}

test.describe("Phase 1J-D 邀请码加入 UI 验收", () => {
  test.use({
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 1,
    isMobile: true,
    hasTouch: true,
  });

  test("展示撤销错误、阻止重复提交并使用服务端小区进入楼栋模块", async ({
    page,
  }) => {
    let acceptRequestCount = 0;
    let scopeRequestCount = 0;
    const capturedRequests: Array<{
      body: unknown;
      idempotencyKey: string;
    }> = [];

    await page.route(
      "http://127.0.0.1:8000/api/v1/invites/actions/accept",
      async (route) => {
        acceptRequestCount += 1;
        const request = route.request();
        capturedRequests.push({
          body: request.postDataJSON(),
          idempotencyKey: request.headers()["idempotency-key"] ?? "",
        });

        await new Promise((resolve) => setTimeout(resolve, 250));
        if (acceptRequestCount === 1) {
          await route.fulfill({
            status: 409,
            contentType: "application/json",
            body: JSON.stringify({
              error: {
                code: "STATE_CONFLICT",
                message: "邀请码已撤销",
                request_id: "evidence-invitation-revoked",
                details: {},
              },
            }),
          });
          return;
        }

        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            data: {
              invitation_id: "11111111-1111-4111-8111-111111111111",
              membership_id: "22222222-2222-4222-8222-222222222222",
              tenant_id: "33333333-3333-4333-8333-333333333333",
              community_id: "44444444-4444-4444-8444-444444444444",
              group_id: "55555555-5555-4555-8555-555555555555",
              role_code: "SECURITY_CLEANER",
              used_count: 1,
              max_uses: 20,
              invitation_status: "active",
              idempotency_replayed: false,
            },
            meta: { request_id: "evidence-invitation-success" },
          }),
        });
      },
    );

    await page.route(
      "http://127.0.0.1:8000/api/v1/auth/session/scopes",
      async (route) => {
        scopeRequestCount += 1;
        await route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            data: [
              {
                tenant_id: "33333333-3333-4333-8333-333333333333",
                tenant_name: "晨光物业",
                community_id: "44444444-4444-4444-8444-444444444444",
                community_name: "晨光花园一期",
                role_codes: ["SECURITY_CLEANER"],
                permissions: [],
              },
            ],
            meta: { request_id: "evidence-joined-scope" },
          }),
        });
      },
    );

    await page.goto("/#/pages/auth/login/index");
    await page.getByText("进入功能预览", { exact: true }).click();
    await expect(page.getByTestId("community-workbench")).toBeVisible();
    await page.evaluate(() => {
      window.location.hash = "#/pages/onboarding/index";
    });

    await page.getByText("加入物业", { exact: true }).click();
    await expect(page.getByText("加入已有物业", { exact: true })).toBeVisible();
    const scopeRequestsBeforeJoin = scopeRequestCount;
    const invitationInput = page.getByRole("textbox");
    await invitationInput.fill("a1b2c3");
    await page.screenshot({
      path: evidencePath("01-join-invitation-form-mobile.png"),
      fullPage: true,
      animations: "disabled",
    });

    await page.getByText("加入物业", { exact: true }).last().click();
    const submittingButton = page.getByText("加入中…", { exact: true });
    await expect(submittingButton).toBeVisible();
    await expect(page.locator("uni-button.primary-button")).toHaveAttribute(
      "disabled",
      "true",
    );
    await submittingButton.click({ force: true });
    await page.waitForTimeout(50);
    expect(acceptRequestCount).toBe(1);
    await expect(
      page.locator(".form-error").getByText("邀请码已撤销", { exact: true }),
    ).toBeVisible();
    expect(scopeRequestCount).toBe(scopeRequestsBeforeJoin);
    await page.screenshot({
      path: evidencePath("02-join-invitation-revoked-mobile.png"),
      fullPage: true,
      animations: "disabled",
    });

    expect(capturedRequests[0]?.body).toEqual({ code: "A1B2C3" });
    expect(capturedRequests[0]?.idempotencyKey).toMatch(uuidPattern);

    await page.getByText("加入物业", { exact: true }).last().click();
    await expect(page.getByTestId("community-workbench")).toBeVisible();
    await expect(
      page
        .getByTestId("community-workbench")
        .getByText("晨光花园一期", { exact: true })
        .first(),
    ).toBeVisible();
    await page.screenshot({
      path: evidencePath("03-join-invitation-success-mobile.png"),
      fullPage: true,
      animations: "disabled",
    });

    expect(acceptRequestCount).toBe(2);
    await expect.poll(() => scopeRequestCount).toBe(scopeRequestsBeforeJoin + 1);
    expect(capturedRequests[1]?.body).toEqual({ code: "A1B2C3" });
    expect(capturedRequests[1]?.idempotencyKey).toMatch(uuidPattern);
    expect(capturedRequests[1]?.idempotencyKey).not.toBe(
      capturedRequests[0]?.idempotencyKey,
    );
  });
});
