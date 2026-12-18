import { expect, test, type Locator, type Page } from "@playwright/test";

import manifestData from "../../backend/.data/h5-demo-manifest.json";

type H5DemoManifest = {
  buildings: Record<string, { id: string; name: string }>;
  rooms: Record<string, string>;
};

const manifest = manifestData as H5DemoManifest;

async function agreeToPolicies(page: Page) {
  await page.locator("uni-checkbox .uni-checkbox-input").click();
}

async function loginAs(page: Page, label: string, community = "锦云府（演示）") {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("本地开发会话", { exact: true })).toBeVisible();
  const originalViewport = page.viewportSize() ?? { width: 390, height: 844 };
  await page.setViewportSize({ width: 844, height: Math.max(originalViewport.height, 600) });
  await page.locator(".development-login uni-picker").click();
  await page
    .locator(".uni-picker-container:visible .uni-picker-select .uni-picker-item")
    .filter({ hasText: label })
    .click();
  await page.setViewportSize(originalViewport);
  await agreeToPolicies(page);
  await page.getByText("以该身份登录", { exact: true }).click();
  await expect(page.getByText("选择当前工作小区", { exact: true })).toBeVisible();
  const scopeResponse = page.waitForResponse(
    (response) =>
      response.url().endsWith("/auth/session/scope") &&
      response.request().method() === "POST",
  );
  await page.locator(".scope-row", { hasText: community }).click();
  expect((await scopeResponse).status()).toBe(200);
  await expect(
    page.getByText(label === "101 室业主" ? "我的房屋" : "楼栋管理", { exact: true }).first(),
  ).toBeVisible();
}

async function fillField(container: Locator, label: string, value: string) {
  await container.locator(".app-field", { hasText: label }).locator("input").fill(value);
}

async function openRoom(page: Page, roomKey: string) {
  await page.goto(
    `/#/pages/building-extra/room/index?room_id=${encodeURIComponent(manifest.rooms[roomKey])}`,
  );
  await expect(page.getByTestId("utilities-section")).toBeVisible();
}

test("水电工完成表计、读数、发布、更正与换表真实闭环", async ({ page }) => {
  test.setTimeout(120_000);
  await loginAs(page, "水电工");
  await openRoom(page, "jinyun-b1-u1-f1-102");

  const utilities = page.getByTestId("utilities-section");
  await page.getByTestId("create-utility-meter").click();
  let operation = page.getByTestId("utility-operation");
  await fillField(operation, "表号", "H5-W-102-N6");
  await fillField(operation, "安装日期", "2026-08-13");
  await fillField(operation, "初始读数", "20.000");
  await page.getByTestId("submit-utility-operation").click();
  await expect(page.getByTestId("current-meter-number")).toHaveText("H5-W-102-N6");

  await utilities.getByText("录入读数", { exact: true }).click();
  operation = page.getByTestId("utility-operation");
  await fillField(operation, "账单年度", "2026");
  await fillField(operation, "账单月份", "8");
  await fillField(operation, "本期读数", "32.000");
  await fillField(operation, "单价", "3.5000");
  await fillField(operation, "到期日", "2026-08-31");
  await page.getByTestId("submit-utility-operation").click();

  let record = utilities.locator(".utility-record", { hasText: "2026年8月" }).first();
  await expect(record).toContainText("草稿");
  await record.getByText("编辑", { exact: true }).click();
  operation = page.getByTestId("utility-operation");
  await fillField(operation, "本期读数", "33.000");
  await page.getByTestId("submit-utility-operation").click();
  record = utilities.locator(".utility-record", { hasText: "2026年8月" }).first();
  await expect(record).toContainText("20.000 → 33.000");

  await record.getByText("计算", { exact: true }).click();
  await expect(record).toContainText("已计算");
  await expect(record).toContainText("¥45.50");
  await record.getByText("发布", { exact: true }).click();
  await page.locator(".uni-modal__btn_primary").click();
  await expect(record).toContainText("已发布");

  await record.getByText("缴费", { exact: true }).click();
  operation = page.getByTestId("utility-operation");
  await fillField(operation, "本次缴费（元）", "10.00");
  await page.getByTestId("submit-utility-operation").click();
  await expect(record).toContainText("已缴 ¥10.00");
  await expect(record.getByText("更正", { exact: true })).toHaveCount(0);

  await record.getByText("流水", { exact: true }).click();
  operation = page.getByTestId("utility-operation");
  await expect(operation).toContainText("¥10.00");
  await operation.getByText("冲正", { exact: true }).click();
  await fillField(page.getByTestId("utility-operation"), "冲正原因", "现金登记金额有误");
  await page.getByTestId("submit-utility-operation").click();
  await expect(page.getByTestId("utility-operation")).toContainText("-10.00");
  await page.getByTestId("utility-operation").getByText("取消", { exact: true }).click();
  await expect(record).toContainText("已缴 ¥0.00");

  await record.getByText("更正", { exact: true }).click();
  operation = page.getByTestId("utility-operation");
  await fillField(operation, "本期读数", "34.000");
  await fillField(operation, "更正原因", "现场复核后修正读数");
  await page.getByTestId("submit-utility-operation").click();
  await expect(utilities.locator(".utility-record", { hasText: "已更正" })).toBeVisible();
  const correction = utilities.locator(".utility-record", { hasText: "草稿" }).first();
  await expect(correction).toContainText("草稿");
  await correction.getByText("计算", { exact: true }).click();
  const calculatedCorrection = utilities.locator(".utility-record", { hasText: "已计算" }).first();
  await expect(calculatedCorrection).toContainText("已计算");
  await calculatedCorrection.getByText("发布", { exact: true }).click();
  await page.locator(".uni-modal__btn_primary").click();
  await expect(utilities.locator(".utility-record", { hasText: "已发布" }).first())
    .toContainText("34.000");

  await page.getByTestId("replace-utility-meter").click();
  operation = page.getByTestId("utility-operation");
  await fillField(operation, "新表号", "H5-W-102-N6-R");
  await fillField(operation, "旧表终止读数", "34.000");
  await fillField(operation, "新表初始读数", "0.000");
  await fillField(operation, "换表原因", "计划内表计更换");
  await page.getByTestId("submit-utility-operation").click();
  await expect(page.getByTestId("current-meter-number")).toHaveText("H5-W-102-N6-R");
});

test("多角色真实页面执行资源范围与操作可见性对抗", async ({ browser }) => {
  test.setTimeout(120_000);
  const cases = [
    {
      label: "楼栋文员",
      visibleBuildings: ["1号楼"],
      hiddenBuildings: ["2号楼"],
      directRoomKey: "jinyun-b2-u1-f1-101",
      roomVisible: false,
      billingWrite: true,
      utilityWrite: false,
    },
    {
      label: "水电工",
      visibleBuildings: ["1号楼"],
      hiddenBuildings: ["2号楼"],
      directRoomKey: "jinyun-b2-u1-f1-101",
      roomVisible: false,
      billingWrite: false,
      utilityWrite: true,
    },
    {
      label: "保洁/保安",
      visibleBuildings: ["1号楼", "2号楼"],
      hiddenBuildings: [],
      directRoomKey: "jinyun-b1-u1-f1-101",
      roomVisible: true,
      billingWrite: false,
      utilityWrite: false,
    },
    {
      label: "101 室业主",
      visibleBuildings: ["1号楼"],
      hiddenBuildings: ["2号楼"],
      visibleBuildingSummary: "1 个单元，1 户",
      directRoomKey: "jinyun-b1-u1-f1-102",
      roomVisible: false,
      billingWrite: false,
      utilityWrite: false,
    },
  ] as const;

  for (const scenario of cases) {
    const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
    const page = await context.newPage();
    await loginAs(page, scenario.label);
    await page.goto("/#/pages/building/index");
    if (scenario.label === "101 室业主") {
      await expect(page.getByTestId("resident-house-list")).toContainText(
        "1号楼 1单元 1-101",
      );
      await expect(page.getByTestId("resident-house-list")).not.toContainText("1-102");
      await page.goto(
        `/#/pages/building-extra/room/index?room_id=${encodeURIComponent(
          manifest.rooms[scenario.directRoomKey],
        )}`,
      );
      await expect(page.getByText("当前小区中不存在该户号", { exact: true })).toBeVisible();
      await context.close();
      continue;
    }
    for (const name of scenario.visibleBuildings) {
      await expect(page.locator("uni-button.building-row", { hasText: name })).toBeVisible();
    }
    for (const name of scenario.hiddenBuildings) {
      await expect(page.locator("uni-button.building-row", { hasText: name })).toHaveCount(0);
    }
    await page.goto(
      `/#/pages/building-extra/room/index?room_id=${encodeURIComponent(
        manifest.rooms[scenario.directRoomKey],
      )}`,
    );
    if (!scenario.roomVisible) {
      await expect(page.getByText("当前小区中不存在该户号", { exact: true })).toBeVisible();
      await context.close();
      continue;
    }
    const billing = page.getByTestId("billing-section");
    await expect(billing.getByText("生成账单", { exact: true })).toHaveCount(
      scenario.billingWrite ? 1 : 0,
    );
    await expect(page.getByTestId("utilities-section").getByText("录入读数", { exact: true }))
      .toHaveCount(scenario.utilityWrite ? 1 : 0);
    await expect(page.getByTestId("create-subject")).toHaveCount(0);
    await expect(page.getByTestId("create-vehicle")).toHaveCount(0);
    await context.close();
  }
});

test("会计可管理物业费但不能编辑楼栋", async ({ page }) => {
  await loginAs(page, "会计");
  await openRoom(page, "jinyun-b1-u1-f1-101");
  await expect(page.getByTestId("billing-section").getByText(/登记缴费|生成账单/).first())
    .toBeVisible();
  await expect(page.getByTestId("create-subject")).toHaveCount(0);
  await expect(page.getByTestId("create-vehicle")).toHaveCount(0);
  await page.goto(
    `/#/pages/building-extra/detail/index?building_id=${encodeURIComponent(
      manifest.buildings["jinyun-b1"].id,
    )}`,
  );
  await expect(page.getByText("编辑名称", { exact: true })).toHaveCount(0);
  await expect(page.getByText("重新生成结构", { exact: true })).toHaveCount(0);
});
