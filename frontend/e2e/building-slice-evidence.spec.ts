import { expect, test, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const evidenceDirectory = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/20260905-building-ui-optimization/ui-h5",
);

async function saveEvidence(page: Page, fileName: string) {
  fs.mkdirSync(evidenceDirectory, { recursive: true });
  await page.screenshot({
    path: path.join(evidenceDirectory, fileName),
    fullPage: true,
    animations: "disabled",
  });
}

async function enableDevelopmentPreview(page: Page) {
  await page.goto("/#/pages/auth/login/index");
  await page.getByText("进入功能预览", { exact: true }).click();
  await expect(page.getByTestId("community-workbench")).toBeVisible();
  await page.goto("/#/pages/building-extra/create/index");
  await expect(page.getByText("新建楼栋", { exact: true }).first()).toBeVisible();
}

async function fillField(page: Page, label: string, value: string) {
  await page.locator(".app-field", { hasText: label }).locator("input").fill(value);
}

test("楼栋向导预览后保存避难层、剔除层和剔除房号", async ({ page }) => {
  const previewFingerprint = "a".repeat(64);
  const expectedPlan = {
    name: "3号楼",
    start_floor: 1,
    highest_floor: 6,
    default_rooms_per_floor: 4,
    numbering_style: "floor_dash_sequence",
    skipped_floors: [],
    excluded_room_numbers: ["101", "202"],
    units: [
      { unit_no: 1, name: "1单元" },
    ],
    floor_overrides: [
      {
        unit_no: null,
        start_floor: 6,
        end_floor: 6,
        usage: "refuge",
        rooms_per_floor: 0,
      },
    ],
  };

  await page.route(/\/api\/v1\/buildings\/actions\/preview$/, async (route) => {
    expect(route.request().postDataJSON()).toEqual(expectedPlan);
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        data: {
          preview_fingerprint: previewFingerprint,
          unit_count: 2,
          floor_count: 5,
          unit_floor_count: 10,
          room_count: 28,
          residential_room_count: 28,
          non_residential_space_count: 0,
          special_floor_count: 2,
          warnings: ["包含 2 个不生成空间的单元楼层"],
          units: [],
        },
        meta: { request_id: "compact-building-preview" },
      }),
    });
  });
  await page.route(/\/api\/v1\/buildings$/, async (route) => {
    if (route.request().method() !== "POST") {
      await route.fallback();
      return;
    }
    expect(route.request().postDataJSON()).toEqual({
      ...expectedPlan,
      preview_fingerprint: previewFingerprint,
    });
    await new Promise((resolve) => setTimeout(resolve, 300));
    await route.fulfill({
      status: 201,
      contentType: "application/json",
      body: JSON.stringify({
        data: {
          building_id: "77777777-7777-4777-8777-777777777777",
          tenant_id: "33333333-3333-4333-8333-333333333333",
          community_id: "44444444-4444-4444-8444-444444444444",
          name: "3号楼",
          status: "active",
          unit_count: 2,
          floor_count: 5,
          room_count: 28,
          special_floor_count: 2,
          idempotency_replayed: false,
        },
        meta: { request_id: "compact-building-create" },
      }),
    });
  });

  await page.setViewportSize({ width: 390, height: 844 });
  await enableDevelopmentPreview(page);
  await expect(page.getByText("高级结构", { exact: true })).toHaveCount(0);
  await fillField(page, "楼栋", "3号楼");
  await fillField(page, "每层户数", "4");
  await fillField(page, "起始楼层", "1");
  await fillField(page, "最高楼层", "6");
  await fillField(page, "避难层", "6");
  await fillField(page, "剔除房号", "101,202");
  await saveEvidence(page, "01-compact-building-form-mobile-390.png");

  const saveButton = page.locator(".sticky-actions .app-button--primary");
  await saveButton.click();
  // 现在保存要先过一步「确认创建」预览弹窗，POST 在确认之后才发出
  const preview = page.getByTestId("building-create-preview");
  await expect(preview).toBeVisible();
  const created = page.waitForResponse(
    (response) => response.url().endsWith("/api/v1/buildings")
      && response.request().method() === "POST",
  );
  await preview.getByText("确认创建", { exact: true }).last().click();
  expect((await created).status()).toBe(201);
  await expect(page.getByText("保存成功", { exact: true })).toBeVisible();
  await saveEvidence(page, "02-compact-building-saved-mobile-390.png");
});
