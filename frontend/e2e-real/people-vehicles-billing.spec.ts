import { expect, test, type Locator, type Page } from "@playwright/test";

import manifestData from "../../backend/.data/h5-demo-manifest.json";

const fixtureDir = "../backend/.data/h5-e2e-fixtures";
const manifest = manifestData as { rooms: Record<string, string> };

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

async function fillField(container: Locator, label: string, value: string) {
  await container.locator(".app-field", { hasText: label }).locator("input").fill(value);
}

async function selectPickerOption(page: Page, picker: Locator, optionLabel: string) {
  const originalViewport = page.viewportSize() ?? { width: 390, height: 844 };
  await page.setViewportSize({
    width: 844,
    height: Math.max(originalViewport.height, 600),
  });
  await picker.click();
  await page
    .locator(".uni-picker-container:visible .uni-picker-select .uni-picker-item")
    .filter({ hasText: optionLabel })
    .click();
  await page.setViewportSize(originalViewport);
}

async function createActiveRoom(page: Page) {
  await page.goto("/#/pages/building-extra/create/index");
  const form = page.locator(".form-section");
  await fillField(form, "楼栋名称", "H5主体账单闭环楼");
  await fillField(form, "单元数", "1");
  await fillField(form, "默认每层户数", "1");
  await fillField(form, "起始楼层", "1");
  await fillField(form, "最高楼层", "2");
  await page.getByText("预览最终结构", { exact: true }).click();
  await expect(page.getByText("最终生成 2 个房屋或空间", { exact: true })).toBeVisible();
  await page.locator("uni-button.app-button").filter({ hasText: "创建楼栋" }).click();
  await expect(page.getByText("H5主体账单闭环楼", { exact: true }).first()).toBeVisible();
  await page.locator("uni-button.building-row", { hasText: "H5主体账单闭环楼" }).click();
  await expect(page.getByText("H5主体账单闭环楼", { exact: true }).first()).toBeVisible();

  await page.locator("uni-button.app-button").filter({ hasText: /^启用$/ }).click();
  await page.locator("uni-button.app-button").filter({ hasText: "启用楼栋" }).click();
  await page.locator(".uni-modal__btn_primary").click();
  await expect(page.getByText("启用", { exact: true }).first()).toBeVisible();

  await page.locator("uni-button.room-cell").first().click();
  await expect(page.getByText("户号主体", { exact: true })).toBeVisible();
  const roomForm = page.locator(".room-form");
  await fillField(roomForm, "建筑面积", "96.00");
  await page.getByText("保存户号资料", { exact: true }).click();
  await expect(roomForm.locator(".app-field", { hasText: "建筑面积" }).locator("input"))
    .toHaveValue("96.00");
}

async function createActiveBatchBillingBuilding(page: Page) {
  await page.goto("/#/pages/building-extra/create/index");
  const form = page.locator(".form-section");
  await fillField(form, "楼栋名称", "H5批量物业费工作台楼");
  await fillField(form, "单元数", "1");
  await fillField(form, "默认每层户数", "2");
  await fillField(form, "起始楼层", "1");
  await fillField(form, "最高楼层", "1");
  await page.getByText("预览最终结构", { exact: true }).click();
  await expect(page.getByText("最终生成 2 个房屋或空间", { exact: true })).toBeVisible();
  await page.locator("uni-button.app-button").filter({ hasText: "创建楼栋" }).click();
  await page.locator("uni-button.building-row", { hasText: "H5批量物业费工作台楼" }).click();
  await page.locator("uni-button.app-button").filter({ hasText: /^启用$/ }).click();
  await page.locator("uni-button.app-button").filter({ hasText: "启用楼栋" }).click();
  await page.locator(".uni-modal__btn_primary").click();
  await expect(page.getByText("启用", { exact: true }).first()).toBeVisible();
}

async function createIndividualSubject(
  page: Page,
  input: { name: string; phone: string; role: "主业主" | "共同业主" | "租户" | "联系人" },
) {
  await page.getByTestId("create-subject").click();
  await page.getByTestId("subject-name-field").locator("input").fill(input.name);
  await page.getByTestId("subject-phone-field-0").locator("input").fill(input.phone);
  await page.getByTestId("subject-note-field").locator("input").fill("H5 虚构自然人主体");
  const rolePicker = page
    .locator(".operation-panel .app-select", { hasText: "户号角色" })
    .locator("uni-picker");
  await selectPickerOption(page, rolePicker, input.role);
  await page.getByTestId("submit-subjects-operation").click();
  const row = page.locator(".subject-row", { hasText: input.name });
  await expect(row).toBeVisible();
  await expect(row).toContainText("自然人");
  await expect(row).toContainText(input.role);
}

async function bindExistingSubject(page: Page) {
  await page.getByTestId("bind-existing-subject").click();
  const search = page.getByTestId("existing-subject-search");
  await search.locator("input").fill("林晓安");
  await search.locator("uni-button.app-search__button").click();
  const result = search.locator("uni-button.app-search__result", { hasText: "林晓安" });
  await expect(result).toBeVisible();
  await result.click();
  await page.getByTestId("submit-subjects-operation").click();
  await expect(page.locator(".subject-row", { hasText: "林晓安" })).toBeVisible();
}

async function createOrganizationOperator(page: Page) {
  const organizationName = "虚构锦云商业运营有限公司";
  const creditCode = "91350211M000100Y43";
  await page.getByTestId("create-subject").click();
  await page.getByTestId("subject-type-organization").click();
  await page.getByTestId("subject-organization-name-field").locator("input").fill(organizationName);
  await page.getByTestId("subject-credit-code-field").locator("input").fill(creditCode);
  await page.getByTestId("subject-phone-field-0").locator("input").fill("13800007105");
  await page.getByTestId("subject-note-field").locator("input").fill("H5 虚构企业经营主体");
  const rolePicker = page
    .locator(".operation-panel .app-select", { hasText: "户号角色" })
    .locator("uni-picker");
  await selectPickerOption(page, rolePicker, "经营者");
  await page.getByTestId("submit-subjects-operation").click();

  const row = page.locator(".subject-row", { hasText: organizationName });
  await expect(row).toBeVisible();
  await expect(row).toContainText("企业主体");
  await expect(row).toContainText("经营者");
  await expect(row).not.toContainText("主业主");
  await expect(row).toContainText("9135**********0Y43");
  await expect(row).not.toContainText(creditCode);

  await row.getByText("完整资料", { exact: true }).click();
  await expect(page.getByTestId("subject-credit-code-field").locator("input"))
    .toHaveValue(creditCode);
  await page.getByTestId("submit-subjects-operation").click();
  await expect(page.locator(".subjects-section .operation-panel")).toBeHidden();
  return { organizationName, creditCode, testId: await row.getAttribute("data-testid") };
}

async function reuseOrganizationInSecondRoom(
  page: Page,
  organization: { organizationName: string; creditCode: string; testId: string | null },
) {
  await page.goBack();
  await expect(page.getByText("H5主体账单闭环楼", { exact: true }).first()).toBeVisible();
  await page.locator("uni-button.room-cell").nth(1).click();
  await expect(page.getByText("户号主体", { exact: true })).toBeVisible();

  await page.getByTestId("bind-existing-subject").click();
  const searchModePicker = page
    .locator(".subjects-section .operation-panel .app-select", { hasText: "搜索方式" })
    .locator("uni-picker");
  await expect(searchModePicker).not.toHaveAttribute("disabled");
  await selectPickerOption(page, searchModePicker, "按信用代码");
  const search = page.getByTestId("existing-subject-search");
  await search.locator("input").fill(organization.creditCode);
  await search.locator("uni-button.app-search__button").click();
  const result = search.locator("uni-button.app-search__result", {
    hasText: organization.organizationName,
  });
  await expect(result).toBeVisible();
  await result.click();
  const rolePicker = page
    .locator(".subjects-section .operation-panel .app-select", { hasText: "户号角色" })
    .locator("uni-picker");
  await selectPickerOption(page, rolePicker, "经营者");
  await page.getByTestId("submit-subjects-operation").click();

  const row = page.locator(".subject-row", { hasText: organization.organizationName });
  await expect(row).toBeVisible();
  await expect(row).toContainText("经营者");
  await expect(row).not.toContainText("主业主");
  expect(await row.getAttribute("data-testid")).toBe(organization.testId);
}

async function createAndReuseVehicles(page: Page) {
  await page.getByTestId("create-vehicle").click();
  await page.getByTestId("vehicle-plate-field").locator("input").fill("粤 B-8H5A2");
  await page.getByTestId("vehicle-brand-field").locator("input").fill("虚构测试车型");
  await page.getByTestId("submit-vehicle-operation").click();

  const createdRow = page.locator(".vehicle-row", { hasText: "虚构测试车型" });
  await expect(createdRow).toBeVisible();
  await expect(createdRow).not.toContainText("粤B8H5A2");
  await createdRow.getByText("完整车牌", { exact: true }).click();
  await expect(page.getByTestId("full-vehicle-plate")).toContainText("粤B8H5A2");
  await page.locator(".operation-panel").getByText("关闭", { exact: true }).click();

  await page.getByTestId("bind-existing-vehicle").click();
  const search = page.getByTestId("existing-vehicle-search");
  await search.locator("input").fill("京AD01001");
  await search.locator("uni-button.app-search__button").click();
  const result = search.locator("uni-button.app-search__result", {
    hasText: "演示新能源车",
  });
  await expect(result).toBeVisible();
  await result.click();
  await page.getByTestId("submit-vehicle-operation").click();
  await expect(page.locator(".vehicle-row", { hasText: "演示新能源车" })).toBeVisible();
}

async function completeBillingCycle(page: Page) {
  const billing = page.getByTestId("billing-section");
  await billing.getByText("生成账单", { exact: true }).click();
  const operation = billing.locator(".billing-operation");
  await fillField(operation, "固定金额（元）", "1200.00");
  await fillField(operation, "减免金额（元）", "0.00");
  await page.getByTestId("submit-billing-operation").click();

  const bill = billing.locator(".bill-row").first();
  await expect(bill).toContainText("草稿");
  await bill.getByText("编辑", { exact: true }).click();
  await fillField(operation, "应缴金额（元）", "1300.00");
  await fillField(operation, "减免金额（元）", "100.00");
  await fillField(operation, "到期日", "2026-11-30");
  await page.getByTestId("submit-billing-operation").click();
  await expect(bill).toContainText("应缴 ¥1300.00");
  await expect(bill).toContainText("减免 ¥100.00");

  await bill.getByText("发布", { exact: true }).click();
  await expect(bill).toContainText("待缴");

  await bill.getByText("登记缴费", { exact: true }).click();
  await fillField(operation, "本次缴费（元）", "400.00");
  await page.getByTestId("submit-billing-operation").click();
  await expect(bill).toContainText("部分缴费");
  await expect(bill).toContainText("已缴¥400.00");

  await bill.getByText("登记缴费", { exact: true }).click();
  await fillField(operation, "本次缴费（元）", "800.00");
  const chooser = page.waitForEvent("filechooser");
  await page.getByTestId("choose-payment-proof").click();
  await (await chooser).setFiles(`${fixtureDir}/payment-proof-valid.png`);
  await expect(operation).toContainText("payment-proof-valid.png");
  const proofUpload = page.waitForResponse(
    (response) =>
      response.url().includes("/billing/payment-proofs") &&
      response.request().method() === "POST",
  );
  await page.getByTestId("submit-billing-operation").click();
  expect((await proofUpload).status()).toBe(201);
  await expect(bill).toContainText("已缴清");
  await expect(bill).toContainText("已缴¥1200.00");

  await bill.getByText("缴费流水", { exact: true }).click();
  const partialPayment = bill.locator(".payment-row", { hasText: "¥400.00" });
  await expect(partialPayment).toBeVisible();
  await partialPayment.getByText("撤销", { exact: true }).click();
  await fillField(operation, "撤销原因", "银行流水登记错误");
  await page.getByTestId("submit-billing-operation").click();
  await expect(bill).toContainText("部分缴费");
  await expect(bill).toContainText("已缴¥800.00");
  await expect(bill.locator(".payment-row", { hasText: "¥-400.00" })).toContainText("冲正");
}

test("主体、车辆、物业费、缴费凭证和冲正形成真实 H5 闭环", async ({ page }) => {
  test.setTimeout(120_000);
  await loginOwner(page);
  await createActiveRoom(page);

  await createIndividualSubject(page, { name: "虚构主业主甲", phone: "13800007101", role: "主业主" });
  await createIndividualSubject(page, { name: "虚构共同业主乙", phone: "13800007102", role: "共同业主" });
  await createIndividualSubject(page, { name: "虚构租户丙", phone: "13800007103", role: "租户" });
  await createIndividualSubject(page, { name: "虚构联系人丁", phone: "13800007104", role: "联系人" });

  const firstOwner = page.locator(".subject-row", { hasText: "虚构主业主甲" });
  await expect(firstOwner).not.toContainText("13800007101");
  await firstOwner.getByText("完整资料", { exact: true }).click();
  await expect(page.getByTestId("subject-phone-field-0").locator("input"))
    .toHaveValue("+8613800007101");
  await page.getByTestId("submit-subjects-operation").click();
  await expect(page.locator(".subjects-section .operation-panel")).toBeHidden();

  const replacementOwner = page.locator(".subject-row", { hasText: "虚构共同业主乙" });
  await replacementOwner.getByText("调整角色", { exact: true }).click();
  await selectPickerOption(
    page,
    page.locator(".subjects-section .operation-panel .app-select", {
      hasText: "新的户号角色",
    }).locator("uni-picker"),
    "主业主",
  );
  await page.getByTestId("submit-subjects-operation").click();
  await page.locator(".uni-modal__btn_primary").click();
  await expect(replacementOwner).toContainText("主业主");
  await expect(firstOwner).toContainText("共同业主");

  await bindExistingSubject(page);
  const organization = await createOrganizationOperator(page);
  await createAndReuseVehicles(page);
  await completeBillingCycle(page);
  await reuseOrganizationInSecondRoom(page, organization);
});

test("楼栋物业费工作台按整栋批量生成并连续原子发布", async ({ page }) => {
  test.setTimeout(90_000);
  await loginOwner(page);
  await createActiveBatchBillingBuilding(page);

  const workbench = page.getByTestId("building-billing-workbench");
  await expect(workbench).toContainText("年度物业费");

  await page.setViewportSize({ width: 390, height: 844 });
  const closedHeadingLayout = await workbench
    .locator(".billing-workbench__heading")
    .evaluate((heading) => {
      const copy = heading.querySelector<HTMLElement>(".billing-workbench__heading-copy");
      const actions = heading.querySelector<HTMLElement>(".billing-workbench__heading-actions");
      const title = heading.querySelector<HTMLElement>(".billing-workbench__title");
      if (!copy || !actions || !title) {
        throw new Error("物业费工作台标题结构缺失");
      }
      const titleRect = title.getBoundingClientRect();
      return {
        headingDirection: getComputedStyle(heading).flexDirection,
        actionsDirection: getComputedStyle(actions).flexDirection,
        copyWidth: copy.getBoundingClientRect().width,
        titleWidth: titleRect.width,
        titleHeight: titleRect.height,
      };
    });
  expect(closedHeadingLayout.headingDirection).toBe("column");
  expect(closedHeadingLayout.actionsDirection).toBe("row");
  expect(closedHeadingLayout.copyWidth).toBeGreaterThan(240);
  expect(closedHeadingLayout.titleWidth).toBeGreaterThan(
    closedHeadingLayout.titleHeight * 2,
  );

  await workbench.getByText("批量生成", { exact: true }).click();
  await expect(workbench.locator(".scope-option", { hasText: "整栋" })).toContainText("2 户");
  await expect(workbench.locator(".scope-option", { hasText: "1单元" })).toContainText("2 户");

  const pricingPicker = workbench.locator(".app-select", { hasText: "计价方式" }).locator("uni-picker");
  await selectPickerOption(page, pricingPicker, "按建筑面积");
  await workbench.getByText("预检生成范围", { exact: true }).click();
  await expect(workbench.getByText("发现需要处理的户号", { exact: true })).toBeVisible();
  await expect(workbench).toContainText("缺少面积");
  await expect(workbench.locator("uni-button.issue-row")).toHaveCount(2);

  await selectPickerOption(page, pricingPicker, "每户固定金额");
  await fillField(workbench, "每户应缴（元）", "980.00");
  await fillField(workbench, "每户减免（元）", "80.00");
  await workbench.getByText("预检生成范围", { exact: true }).click();
  await expect(workbench.getByText("范围核对通过", { exact: true })).toBeVisible();
  await expect(workbench).toContainText("预计应收");
  await expect(workbench).toContainText("¥1,800.00");

  for (const viewport of [
    { width: 320, height: 740 },
    { width: 375, height: 812 },
    { width: 390, height: 844 },
    { width: 844, height: 390 },
    { width: 1440, height: 900 },
  ]) {
    await page.setViewportSize(viewport);
    const overflow = await workbench.evaluate((element) =>
      element.scrollWidth - element.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(1);
  }

  await workbench.getByText("确认生成 2 张草稿", { exact: true }).click();
  await page.locator(".uni-modal__btn_primary").click();
  await expect(workbench.getByText("生成完成", { exact: true })).toBeVisible();
  await expect(workbench).toContainText("2 张");
  await expect(workbench).toContainText("¥1,800.00");
  await expect(page.locator("uni-button.room-cell").first()).toContainText("草稿");

  await workbench.getByText("继续核对并发布", { exact: true }).click();
  await expect(workbench.getByText("发布范围已核对", { exact: true })).toBeVisible();
  await expect(workbench).toContainText("2 张待发布");
  await expect(workbench.locator(".issue-status-grid__primary")).toContainText("2");
  await expect(workbench).toContainText("发布后应收");
  await expect(workbench).toContainText("¥1,800.00");

  for (const viewport of [
    { width: 320, height: 740 },
    { width: 375, height: 812 },
    { width: 390, height: 844 },
    { width: 844, height: 390 },
    { width: 1440, height: 900 },
  ]) {
    await page.setViewportSize(viewport);
    const overflow = await workbench.evaluate((element) =>
      element.scrollWidth - element.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(1);
  }

  await workbench.getByText("确认发布 2 张草稿", { exact: true }).click();
  await page.locator(".uni-modal__btn_primary").click();
  await expect(workbench.getByText("发布完成", { exact: true })).toBeVisible();
  await expect(workbench).toContainText("2026 年物业费已生效");
  await expect(page.locator("uni-button.room-cell").first()).toContainText("待缴");
});

test("户号主体企业表单在手机、横屏和桌面无横向溢出", async ({ page }) => {
  await loginOwner(page);
  await page.goto(
    `/#/pages/building-extra/room/index?room_id=${encodeURIComponent(
      manifest.rooms["jinyun-b1-u1-f1-101"],
    )}`,
  );
  await expect(page.getByText("户号主体", { exact: true })).toBeVisible();
  await page.getByTestId("create-subject").click();
  await page.getByTestId("subject-type-organization").click();
  await expect(page.getByTestId("subject-credit-code-field")).toBeVisible();

  for (const viewport of [
    { width: 320, height: 740 },
    { width: 390, height: 844 },
    { width: 844, height: 390 },
    { width: 1440, height: 900 },
  ]) {
    await page.setViewportSize(viewport);
    const overflow = await page.evaluate(() => ({
      document:
        document.documentElement.scrollWidth - document.documentElement.clientWidth,
      subjects: (() => {
        const section = document.querySelector<HTMLElement>(".subjects-section");
        return section ? section.scrollWidth - section.clientWidth : Number.POSITIVE_INFINITY;
      })(),
    }));
    expect(overflow.document).toBeLessThanOrEqual(1);
    expect(overflow.subjects).toBeLessThanOrEqual(1);
  }
});
