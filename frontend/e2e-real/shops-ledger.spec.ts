import { expect, test, type Locator, type Page } from "@playwright/test";

const fixtureDir = "../backend/.data/h5-e2e-fixtures";
const apiPrefix = "http://127.0.0.1:8000/api/v1";

async function agreeToPolicies(page: Page) {
  await page.locator("uni-checkbox .uni-checkbox-input").click();
}

async function selectPickerOption(page: Page, picker: Locator, optionLabel: string) {
  const originalViewport = page.viewportSize() ?? { width: 390, height: 844 };
  await page.setViewportSize({ width: 844, height: Math.max(originalViewport.height, 600) });
  await picker.click();
  await page
    .locator(".uni-picker-container:visible .uni-picker-select .uni-picker-item")
    .filter({ hasText: optionLabel })
    .click();
  await page.setViewportSize(originalViewport);
}

// uni-h5 `<picker mode="time">` renders a scroll-wheel: two `uni-picker-view-column`s
// positioned via transform. Each wheel event steps ±1, so we drive the exact delta.
async function selectTime(page: Page, picker: Locator, value: string) {
  const [hour, minute] = value.split(":").map(Number);
  await picker.click();
  const container = page.locator(".uni-picker-container:visible");
  await container.locator("uni-picker-view-column").first().waitFor({ state: "visible", timeout: 4000 });
  const columns = container.locator("uni-picker-view-column");
  const targets = [hour, minute];
  for (let columnIndex = 0; columnIndex < 2; columnIndex++) {
    const column = columns.nth(columnIndex);
    const content = column.locator(".uni-picker-view-content");
    const group = column.locator(".uni-picker-view-group");
    const current = await content.evaluate((element) => {
      const match = /translateY\((-?\d+)px\)/.exec(element.style.transform);
      return match ? Math.round(Math.abs(Number(match[1])) / 34) : 0;
    });
    const delta = targets[columnIndex] - current;
    const step = delta > 0 ? 120 : -120;
    for (let stepIndex = 0; stepIndex < Math.abs(delta); stepIndex++) {
      await group.dispatchEvent("wheel", { deltaY: step });
      await page.waitForTimeout(80);
    }
  }
  await page.waitForTimeout(300);
  await container.locator(".uni-picker-action-confirm").click();
  await page.waitForTimeout(200);
}

async function selectBusinessHours(page: Page, value: string) {
  const [start, end] = value.split("-");
  await page.getByTestId("shop-business-hours").click();
  await page.waitForTimeout(300);
  await selectTime(page, page.getByTestId("shop-hours-start"), start);
  await selectTime(page, page.getByTestId("shop-hours-end"), end);
  await page.getByTestId("shop-hours-confirm").click();
  await page.waitForTimeout(200);
}

async function loginAs(page: Page, persona: string, community: string) {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("本地开发会话", { exact: true })).toBeVisible();
  if (persona !== "负责人（专业版）") {
    await selectPickerOption(page, page.locator(".development-login uni-picker"), persona);
  }
  await agreeToPolicies(page);
  await page.getByText("以该身份登录", { exact: true }).click();
  // Login auto-binds the first available scope; only fresh/incomplete accounts
  // see the scope-selection gate. Handle both paths, then switch to the target
  // community via the dashboard chips when needed.
  const scopeGate = page.getByText("选择当前工作小区", { exact: true });
  if (await scopeGate.isVisible().catch(() => false)) {
    await page.locator(".scope-row", { hasText: community }).click();
  } else {
    const switcher = page.locator(".community-switcher").first();
    try {
      await expect(switcher).toBeVisible({ timeout: 5000 });
    } catch {
      // 单一小区的账号没有切换按钮；直接落到指定小区即可。
    }
    const chip = page.locator(".community-chip", { hasText: community });
    if ((await chip.count()) && !(await chip.locator("text=当前").count())) {
      await chip.click();
      await expect(chip).toContainText("当前", { timeout: 15_000 });
    }
  }
  await expect(page.getByText(community, { exact: true }).first()).toBeVisible();
}

async function openShops(page: Page) {
  await page.goto("/#/pages/shop/index");
  await expect(page.locator(".shop-page").first()).toBeVisible();
}

async function fillVisibleField(page: Page, label: string, value: string) {
  await page.locator(".app-field", { hasText: label }).locator("input").fill(value);
}

async function selectVerifiedShopOperation(page: Page) {
  await selectPickerOption(
    page,
    page.locator(".shop-panel .app-select", { hasText: "经营状态" }).locator("uni-picker"),
    "装修中",
  );
}

async function createActiveShop(page: Page, shopNo: string) {
  await page.getByText("新建商铺", { exact: true }).click();
  await fillVisibleField(page, "商户门牌号", shopNo);
  await fillVisibleField(page, "楼层", "3");
  await fillVisibleField(page, "面积（㎡）", "66.80");
  await selectVerifiedShopOperation(page);
  await page.getByText("创建并使用", { exact: true }).click();
  const card = page.locator(".shop-card", { hasText: shopNo });
  await expect(card).toContainText("装修中");
  await card.click();
  await expect(page.getByText("商铺负责人", { exact: true })).toBeVisible();
  return card;
}

// The 主体关系 section is now a collapsed card; it must be expanded before its
// actions can be clicked.
const ownerCard = (page: Page) => page.locator(".shop-info-card", { hasText: "商铺负责人" });

async function createShopSubject(
  page: Page,
  input: {
    name: string;
    phone: string;
    relation: "业主" | "租户" | "经营者" | "联系人";
    organization?: boolean;
    creditCode?: string;
  },
) {
  const ownerCardScope = ownerCard(page);
  const createButton = ownerCardScope.getByTestId("create-shop-subject");
  if (!(await createButton.isVisible())) {
    await page.getByTestId("shop-card-toggle-owner").click();
    await expect(createButton).toBeVisible();
  }
  await createButton.click();
  if (input.organization) {
    await ownerCardScope.getByTestId("shop-subject-type-organization").click();
    await ownerCardScope.getByTestId("shop-subject-organization-name").locator("input").fill(input.name);
    await ownerCardScope.getByTestId("shop-subject-credit-code").locator("input").fill(input.creditCode ?? "");
  } else {
    await ownerCardScope.getByTestId("shop-subject-name").locator("input").fill(input.name);
  }
  await ownerCardScope.getByTestId("shop-subject-phone").locator("input").fill(input.phone);
  const relationControl = page.locator(".operation-panel .app-select", { hasText: "身份" });
  if ((await relationControl.locator(".app-select__control").innerText()).trim() !== input.relation) {
    await selectPickerOption(page, relationControl.locator("uni-picker"), input.relation);
  }
  await ownerCardScope.getByTestId("submit-shop-subject-operation").click();
  const row = page.locator(".subject-row", { hasText: input.name });
  await expect(row).toBeVisible();
  await expect(row).toContainText(input.relation);
  return row;
}

test("专业版负责人完成商铺创建、筛选、商户信息编辑与多视口凭证", async ({ page }) => {
  await loginAs(page, "负责人（专业版）", "锦云府（演示）");
  await openShops(page);

  await expect(page.locator(".shop-card")).toHaveCount(4);
  await expect(page.locator(".shop-list")).toContainText("A101");

  const shopSummary = page.getByTestId("shop-summary");
  await expect(shopSummary).toBeVisible();
  await expect(shopSummary).toContainText("商铺总数");
  await expect(shopSummary).toContainText("出租率");
  await expect(shopSummary).toContainText("收缴率");
  await expect(shopSummary).toContainText("4");

  await page.getByText("新建商铺", { exact: true }).click();
  await expect(page.getByText("新建商铺", { exact: true }).last()).toBeVisible();
  await fillVisibleField(page, "商户门牌号", "T301");
  await fillVisibleField(page, "楼层", "3");
  await fillVisibleField(page, "面积（㎡）", "66.80");
  await fillVisibleField(page, "商铺名称", "验收测试便利店");
  await fillVisibleField(page, "联系人", "验收员");
  await fillVisibleField(page, "手机号", "13800138001");
  await selectBusinessHours(page, "09:00-21:00");
  await fillVisibleField(page, "详细地址", "3 层 T301 铺，近电梯口");
  await selectVerifiedShopOperation(page);
  await page
    .locator(".shop-textarea__control")
    .first()
    .locator("textarea")
    .fill("真实 H5 商铺闭环验收");
  await page.getByText("创建并使用", { exact: true }).click();
  const card = page.locator(".shop-card", { hasText: "T301" });
  await expect(card).toContainText("装修中");
  await expect(card).toContainText("验收测试便利店");
  await expect(card).toContainText("13800138001");
  await expect(card).toContainText("09:00-21:00");

  await page.getByText("筛选", { exact: true }).click();
  await page.locator(".shop-filter-sheet__input").fill("验收测试便利店");
  await page.getByText("应用筛选", { exact: true }).click();
  await expect(page.locator(".shop-card")).toHaveCount(1);

  await card.click();
  await fillVisibleField(page, "商铺名称", "验收测试便利店（改名）");
  await selectBusinessHours(page, "08:30-20:30");
  await page.getByText("保存修改", { exact: true }).click();
  await expect(page.getByText("商铺资料已更新", { exact: true })).toBeVisible();
  await expect(page.locator(".shop-card", { hasText: "T301" })).toContainText(
    "验收测试便利店（改名）",
  );
  await expect(page.locator(".shop-card", { hasText: "T301" })).toContainText("08:30-20:30");

  const evidence = [
    { width: 320, height: 740, name: "01-shops-small-mobile-320.png" },
    { width: 390, height: 844, name: "02-shops-mobile-390.png" },
    { width: 844, height: 390, name: "03-shops-landscape-844x390.png" },
    { width: 1440, height: 900, name: "04-shops-desktop-1440.png" },
  ];
  await page.getByText("筛选", { exact: true }).click();
  await page.getByText("清除", { exact: true }).click();
  for (const viewport of evidence) {
    await page.setViewportSize(viewport);
    await expect(page.locator(".shop-list")).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(1);
    await page.screenshot({
      path: `../harness/evidence/runs/NIGHT-13/ui/${viewport.name}`,
      fullPage: true,
    });
  }
});

test("基础版负责人由服务端拒绝商铺能力", async ({ page }) => {
  const denied = page.waitForResponse(
    (response) => response.url().includes("/api/v1/shops?") && response.status() === 403,
  );
  await loginAs(page, "负责人（基础版）", "安和家园（基础版演示）");
  await openShops(page);
  const response = await denied;
  expect((await response.json()).error.code).toBe("ENTITLEMENT_REQUIRED");
  await expect(page.getByText("商铺能力不可用", { exact: true })).toBeVisible();
  await expect(page.getByText("当前套餐未开放商铺台账操作权限", { exact: true })).toBeVisible();

  const requestHeaders = await response.request().allHeaders();
  const generate = await page.request.post(`${apiPrefix}/billing/shop-bills/actions/generate`, {
    headers: {
      Authorization: requestHeaders.authorization ?? "",
      "X-Tenant-ID": requestHeaders["x-tenant-id"] ?? "",
      "X-Community-ID": requestHeaders["x-community-id"] ?? "",
      "Idempotency-Key": crypto.randomUUID(),
    },
    data: {
      shop_id: crypto.randomUUID(),
      billing_year: new Date().getFullYear(),
      pricing_method: "fixed",
      fixed_amount: "1200.00",
      due_date: `${new Date().getFullYear()}-12-31`,
    },
  });
  expect(generate.status()).toBe(403);
  expect((await generate.json()).error.code).toBe("ENTITLEMENT_REQUIRED");
});

test("专业版负责人完成商铺费账单、缴费凭证、冲正与作废闭环", async ({ page }) => {
  test.setTimeout(120_000);
  const currentYear = new Date().getFullYear();
  await loginAs(page, "负责人（专业版）", "锦云府（演示）");
  await openShops(page);
  // 每次运行使用新的门牌号：同一账单年度只允许一张有效账单，避免遗留数据冲突
  await createActiveShop(page, `B${String(Date.now()).slice(-6)}`);

  await page.getByTestId("shop-card-toggle-fee").click();
  const billing = page.getByTestId("shop-billing-section");
  await expect(billing).toBeVisible();
  await expect(billing).not.toContainText("尚未生成商铺费账单");

  // 生成账单按「固定金额 × 月份数」立即生效为「待缴」：100.00 × 12 = ¥1,200.00
  await billing.getByText("生成账单", { exact: true }).click();
  const operation = billing.locator(".billing-operation");
  await fillVisibleField(page, "固定金额（元）", "100.00");
  await fillVisibleField(page, "减免金额（元）", "0.00");
  await page.getByTestId("submit-shop-billing-operation").click();

  // 账单行按设计稿默认收起操作：先点行展开，再点登记缴费。
  const bill = billing.locator(".bill-row", { hasText: `${currentYear}-` });
  await expect(bill).toContainText("待缴");
  await expect(bill).toContainText("应缴 ¥1,200.00");
  await bill.locator(".bill-row__main").click();

  await bill.getByText("登记缴费", { exact: true }).click();
  await fillVisibleField(page, "本次缴费（元）", "400.00");
  await page.getByTestId("submit-shop-billing-operation").click();
  await expect(bill).toContainText("部分缴");
  await expect(bill).toContainText("¥400.00");

  await bill.getByText("登记缴费", { exact: true }).click();
  await fillVisibleField(page, "本次缴费（元）", "800.00");
  const chooser = page.waitForEvent("filechooser");
  await page.getByTestId("choose-shop-payment-proof").click();
  await (await chooser).setFiles(`${fixtureDir}/payment-proof-valid.png`);
  await expect(operation).toContainText("payment-proof-valid.png");
  const proofUpload = page.waitForResponse(
    (paymentResponse) =>
      paymentResponse.url().includes("/billing/payment-proofs") &&
      paymentResponse.request().method() === "POST",
  );
  await page.getByTestId("submit-shop-billing-operation").click();
  expect((await proofUpload).status()).toBe(201);
  await expect(bill).toContainText("已缴");
  await expect(bill).toContainText("¥1,200.00");

  await bill.getByText("缴费流水", { exact: true }).click();
  const partialPayment = bill.locator(".payment-row", { hasText: "¥400.00" });
  await expect(partialPayment).toBeVisible();
  await partialPayment.getByText("撤销", { exact: true }).click();
  await fillVisibleField(page, "撤销原因", "银行流水登记错误");
  await page.getByTestId("submit-shop-billing-operation").click();
  await expect(bill).toContainText("部分缴");
  await expect(bill).toContainText("¥800.00");
  await expect(bill.locator(".payment-row", { hasText: "¥-400.00" })).toContainText("冲正");

  await billing.getByText("生成账单", { exact: true }).click();
  await fillVisibleField(page, "账单年度", String(currentYear + 1));
  await fillVisibleField(page, "固定金额（元）", "600.00");
  await page.getByTestId("submit-shop-billing-operation").click();
  const nextBill = billing.locator(".bill-row", { hasText: `${currentYear + 1}-` });
  await expect(nextBill).toContainText("待缴");
  await nextBill.locator(".bill-row__main").click();
  await nextBill.getByText("作废", { exact: true }).click();
  await fillVisibleField(page, "作废原因", "测试年度账单取消");
  await page.getByTestId("submit-shop-billing-operation").click();
  await expect(nextBill).toContainText("已作废");

  for (const viewport of [
    { width: 320, height: 740 },
    { width: 390, height: 844 },
    { width: 844, height: 390 },
  ]) {
    await page.setViewportSize(viewport);
    await expect(billing).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(1);
  }
});

test("专业版负责人完成商铺水电缴费、冲正、更正和换表闭环", async ({ page }) => {
  test.setTimeout(120_000);
  await loginAs(page, "负责人（专业版）", "锦云府（演示）");
  await openShops(page);
  await page.locator(".shop-card", { hasText: "A101" }).click();

  await page.getByTestId("shop-card-toggle-utility").click();
  const utilities = page.getByTestId("utilities-section");
  await expect(utilities).toBeVisible();
  await utilities.getByText("电表", { exact: true }).click();
  const seeded = utilities.locator(".utility-record", { hasText: "已生效" }).first();
  await expect(seeded).toContainText("未缴 ¥24.00");

  await seeded.getByText("缴费", { exact: true }).click();
  let operation = page.getByTestId("utility-operation");
  await fillVisibleField(page, "本次缴费（元）", "24.00");
  const chooser = page.waitForEvent("filechooser");
  await page.getByTestId("choose-utility-payment-proof").click();
  await (await chooser).setFiles(`${fixtureDir}/payment-proof-valid.png`);
  const proofUpload = page.waitForResponse(
    (response) =>
      response.url().includes("/utility-records/") &&
      response.url().endsWith("/payment-proofs") &&
      response.request().method() === "POST",
  );
  await page.getByTestId("submit-utility-operation").click();
  expect((await proofUpload).status()).toBe(201);
  await expect(seeded).toContainText("已缴 ¥24.00");
  await expect(seeded).toContainText("已缴");

  await seeded.getByText("流水", { exact: true }).click();
  operation = page.getByTestId("utility-operation");
  await expect(operation).toContainText("现金");
  await operation.getByText("冲正", { exact: true }).click();
  await fillVisibleField(page, "冲正原因", "商铺电费转账登记有误");
  await page.getByTestId("submit-utility-operation").click();
  await expect(page.getByTestId("utility-operation")).toContainText("-24.00");
  await page.getByTestId("utility-operation").getByText("取消", { exact: true }).click();
  await expect(seeded).toContainText("已缴 ¥0.00");

  await seeded.getByText("更正", { exact: true }).click();
  operation = page.getByTestId("utility-operation");
  await fillVisibleField(page, "本期读数", "81.000");
  await fillVisibleField(page, "更正原因", "复核后修正商铺电表读数");
  await page.getByTestId("submit-utility-operation").click();
  // 更正会直接生成一份「已生效」的新版记录，并隐藏被更正的旧版本
  const correctedVersion = utilities.locator(".utility-record", { hasText: "81.000" }).first();
  await expect(correctedVersion).toContainText("已生效");

  await page.getByTestId("replace-utility-meter").click();
  operation = page.getByTestId("utility-operation");
  await fillVisibleField(page, "新表号", "H5-E-A101-R");
  await fillVisibleField(page, "旧表终止读数", "81.000");
  await fillVisibleField(page, "新表初始读数", "0.000");
  await fillVisibleField(page, "换表原因", "商铺电表计划更换");
  await page.getByTestId("submit-utility-operation").click();
  await expect(page.getByTestId("current-meter-number")).toHaveText("H5-E-A101-R");
});

test("专业版负责人完成商铺主体与图片档案真实闭环", async ({ page }) => {
  test.setTimeout(90_000);
  await loginAs(page, "负责人（专业版）", "锦云府（演示）");
  await openShops(page);
  await createActiveShop(page, "SUBJ301");
  await expect(page.getByText("商铺负责人", { exact: true })).toBeVisible();
  await expect(page.getByText("图片档案", { exact: true })).toBeVisible();

  const ownerRow = await createShopSubject(page, {
    name: "虚构商铺产权人",
    phone: "13800007201",
    relation: "业主",
  });
  await expect(ownerRow).toContainText("主要");

  const operatorRow = await createShopSubject(page, {
    name: "虚构锦云商管有限公司",
    phone: "13800007202",
    relation: "经营者",
    organization: true,
    creditCode: "91310110MA1G8X2X3A",
  });
  await expect(operatorRow).toContainText("企业主体");
  await expect(operatorRow).toContainText("经营者");

  const chooser = page.waitForEvent("filechooser");
  await page.getByTestId("choose-shop-image").click();
  await (await chooser).setFiles(`${fixtureDir}/payment-proof-valid.png`);
  await expect(page.getByText("调整门头图", { exact: true })).toBeVisible();
  const uploadResponse = page.waitForResponse(
    (response) =>
      response.url().includes("/shops/") &&
      response.url().endsWith("/files") &&
      response.request().method() === "POST",
  );
  const imageContent = page.waitForResponse(
    (response) =>
      response.url().includes("/shops/") &&
      response.url().includes("/files/") &&
      response.url().endsWith("/content") &&
      response.request().method() === "GET",
  );
  await page.getByTestId("upload-shop-image").click();
  expect((await uploadResponse).status()).toBe(201);
  expect((await imageContent).status()).toBe(200);
  const fileRow = page.locator(".shop-file-tile.file-row").first();
  await expect(fileRow).toBeVisible();
  await expect(fileRow.locator(".shop-file-tile__image")).toBeVisible();
  await fileRow.locator(".shop-file-tile__image").click();
  await page.keyboard.press("Escape");

  await fileRow.locator("[data-testid^='delete-shop-image-']").click();
  await page.locator(".uni-modal__btn_primary").click();
  await expect(fileRow).toBeHidden();

  await ownerRow.getByText("解除", { exact: true }).click();
  await page.getByTestId("shop-subject-unbind-reason").locator("input").fill("产权关系登记错误");
  await page.getByTestId("submit-shop-subject-operation").click();
  await page.locator(".uni-modal__btn_primary").click();
  await expect(page.locator(".subject-row", { hasText: "虚构商铺产权人" })).toBeHidden();
  await expect(page.locator(".subject-row", { hasText: "虚构锦云商管有限公司" })).toBeVisible();
});
