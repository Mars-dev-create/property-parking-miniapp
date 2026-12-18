import { expect, test, type Page } from "@playwright/test";

import manifestData from "../../backend/.data/h5-demo-manifest.json";

const manifest = manifestData as {
  buildings: Record<string, { id: string }>;
};

async function agreeToPolicies(page: Page) {
  await page.locator("uni-checkbox .uni-checkbox-input").click();
}

async function loginOwner(page: Page) {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("本地开发会话", { exact: true })).toBeVisible();
  await agreeToPolicies(page);
  await page.getByText("以该身份登录", { exact: true }).click();
  await expect(page.getByText("选择当前工作小区", { exact: true })).toBeVisible();
  await page.locator(".scope-row", { hasText: "锦云府（演示）" }).click();
  await expect(page.getByText("楼栋管理", { exact: true }).first()).toBeVisible();
}

test("专业版负责人按单元加载高密度水电抄表表格并完成逐行校验", async ({ page }) => {
  await loginOwner(page);
  await page.goto(
    `/#/pages/building-extra/detail/index?building_id=${encodeURIComponent(
      manifest.buildings["jinyun-b1"].id,
    )}`,
  );

  const workbench = page.getByTestId("building-utility-workbench");
  await expect(workbench).toContainText("月度水电抄表");
  await workbench.getByText("批量抄表", { exact: true }).click();
  await expect(workbench).toContainText("选择单元");
  await workbench.getByText("加载批量抄表表格", { exact: true }).click();
  await expect(workbench.locator(".reading-sheet")).toBeVisible();
  await expect(workbench).toContainText("可录入");
  await expect(workbench).toContainText("缺少表计");

  const readyRow = workbench.locator(".reading-row:not(.reading-row--blocked)").first();
  await expect(readyRow).toBeVisible();
  const previousText = (await readyRow.locator(".reading-row__previous").innerText())
    .trim()
    .split(/\s+/)
    .at(-1) ?? "";
  const input = readyRow.locator("input");
  await input.fill("0.000");
  await input.blur();
  await expect(readyRow).toContainText(`不能小于上期 ${previousText}`);
  await input.fill(previousText);
  await input.blur();
  await expect(readyRow.locator(".reading-row__error")).toHaveCount(0);
  await expect(workbench).toContainText("已填 1 / 可录");
  await expect(workbench.getByText("保存 1 条草稿", { exact: true })).toBeEnabled();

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
  await workbench.getByText("保存 1 条草稿", { exact: true }).click();
  await page.locator(".uni-modal__btn_primary").click();
  await expect(workbench).toContainText("批量抄表草稿已保存");

  await workbench.getByText("继续计算费用", { exact: true }).click();
  await expect(workbench).toContainText("计算只处理草稿，不会直接发布");
  await expect(workbench.getByText("批量计算 1 条", { exact: true })).toBeVisible();
  for (const viewport of [
    { width: 390, height: 844 },
    { width: 1440, height: 900 },
  ]) {
    await page.setViewportSize(viewport);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(1);
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await workbench.getByText("批量计算 1 条", { exact: true }).click();
  await page.locator(".uni-modal__btn_primary").click();
  await expect(workbench).toContainText("费用已批量计算");

  await workbench.getByText("继续核对发布", { exact: true }).click();
  await expect(workbench).toContainText("发布只处理已计算记录，并逐条生成通知事件");
  await expect(workbench.getByText("批量发布 1 条", { exact: true })).toBeVisible();
  const issueOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(issueOverflow).toBeLessThanOrEqual(1);
  await workbench.getByText("批量发布 1 条", { exact: true }).click();
  await page.locator(".uni-modal__btn_primary").click();
  await expect(workbench).toContainText("账单已批量发布");
});
