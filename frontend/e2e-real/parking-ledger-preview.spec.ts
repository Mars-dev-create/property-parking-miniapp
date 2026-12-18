import { expect, test, type Locator, type Page } from "@playwright/test";

const fixtureDir = "../backend/.data/h5-e2e-fixtures";

async function agreeToPolicies(page: Page) {
  await page.locator("uni-checkbox .uni-checkbox-input").click();
}

async function selectPickerOption(page: Page, picker: Locator, optionLabel: string) {
  const originalViewport = page.viewportSize() ?? { width: 390, height: 844 };
  await page.setViewportSize({ width: 844, height: Math.max(originalViewport.height, 600) });
  await picker.click();
  await page
    .locator(".uni-picker-container:visible .uni-picker-select .uni-picker-item")
    .filter({ hasText: new RegExp(`^${optionLabel}$`) })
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
  await expect(page.getByText("楼栋管理", { exact: true }).first()).toBeVisible();
}

async function openParking(page: Page) {
  await page.goto("/#/pages/parking/index");
  await expect(page.getByText("车位管理", { exact: true }).first()).toBeVisible();
}

async function fillField(page: Page, label: string, value: string) {
  await page.locator(".app-field", { hasText: label }).locator("input").fill(value);
}

async function waitForToastToClose(page: Page) {
  await page.locator("uni-toast").waitFor({ state: "hidden", timeout: 5_000 }).catch(() => undefined);
}

async function openLedgerSettings(detail: Locator) {
  const toggle = detail.locator(".parking-settings-toggle");
  if ((await toggle.getAttribute("aria-expanded")) !== "true") await toggle.click();
}

test("专业版负责人完成规则创建、详情与无历史重生成", async ({ page }) => {
  await loginAs(page, "负责人（专业版）", "锦云府（演示）");
  await openParking(page);
  const create = page.getByTestId("open-parking-batch-create");
  await expect(create).toBeVisible();
  await create.click();

  const editor = page.getByTestId("parking-preview-editor");
  await expect(editor).toContainText("按楼层和分区批量生成");
  await fillField(page, "台账名称", "H5 规则车位台账");
  await fillField(page, "车位数量", "3");
  await expect(page.getByTestId("parking-segment-0")).toContainText("B1 · A区 · A-001–A-003 · 3 位");
  await page.getByTestId("generate-parking-preview").click();
  let result = page.getByTestId("parking-preview-result");
  await expect(result).toContainText("共 3 个车位");
  await expect(result).toContainText("A-001");
  await expect(result).toContainText("A-003");
  await expect(result).toContainText("可确认");
  await page.getByTestId("confirm-parking-ledger").click();

  const detail = page.getByTestId("parking-ledger-detail");
  await expect(detail).toContainText("H5 规则车位台账");
  await expect(detail).toContainText("共 3 个车位");
  await expect(detail).toContainText("A-001");
  await expect(detail).toContainText("A-003");
  await openLedgerSettings(detail);
  await expect(detail.getByText("重新生成", { exact: true })).toBeVisible();
  await detail.getByText("重新生成", { exact: true }).click();

  await expect(editor).toContainText("重新生成车位草稿");
  await fillField(page, "台账名称", "H5 规则车位台账已调整");
  await fillField(page, "车位数量", "4");
  await page.getByTestId("generate-parking-preview").click();
  await expect(page.getByTestId("parking-preview-result")).toContainText("共 4 个车位");
  await page.getByTestId("confirm-parking-ledger").click();
  await expect(detail).toContainText("H5 规则车位台账已调整");
  await expect(detail).toContainText("共 4 个车位");
  await expect(detail).toContainText("A-004");
  await detail.getByLabel("关闭车位台账详情").click();
});

test("专业版负责人分页查找并筛选大车位台账", async ({ page }) => {
  test.setTimeout(90_000);
  await loginAs(page, "负责人（专业版）", "锦云府（演示）");
  await openParking(page);
  await page.getByTestId("open-parking-batch-create").click();
  await fillField(page, "台账名称", `H5 分页车位台账 ${Date.now()}`);
  await fillField(page, "车位数量", "55");
  await page.getByTestId("generate-parking-preview").click();
  await expect(page.getByTestId("parking-preview-result")).toContainText("共 55 个车位");
  await page.getByTestId("confirm-parking-ledger").click();

  const layout = page.getByTestId("parking-layout");
  await expect(layout.getByText("A-050", { exact: true })).toBeVisible();
  await expect(layout.getByText("A-051", { exact: true })).toHaveCount(0);
  await layout.getByTestId("load-more-parking-layout").click();
  await expect(layout.getByText("A-055", { exact: true })).toBeVisible();

  const filters = layout.getByTestId("parking-layout-filters");
  const search = filters.locator(".app-field", { hasText: "查找车位" }).locator("input");
  await search.fill("A-055");
  await filters.getByTestId("apply-parking-layout-filters").click();
  await expect(layout.getByRole("listitem", { name: /A-055/ })).toBeVisible();
  await expect(layout.getByRole("listitem")).toHaveCount(1);

  await search.fill("不存在车位");
  await filters.getByTestId("apply-parking-layout-filters").click();
  await expect(layout.getByText("没有匹配的车位", { exact: true })).toBeVisible();
  await filters.getByTestId("clear-parking-layout-filters").click();
  await expect(layout.getByText("A-001", { exact: true })).toBeVisible();

  await selectPickerOption(
    page,
    filters.locator(".app-select", { hasText: "占用状态" }).locator("uni-picker"),
    "空位",
  );
  await filters.getByTestId("apply-parking-layout-filters").click();
  await expect(filters).toContainText("筛选匹配");
  await expect(layout.getByRole("listitem", { name: /A-001，空位，未登记/ })).toBeVisible();

  for (const viewport of [
    { width: 320, height: 740 },
    { width: 375, height: 812 },
    { width: 390, height: 844 },
    { width: 844, height: 390 },
    { width: 1440, height: 900 },
  ]) {
    await page.setViewportSize(viewport);
    await expect(filters).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(1);
  }
});

test("专业版负责人完成显式台账创建并阻止自动重生成", async ({ page }) => {
  await loginAs(page, "负责人（专业版）", "锦云府（演示）");
  await openParking(page);
  await page.getByTestId("open-parking-batch-create").click();
  const editor = page.getByTestId("parking-preview-editor");
  await fillField(page, "台账名称", `H5 显式车位台账 ${Date.now()}`);

  const mode = editor.locator(".app-select", { hasText: "生成方式" }).locator("uni-picker");
  await selectPickerOption(page, mode, "逐个补录");
  await editor.getByText("添加车位", { exact: true }).click();
  const second = page.getByTestId("explicit-space-1");
  await second.locator(".app-field", { hasText: "车位编号" }).locator("input").fill("A-001");
  await editor.getByTestId("generate-parking-preview").click();
  const result = page.getByTestId("parking-preview-result");
  await expect(result).toContainText("存在冲突");
  await expect(result).toContainText("台账内存在重复车位编号");
  await expect(result).toContainText("涉及：A-001");

  await second.locator(".app-field", { hasText: "车位编号" }).locator("input").fill("A-002");
  await second.locator(".app-field", { hasText: "分区内顺序" }).locator("input").fill("2");
  await editor.getByTestId("generate-parking-preview").click();
  await expect(page.getByTestId("parking-preview-result")).toContainText("可确认");
  await page.getByTestId("confirm-parking-ledger").click();
  const detail = page.getByTestId("parking-ledger-detail");
  await expect(detail).toContainText("H5 显式车位台账");
  await openLedgerSettings(detail);
  await expect(detail).toContainText("显式清单不会自动重生成");
  await expect(detail.getByText("重新生成", { exact: true })).toHaveCount(0);

  for (const viewport of [
    { width: 320, height: 740 },
    { width: 390, height: 844 },
    { width: 844, height: 390 },
  ]) {
    await page.setViewportSize(viewport);
    await expect(detail).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(1);
  }
});

test("专业版负责人完成车位五列布局、主体车辆附件与解绑回空位", async ({ page }) => {
  await loginAs(page, "负责人（专业版）", "锦云府（演示）");
  await openParking(page);
  await page.getByTestId("open-parking-batch-create").click();
  await fillField(page, "台账名称", `H5 车位关系台账 ${Date.now()}`);
  await fillField(page, "车位数量", "12");
  await page.getByTestId("generate-parking-preview").click();
  await expect(page.getByTestId("parking-preview-result")).toContainText("共 12 个车位");
  await page.getByTestId("confirm-parking-ledger").click();

  const layout = page.getByTestId("parking-layout");
  await expect(layout).toContainText("固定每行 5 个车位");
  await expect(layout.getByText("A-012", { exact: true })).toBeVisible();
  const columns = await layout.locator(".parking-layout-grid").evaluate(
    (element) => getComputedStyle(element).gridTemplateColumns.split(" ").length,
  );
  expect(columns).toBe(5);
  await layout.getByRole("listitem", { name: /A-001，空位，未登记/ }).click();

  const spaceDetail = page.getByTestId("parking-space-detail");
  await expect(spaceDetail).toContainText("A-001");
  await expect(spaceDetail).toContainText("空位");
  const subjects = spaceDetail.getByRole("region", { name: "使用主体" });
  await subjects.getByText("新建主体", { exact: true }).click();
  await subjects.locator(".app-field", { hasText: "姓名" }).locator("input").fill("张明远");
  await subjects
    .locator(".app-field", { hasText: "联系电话" })
    .locator("input")
    .fill("13800009999");
  await subjects.locator(".app-field", { hasText: "内部备注" }).locator("input").fill("车位验收主体");
  await subjects.getByText("创建并绑定", { exact: true }).click();
  await expect(layout.getByRole("listitem", { name: /A-001，预留，已登记/ })).toBeVisible();
  await expect(subjects).toContainText("+8613****9999");
  await subjects.getByText("完整资料", { exact: true }).click();
  await expect(subjects).toContainText("+8613800009999");
  await expect(subjects).toContainText("车位验收主体");
  await subjects.getByText("关闭", { exact: true }).click();

  const vehicles = spaceDetail.getByRole("region", { name: "登记车辆" });
  await vehicles.getByText("新建车辆", { exact: true }).click();
  await vehicles.locator(".app-field", { hasText: "车牌号" }).locator("input").fill("京A87654");
  await vehicles.locator(".app-field", { hasText: "品牌车型" }).locator("input").fill("理想 L7");
  await vehicles.getByText("创建并绑定", { exact: true }).click();
  await expect(layout.getByRole("listitem", { name: /A-001，已使用，已登记/ })).toBeVisible();
  await expect(vehicles).toContainText("京A***54");
  await vehicles.getByText("完整车牌", { exact: true }).click();
  await expect(vehicles).toContainText("京A87654");
  await vehicles.getByText("关闭", { exact: true }).click();

  const fileChooserPromise = page.waitForEvent("filechooser");
  await spaceDetail.getByText("选择附件", { exact: true }).click();
  const fileChooser = await fileChooserPromise;
  await fileChooser.setFiles("../backend/.data/h5-e2e-fixtures/payment-proof-valid.png");
  await spaceDetail.getByText("上传附件", { exact: true }).click();
  await expect(spaceDetail).toContainText("payment-proof-valid.png");
  await expect(layout.getByRole("listitem", { name: /A-001/ })).toContainText("附件 1");

  await spaceDetail.getByText("调整车位属性", { exact: true }).click();
  await selectPickerOption(
    page,
    spaceDetail.locator(".app-select", { hasText: "充电能力" }).locator("uni-picker"),
    "支持充电",
  );
  await spaceDetail.getByText("保存车位属性", { exact: true }).click();
  await expect(spaceDetail).toContainText("充电支持");

  await subjects.getByText("解除", { exact: true }).click();
  await subjects.locator(".app-field", { hasText: "解除原因" }).locator("input").fill("产权关系结束");
  await subjects.getByText("确认解除关系", { exact: true }).click();
  await expect(spaceDetail).toContainText("主体0 个");
  await expect(spaceDetail).toContainText("已使用");

  await vehicles.getByText("解除", { exact: true }).click();
  await vehicles.locator(".app-field", { hasText: "解除原因" }).locator("input").fill("主要车辆迁出");
  await vehicles.getByText("确认解除关系", { exact: true }).click();
  await expect(layout.getByRole("listitem", { name: /A-001，空位，未登记/ })).toBeVisible();

  await spaceDetail.getByText("删除", { exact: true }).click();
  await expect(spaceDetail).not.toContainText("payment-proof-valid.png");
  await expect(layout.getByRole("listitem", { name: /A-001/ })).not.toContainText("附件 1");

  for (const viewport of [
    { width: 320, height: 740 },
    { width: 390, height: 844 },
    { width: 844, height: 390 },
    { width: 1440, height: 900 },
  ]) {
    await page.setViewportSize(viewport);
    const visibleColumns = await layout.locator(".parking-layout-grid").evaluate(
      (element) => getComputedStyle(element).gridTemplateColumns.split(" ").length,
    );
    expect(visibleColumns).toBe(5);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(1);
  }
});

test("专业版负责人完成车位费批量生成、调整、缴费与冲正", async ({ page }) => {
  await loginAs(page, "负责人（专业版）", "锦云府（演示）");
  await openParking(page);
  await page.getByTestId("open-parking-batch-create").click();
  await fillField(page, "台账名称", `H5 车位费台账 ${Date.now()}`);
  await fillField(page, "车位数量", "2");
  await page.getByTestId("generate-parking-preview").click();
  await expect(page.getByTestId("parking-preview-result")).toContainText("共 2 个车位");
  await page.getByTestId("confirm-parking-ledger").click();

  const detail = page.getByTestId("parking-ledger-detail");
  await openLedgerSettings(detail);
  await detail.getByText("启用台账", { exact: true }).click();
  const workbench = page.getByTestId("parking-billing-workbench");
  await expect(workbench).toContainText("车位费批量工作台");
  await workbench.getByTestId("open-parking-billing-generate").click();
  await workbench.locator(".app-field", { hasText: "计费开始" }).locator("input").fill("2025-01-01");
  await workbench.locator(".app-field", { hasText: "计费结束" }).locator("input").fill("2025-12-31");
  await workbench.locator(".app-field", { hasText: "每车位应缴" }).locator("input").fill("1200.00");
  await workbench.locator(".app-field", { hasText: "每车位减免" }).locator("input").fill("0.00");
  await workbench.locator(".app-field", { hasText: "统一到期日" }).locator("input").fill("2025-12-31");
  await workbench.getByTestId("preview-parking-billing-generate").click();
  await expect(workbench).toContainText("生成范围核对通过");
  await expect(workbench).toContainText("范围车位");
  await expect(workbench).toContainText("¥2,400.00");
  await workbench.getByTestId("confirm-parking-billing-generate").click();
  await page.locator(".uni-modal__btn_primary").click();
  await expect(workbench).toContainText("生成完成");
  await expect(workbench).toContainText("2 张");

  const layout = page.getByTestId("parking-layout");
  await layout.getByRole("listitem", { name: /A-001，空位，未登记/ }).click();
  const spaceDetail = page.getByTestId("parking-space-detail");
  const billing = page.getByTestId("parking-billing-section");
  await expect(billing).toContainText("草稿");
  await billing.getByText("编辑", { exact: true }).click();
  await billing.locator(".app-field", { hasText: "应缴金额" }).locator("input").fill("1250.00");
  await billing.locator(".app-field", { hasText: "减免金额" }).locator("input").fill("50.00");
  await billing.getByTestId("submit-parking-billing-operation").click();
  await expect(billing).toContainText("应付");
  await expect(billing).toContainText("¥1200.00");
  await waitForToastToClose(page);

  const issueResponse = page.waitForResponse((response) =>
    response.url().endsWith("/api/v1/billing/parking-bills/actions/issue") &&
    response.status() === 200,
  );
  await workbench.getByText("继续核对并发布", { exact: true }).click();
  await expect(workbench).toContainText("发布范围已核对");
  await expect(workbench).toContainText("2 张待发布");
  await workbench.getByTestId("confirm-parking-billing-issue").click();
  await page.locator(".uni-modal__btn_primary").click();
  await issueResponse;
  await expect(workbench).toContainText("发布完成");
  await expect(billing).toContainText("欠费");
  await expect(layout.getByRole("listitem", { name: /A-001，欠费，未登记/ })).toBeVisible();

  await billing.getByText("登记缴费", { exact: true }).click();
  await billing.locator(".app-field", { hasText: "本次缴费" }).locator("input").fill("400.00");
  const chooserPromise = page.waitForEvent("filechooser");
  await billing.getByTestId("choose-parking-payment-proof").click();
  const chooser = await chooserPromise;
  await chooser.setFiles("../backend/.data/h5-e2e-fixtures/payment-proof-valid.png");
  await expect(billing).toContainText("payment-proof-valid.png");
  await billing.getByTestId("submit-parking-billing-operation").click();
  await expect(billing).toContainText("¥400.00");
  await expect(billing).toContainText("¥800.00");
  await expect(layout.getByRole("listitem", { name: /A-001，欠费，未登记/ })).toBeVisible();
  await waitForToastToClose(page);

  await billing.getByText("登记缴费", { exact: true }).click();
  await expect(billing.locator(".app-field", { hasText: "本次缴费" }).locator("input")).toHaveValue("800.00");
  await billing.getByTestId("submit-parking-billing-operation").click();
  await expect(billing).toContainText("已缴清");
  await expect(layout.getByRole("listitem", { name: /A-001，空位，未登记/ })).toBeVisible();
  await waitForToastToClose(page);

  await billing.getByText("缴费流水", { exact: true }).click();
  await expect(billing.locator(".payment-row")).toHaveCount(2);
  await billing.getByText("撤销", { exact: true }).first().click();
  await billing.locator(".app-field", { hasText: "撤销原因" }).locator("input").fill("录入金额有误");
  await billing.getByTestId("submit-parking-billing-operation").click();
  await expect(billing).toContainText("欠费");
  await expect(billing).toContainText("冲正");
  await expect(billing).toContainText("录入金额有误");
  await expect(layout.getByRole("listitem", { name: /A-001，欠费，未登记/ })).toBeVisible();

  for (const viewport of [
    { width: 320, height: 740 },
    { width: 390, height: 844 },
    { width: 844, height: 390 },
    { width: 1440, height: 900 },
  ]) {
    await page.setViewportSize(viewport);
    await expect(spaceDetail).toBeVisible();
    await expect(billing).toBeVisible();
    await expect(workbench).toBeVisible();
    const visibleColumns = await layout.locator(".parking-layout-grid").evaluate(
      (element) => getComputedStyle(element).gridTemplateColumns.split(" ").length,
    );
    expect(visibleColumns).toBe(5);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(1);
  }
});

test("专业版负责人完成车位水电计费、凭证、冲正、更正与换表", async ({ page }) => {
  test.setTimeout(120_000);
  await loginAs(page, "负责人（专业版）", "锦云府（演示）");
  await openParking(page);
  await page.getByTestId("open-parking-batch-create").click();
  await fillField(page, "台账名称", `H5 车位水电台账 ${Date.now()}`);
  await fillField(page, "车位数量", "1");
  await page.getByTestId("generate-parking-preview").click();
  await expect(page.getByTestId("parking-preview-result")).toContainText("共 1 个车位");
  await page.getByTestId("confirm-parking-ledger").click();

  const detail = page.getByTestId("parking-ledger-detail");
  await openLedgerSettings(detail);
  await detail.getByText("启用台账", { exact: true }).click();
  await waitForToastToClose(page);
  const layout = page.getByTestId("parking-layout");
  await layout.getByRole("listitem", { name: /A-001，空位，未登记/ }).click();
  const spaceDetail = page.getByTestId("parking-space-detail");
  await spaceDetail.getByText("水电表计", { exact: true }).first().click();

  const utilities = page.getByTestId("utilities-section");
  await expect(utilities).toBeVisible();
  await utilities.getByText("电表", { exact: true }).click();
  await page.getByTestId("create-utility-meter").click();
  let operation = page.getByTestId("utility-operation");
  await fillField(operation, "表号", "H5-P-E-001");
  await fillField(operation, "安装日期", "2026-08-13");
  await fillField(operation, "初始读数", "50.000");
  await page.getByTestId("submit-utility-operation").click();
  await expect(page.getByTestId("current-meter-number")).toHaveText("H5-P-E-001");
  await waitForToastToClose(page);

  await utilities.getByText("录入读数", { exact: true }).click();
  operation = page.getByTestId("utility-operation");
  await fillField(operation, "账单年度", "2026");
  await fillField(operation, "账单月份", "8");
  await fillField(operation, "本期读数", "60.000");
  await fillField(operation, "单价", "0.8000");
  await fillField(operation, "到期日", "2026-08-31");
  await page.getByTestId("submit-utility-operation").click();
  await waitForToastToClose(page);

  let record = utilities.locator(".utility-record", { hasText: "2026年8月" }).first();
  await expect(record).toContainText("草稿");
  await record.getByText("计算", { exact: true }).click();
  await expect(record).toContainText("已计算");
  await expect(record).toContainText("¥8.00");
  await waitForToastToClose(page);
  await record.getByText("发布", { exact: true }).click();
  await page.locator(".uni-modal__btn_primary").click();
  await expect(record).toContainText("已发布");
  await expect(record).toContainText("未缴 ¥8.00");
  await waitForToastToClose(page);

  await record.getByText("缴费", { exact: true }).click();
  operation = page.getByTestId("utility-operation");
  await fillField(operation, "本次缴费（元）", "3.00");
  const chooserPromise = page.waitForEvent("filechooser");
  await page.getByTestId("choose-utility-payment-proof").click();
  await (await chooserPromise).setFiles(`${fixtureDir}/payment-proof-valid.png`);
  await expect(operation).toContainText("payment-proof-valid.png");
  await page.getByTestId("submit-utility-operation").click();
  await expect(record).toContainText("已缴 ¥3.00");
  await expect(record).toContainText("未缴 ¥5.00");
  await waitForToastToClose(page);

  await record.getByText("流水", { exact: true }).click();
  operation = page.getByTestId("utility-operation");
  await expect(operation).toContainText("¥3.00");
  const proofDownload = page.waitForResponse(
    (response) =>
      response.url().includes("/api/v1/utility-payment-proofs/") &&
      response.url().endsWith("/content") &&
      response.status() === 200,
  );
  await operation.getByTestId("open-utility-payment-proof").click();
  await proofDownload;
  await page.keyboard.press("Escape");

  await operation.getByText("冲正", { exact: true }).click();
  await fillField(page.getByTestId("utility-operation"), "冲正原因", "车位电费现金登记有误");
  await page.getByTestId("submit-utility-operation").click();
  await expect(page.getByTestId("utility-operation")).toContainText("-3.00");
  await waitForToastToClose(page);
  await page.getByTestId("utility-operation").getByText("取消", { exact: true }).click();
  await expect(record).toContainText("已缴 ¥0.00");

  await record.getByText("更正", { exact: true }).click();
  operation = page.getByTestId("utility-operation");
  await fillField(operation, "本期读数", "61.000");
  await fillField(operation, "更正原因", "现场复核后修正车位电表读数");
  await page.getByTestId("submit-utility-operation").click();
  await waitForToastToClose(page);
  const correction = utilities.locator(".utility-record", { hasText: "草稿" }).first();
  await expect(correction).toContainText("61.000");
  await correction.getByText("计算", { exact: true }).click();
  await waitForToastToClose(page);
  const calculated = utilities.locator(".utility-record", { hasText: "已计算" }).first();
  await calculated.getByText("发布", { exact: true }).click();
  await page.locator(".uni-modal__btn_primary").click();
  await expect(utilities.locator(".utility-record", { hasText: "已发布" }).first())
    .toContainText("61.000");
  await waitForToastToClose(page);

  await page.getByTestId("replace-utility-meter").click();
  operation = page.getByTestId("utility-operation");
  await fillField(operation, "新表号", "H5-P-E-002");
  await fillField(operation, "旧表终止读数", "61.000");
  await fillField(operation, "新表初始读数", "0.000");
  await fillField(operation, "换表原因", "车位电表计划更换");
  await page.getByTestId("submit-utility-operation").click();
  await expect(page.getByTestId("current-meter-number")).toHaveText("H5-P-E-002");

  for (const viewport of [
    { width: 320, height: 740 },
    { width: 390, height: 844 },
    { width: 844, height: 390 },
    { width: 1440, height: 900 },
  ]) {
    await page.setViewportSize(viewport);
    await expect(spaceDetail).toBeVisible();
    await expect(utilities).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(1);
  }
});

test("基础版负责人由服务端拒绝车位能力", async ({ page }) => {
  const denied = page.waitForResponse(
    (response) =>
      new URL(response.url()).pathname === "/api/v1/parking-ledgers" &&
      response.status() === 403,
  );
  await loginAs(page, "负责人（基础版）", "安和家园（基础版演示）");
  await openParking(page);
  const response = await denied;
  expect((await response.json()).error.code).toBe("ENTITLEMENT_REQUIRED");
  await expect(page.getByText("车位能力不可用", { exact: true })).toBeVisible();
  await expect(page.getByText("当前套餐未开放车位台账操作权限", { exact: true })).toBeVisible();
});
