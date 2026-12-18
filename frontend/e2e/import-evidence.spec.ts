import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const evidenceDirectory = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/PRODUCTION-READINESS-IMPORT/ui",
);

const importId = "11111111-1111-4111-8111-111111111111";
const summary = {
  building_count: 2,
  room_count: 48,
  person_count: 11,
  person_binding_count: 13,
  vehicle_count: 7,
  vehicle_binding_count: 8,
  error_count: 0,
};

function success(data: unknown, requestId: string) {
  return JSON.stringify({ data, meta: { request_id: requestId } });
}

function evidencePath(fileName: string): string {
  fs.mkdirSync(evidenceDirectory, { recursive: true });
  return path.join(evidenceDirectory, fileName);
}

async function saveEvidence(page: Page, fileName: string) {
  await page.screenshot({
    path: evidencePath(fileName),
    fullPage: true,
    animations: "disabled",
  });
}

async function enableDevelopmentPreview(page: Page) {
  await page.goto("/#/pages/auth/login/index");
  await page.getByText("进入功能预览", { exact: true }).click();
  await expect(page.getByTestId("community-workbench")).toBeVisible();
}

async function openImportPage(page: Page) {
  await page.evaluate(() => {
    window.location.hash = "#/pages/profile/import/index";
  });
  await expect(page.getByText("批量导入", { exact: true }).first()).toBeVisible();
  await page.addStyleTag({ content: ".uni-page-head { display: none !important; }" });
  await expect(page.locator(".import-flow")).toBeVisible();
  await page.waitForTimeout(180);
}

async function waitForToastToClose(page: Page) {
  const toast = page.locator(".uni-toast");
  if (await toast.count()) {
    await expect(toast).toBeHidden({ timeout: 5_000 });
  }
}

async function selectWorkbook(page: Page, name: string) {
  const label = (await page.getByText("重新选择", { exact: true }).count())
    ? "重新选择"
    : "选择文件";
  const chooserPromise = page.waitForEvent("filechooser");
  await page.getByText(label, { exact: true }).click();
  const chooser = await chooserPromise;
  await chooser.setFiles({
    name,
    mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    buffer: Buffer.from("PK\u0003\u0004mock-xlsx-content"),
  });
  await expect(page.getByText(name, { exact: true })).toBeVisible();
}

test("Excel 导入在移动、桌面、小屏和横屏完成预检与确认", async ({ page }) => {
  let preflightMode: "invalid" | "valid" = "invalid";
  let confirmCalled = false;

  await page.route("**/api/v1/imports/preflight", async (route) => {
    expect(route.request().method()).toBe("POST");
    expect(route.request().headers()["idempotency-key"]).toBeTruthy();
    const invalid = preflightMode === "invalid";
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: success(
        {
          import_id: importId,
          status: invalid ? "invalid" : "preflight_ready",
          original_name: invalid ? "物业基础数据-待修正.xlsx" : "物业基础数据-正式.xlsx",
          size_bytes: 84216,
          expires_at: "2026-08-13T09:30:00+08:00",
          summary: invalid ? { ...summary, error_count: 2 } : summary,
          errors: invalid
            ? [
                {
                  sheet: "人员",
                  row: 8,
                  column: "户号关系",
                  message: "同一户号只能有一位主业主",
                },
                {
                  sheet: "车辆",
                  row: 4,
                  column: "车牌号",
                  message: "当前物业已存在相同车辆，请在导入后使用车辆搜索绑定",
                },
              ]
            : [],
          can_confirm: !invalid,
        },
        invalid ? "ui-import-invalid" : "ui-import-valid",
      ),
    });
  });
  await page.route(`**/api/v1/imports/${importId}/actions/confirm`, async (route) => {
    expect(route.request().method()).toBe("POST");
    expect(route.request().headers()["idempotency-key"]).toBeTruthy();
    confirmCalled = true;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: success(
        {
          import_id: importId,
          status: "completed",
          summary,
          imported_at: "2026-08-12T09:35:00+08:00",
          idempotency_replayed: false,
        },
        "ui-import-confirm",
      ),
    });
  });

  await page.setViewportSize({ width: 390, height: 844 });
  await enableDevelopmentPreview(page);
  await openImportPage(page);
  await saveEvidence(page, "01-import-default-mobile-390.png");
  await page.getByLabel("查看规则模板说明").click();
  await expect(page.getByText(/适合房型规律的楼栋/)).toBeVisible();
  await page.getByText("知道了", { exact: true }).click();

  await selectWorkbook(page, "物业基础数据-待修正.xlsx");
  await page.getByText("上传并预检", { exact: true }).click();
  await expect(page.getByText("发现需要修正的问题", { exact: true })).toBeVisible();
  await expect(page.getByText("同一户号只能有一位主业主", { exact: true })).toBeVisible();
  await saveEvidence(page, "02-import-invalid-mobile-390.png");

  preflightMode = "valid";
  await selectWorkbook(page, "物业基础数据-正式.xlsx");
  await page.getByText("上传并预检", { exact: true }).click();
  await expect(page.getByText("预检通过", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("48", { exact: true })).toBeVisible();
  await waitForToastToClose(page);
  await saveEvidence(page, "03-import-preflight-mobile-390.png");

  await page.getByText("确认导入当前小区", { exact: true }).click();
  await expect(page.locator(".uni-modal")).toBeVisible();
  await page.locator(".uni-modal__btn_primary").click();
  await expect(page.getByText("基础数据已导入", { exact: true }).first()).toBeVisible();
  expect(confirmCalled).toBe(true);
  await waitForToastToClose(page);
  await saveEvidence(page, "04-import-completed-mobile-390.png");

  await page.setViewportSize({ width: 320, height: 720 });
  await expect
    .poll(() =>
      page.evaluate(
        () => document.documentElement.scrollWidth <= document.documentElement.clientWidth,
      ),
    )
    .toBe(true);
  await saveEvidence(page, "05-import-completed-small-mobile-320.png");

  await page.setViewportSize({ width: 844, height: 390 });
  await saveEvidence(page, "06-import-completed-landscape-844x390.png");

  await page.setViewportSize({ width: 1440, height: 1000 });
  await saveEvidence(page, "07-import-completed-desktop-1440.png");
});
