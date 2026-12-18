import { expect, test, type Page } from "@playwright/test";

import manifestData from "../../backend/.data/h5-demo-manifest.json";

const manifest = manifestData as {
  buildings: Record<string, { id: string }>;
};

async function loginOwner(page: Page) {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("本地开发会话", { exact: true })).toBeVisible();
  await page.locator("uni-checkbox .uni-checkbox-input").click();
  await page.getByText("以该身份登录", { exact: true }).click();
  await expect(page.getByText("选择当前工作小区", { exact: true })).toBeVisible();
  await page.locator(".scope-row", { hasText: "锦云府（演示）" }).click();
  await expect(page.getByText("楼栋管理", { exact: true }).first()).toBeVisible();
}

test("专业版负责人批量初始化单元电表并直接衔接月度抄表", async ({ page }) => {
  await loginOwner(page);
  await page.goto(
    `/#/pages/building-extra/detail/index?building_id=${encodeURIComponent(
      manifest.buildings["jinyun-b1"].id,
    )}`,
  );

  const workbench = page.getByTestId("building-utility-meter-workbench");
  await expect(workbench).toContainText("单元表计初始化");
  await workbench.getByText("批量登记表计", { exact: true }).click();
  await workbench.getByText("电表", { exact: true }).click();
  await workbench.getByText("预检户号范围", { exact: true }).click();
  await expect(workbench.locator(".meter-sheet")).toBeVisible();
  await expect(workbench).toContainText("待登记");

  const readyRow = workbench.locator(".meter-row:not(.meter-row--blocked)").first();
  const meterNumber = readyRow.locator("input").nth(0);
  const initialReading = readyRow.locator("input").nth(1);
  await meterNumber.fill("H5-E-BATCH-0101");
  await initialReading.fill("1.2345");
  await initialReading.blur();
  await expect(readyRow).toContainText("最多 11 位整数、3 位小数");
  await initialReading.fill("10.000");
  await initialReading.blur();
  await expect(readyRow.locator(".meter-row__error")).toHaveCount(0);
  await expect(workbench).toContainText("已填 1 / 待登记");
  await expect(workbench.getByText("保存 1 块表", { exact: true })).toBeEnabled();

  for (const viewport of [
    { width: 320, height: 740 },
    { width: 375, height: 812 },
    { width: 390, height: 844 },
    { width: 844, height: 390 },
    { width: 1440, height: 900 },
  ]) {
    await page.setViewportSize(viewport);
    await expect(workbench).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(1);
  }

  await page.setViewportSize({ width: 390, height: 844 });
  await workbench.getByText("保存 1 块表", { exact: true }).click();
  await page.locator(".uni-modal__btn_primary").click();
  await expect(workbench.getByText("表计登记完成", { exact: true })).toBeVisible();
  await expect(workbench).toContainText("已新增 1 块电表");

  await workbench.getByText("继续批量抄表", { exact: true }).click();
  const readingWorkbench = page.getByTestId("building-utility-workbench");
  await expect(readingWorkbench.getByText("收起", { exact: true })).toBeVisible();
  await expect(readingWorkbench.locator(".utility-switch__item--active")).toHaveText("电表");

  await workbench.getByText("继续登记其他户号", { exact: true }).click();
  await expect(workbench).toContainText("已有表计");
  await expect(workbench).toContainText("当前表号 H5-E-BATCH-0101");
  await expect(workbench.getByText("进入换表", { exact: true }).first()).toBeVisible();
});
