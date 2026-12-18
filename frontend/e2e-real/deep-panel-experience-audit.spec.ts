import { expect, test, type Locator, type Page } from "@playwright/test";

import manifestData from "../../backend/.data/h5-demo-manifest.json";

type H5DemoManifest = {
  rooms: Record<string, string>;
};

const manifest = manifestData as H5DemoManifest;

const auditViewports = [
  { width: 320, height: 740 },
  { width: 390, height: 844 },
  { width: 844, height: 390 },
] as const;

async function loginAsOwner(page: Page) {
  await page.goto("/#/pages/auth/login/index");
  await expect(page.getByText("本地开发会话", { exact: true })).toBeVisible();
  await page.locator("uni-checkbox .uni-checkbox-input").click();
  await page.getByText("以该身份登录", { exact: true }).click();
  await expect(page.getByText("选择当前工作小区", { exact: true })).toBeVisible();
  await page.locator(".scope-row", { hasText: "锦云府（演示）" }).click();
  await expect(page.getByText("楼栋管理", { exact: true }).first()).toBeVisible();
}

async function openRoute(page: Page, route: string, title: string) {
  const targetHash = `#${route}`;
  await page.goto(`/${targetHash}`);
  await expect(page.getByText(title, { exact: true }).first()).toBeVisible();
  await expect(page.locator(".app-state--loading")).toHaveCount(0, { timeout: 15_000 });
}

async function openParkingOverview(page: Page) {
  await openRoute(page, "/pages/parking/index", "车位管理");
  const spaceDetail = page.getByTestId("parking-space-detail");
  if (await spaceDetail.isVisible().catch(() => false)) {
    await spaceDetail.getByLabel("关闭车位详情").click();
  }
  const ledgerDetail = page.getByTestId("parking-ledger-detail");
  if (await ledgerDetail.isVisible().catch(() => false)) {
    await ledgerDetail.getByLabel("关闭车位台账详情").click();
  }
}

type RuntimeControl = {
  element: string;
  name: string;
  requiresName: boolean;
  width: number;
  height: number;
  centerDelta: number | null;
};

async function collectRuntimeControls(container: Locator): Promise<RuntimeControl[]> {
  return container
    .locator(
      [
        "button:visible",
        "uni-button:visible",
        "uni-input:visible",
        "uni-textarea:visible",
        "select:visible",
        '[role="button"]:visible',
        '[role="switch"]:visible',
        "uni-picker:visible",
        "uni-checkbox:visible",
      ].join(", "),
    )
    .evaluateAll((elements) => {
      const unique = [...new Set(elements)];
      return unique
        .filter((element) => {
          const style = getComputedStyle(element);
          const rect = element.getBoundingClientRect();
          return (
            style.visibility !== "hidden" &&
            style.display !== "none" &&
            style.pointerEvents !== "none" &&
            rect.width > 0 &&
            rect.height > 0 &&
            element.getAttribute("aria-hidden") !== "true"
          );
        })
        .map((element) => {
          const rect = element.getBoundingClientRect();
          const nestedInput = element.querySelector("input, textarea") as
            | HTMLInputElement
            | HTMLTextAreaElement
            | null;
          const name = (
            element.getAttribute("aria-label") ??
            element.getAttribute("title") ??
            nestedInput?.placeholder ??
            nestedInput?.value ??
            element.textContent ??
            ""
          )
            .replace(/\s+/g, " ")
            .trim()
            .slice(0, 80);
          const directTextNode = [...element.childNodes].find(
            (node) => node.nodeType === Node.TEXT_NODE && node.textContent?.trim(),
          );
          let centerDelta: number | null = null;
          if (directTextNode && (element.tagName === "BUTTON" || element.tagName === "UNI-BUTTON")) {
            const range = document.createRange();
            range.selectNodeContents(directTextNode);
            const textRect = range.getBoundingClientRect();
            centerDelta = textRect.y + textRect.height / 2 - (rect.y + rect.height / 2);
          }
          return {
            element: `${element.tagName.toLowerCase()}.${[...element.classList].join(".")}`,
            name,
            requiresName:
              element.tagName === "BUTTON" ||
              element.tagName === "UNI-BUTTON" ||
              element.getAttribute("role") === "button" ||
              element.getAttribute("role") === "switch",
            width: Number(rect.width.toFixed(1)),
            height: Number(rect.height.toFixed(1)),
            centerDelta: centerDelta === null ? null : Number(centerDelta.toFixed(1)),
          };
        });
    });
}

type DeepState = {
  name: string;
  open: (page: Page) => Promise<Locator>;
  dialog?: boolean;
  containerPersistsOnEscape?: boolean;
};

const deepStates: DeepState[] = [
  {
    name: "新增小区",
    open: async (page) => {
      await openRoute(page, "/pages/building/index", "楼栋管理");
      await page.getByTestId("open-community-menu").click();
      await page.getByTestId("open-community-create").click();
      return page.getByTestId("community-editor");
    },
  },
  {
    name: "小区管理",
    open: async (page) => {
      await openRoute(page, "/pages/building/index", "楼栋管理");
      await page.getByTestId("open-community-menu").click();
      await page.getByTestId("open-community-manager").click();
      return page.getByTestId("community-manager");
    },
  },
  {
    name: "新建商铺",
    dialog: true,
    open: async (page) => {
      await openRoute(page, "/pages/shop/index", "商铺管理");
      await page.getByText("新建商铺", { exact: true }).first().click();
      return page.locator(".shop-panel");
    },
  },
  {
    name: "商铺主体操作",
    dialog: true,
    open: async (page) => {
      await openRoute(page, "/pages/shop/index", "商铺管理");
      await page.locator(".shop-row", { hasText: "A101" }).click();
      const panel = page.locator(".shop-panel");
      await expect(panel.getByText("主体关系", { exact: true })).toBeVisible();
      await page.getByTestId("create-shop-subject").click();
      return panel;
    },
  },
  {
    name: "车位批量创建",
    open: async (page) => {
      await openParkingOverview(page);
      await page.getByTestId("open-parking-batch-create").click();
      return page.getByTestId("parking-preview-editor");
    },
  },
  {
    name: "车位台账详情",
    open: async (page) => {
      await openParkingOverview(page);
      await page.locator(".parking-ledger-row").first().click();
      return page.getByTestId("parking-ledger-detail");
    },
  },
  {
    name: "车位主体操作",
    open: async (page) => {
      await openParkingOverview(page);
      await page.locator(".parking-ledger-row").first().click();
      const detail = page.getByTestId("parking-ledger-detail");
      await expect(detail).toBeVisible();
      await detail.locator(".parking-space-card").first().click();
      const space = page.getByTestId("parking-space-detail");
      await expect(space).toBeVisible();
      await space.getByRole("region", { name: "使用主体" }).getByText("新建主体", { exact: true }).click();
      return space;
    },
  },
  {
    name: "统计导出创建",
    open: async (page) => {
      await openRoute(page, "/pages/statistics/index", "经营数据");
      const toggle = page.getByTestId("create-export-toggle");
      await expect(toggle).toBeEnabled({ timeout: 15_000 });
      await toggle.click();
      return page.getByTestId("export-create-panel");
    },
  },
  {
    name: "邀请高级设置",
    containerPersistsOnEscape: true,
    open: async (page) => {
      await openRoute(page, "/pages/profile/members/index", "成员与权限");
      await page.getByTestId("member-invite-open").click();
      await expect(page.getByTestId("member-invite-sheet")).toBeVisible();
      await page.locator("uni-button.invite-settings-toggle").click();
      return page.locator(".invite-form");
    },
  },
  {
    name: "成员权限编辑",
    open: async (page) => {
      await openRoute(page, "/pages/profile/members/index", "成员与权限");
      await page.locator(".record-row--member").filter({ has: page.getByText("管理", { exact: true }) }).first().getByText("管理", { exact: true }).click();
      return page.locator(".member-editor");
    },
  },
  {
    name: "群组高级资产范围",
    open: async (page) => {
      await openRoute(page, "/pages/profile/groups/index", "我的群组");
      await page.locator(".group-row").first().getByText("配置", { exact: true }).click();
      const editor = page.getByTestId("group-editor");
      await editor.locator("uni-button.advanced-toggle").click();
      return editor;
    },
  },
  {
    name: "角色高级权限",
    open: async (page) => {
      await openRoute(page, "/pages/profile/roles/index", "角色与权限");
      await page.getByText("新建角色", { exact: true }).click();
      const editor = page.locator(".role-editor");
      await editor.locator("uni-button.permission-toggle").click();
      return editor;
    },
  },
  {
    name: "户号主体创建",
    open: async (page) => {
      await openRoute(page, `/pages/building-extra/room/index?room_id=${manifest.rooms["jinyun-b1-u1-f1-101"]}`, "户号主体");
      await page.getByTestId("create-subject").click();
      return page.locator(".subjects-section .operation-panel");
    },
  },
  {
    name: "户号车辆创建",
    open: async (page) => {
      await openRoute(page, `/pages/building-extra/room/index?room_id=${manifest.rooms["jinyun-b1-u1-f1-101"]}`, "户号主体");
      await page.getByTestId("create-vehicle").click();
      return page.locator(".vehicles-section .operation-panel");
    },
  },
  {
    name: "物业费账单创建",
    open: async (page) => {
      await openRoute(page, `/pages/building-extra/room/index?room_id=${manifest.rooms["jinyun-b1-u1-f1-101"]}`, "户号主体");
      const billing = page.getByTestId("billing-section");
      await billing.getByText("生成账单", { exact: true }).click();
      return billing.locator(".billing-operation");
    },
  },
  {
    name: "水电表计操作",
    open: async (page) => {
      await openRoute(page, `/pages/building-extra/room/index?room_id=${manifest.rooms["jinyun-b1-u1-f1-101"]}`, "户号主体");
      await page.getByTestId("replace-utility-meter").click();
      return page.getByTestId("utility-operation");
    },
  },
];

test("OWNER 深层操作状态满足移动体验基线", async ({ page }) => {
  test.setTimeout(480_000);
  page.setDefaultTimeout(10_000);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await loginAsOwner(page);

  const failures: Array<{
    state: string;
    viewport: string;
    type: "overflow" | "panel-bounds" | "unnamed" | "undersized" | "off-center" | "escape" | "dialog-name" | "dialog-focus";
    details: unknown;
  }> = [];

  for (const viewport of auditViewports) {
    await page.setViewportSize(viewport);
    for (const state of deepStates) {
      await test.step(`${viewport.width}x${viewport.height} · ${state.name}`, async () => {
        const container = await state.open(page);
        await expect(container, `${state.name} 应打开`).toBeVisible();

        const viewportLabel = `${viewport.width}x${viewport.height}`;
        const pageOverflow = await page.evaluate(
          () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
        );
        if (pageOverflow > 1) {
          failures.push({ state: state.name, viewport: viewportLabel, type: "overflow", details: pageOverflow });
        }

        const bounds = await container.boundingBox();
        if (!bounds || bounds.x < -1 || bounds.x + bounds.width > viewport.width + 1) {
          failures.push({ state: state.name, viewport: viewportLabel, type: "panel-bounds", details: bounds });
        }

        const controls = await collectRuntimeControls(container);
        const unnamed = controls.filter((item) => item.requiresName && !item.name);
        if (unnamed.length) {
          failures.push({ state: state.name, viewport: viewportLabel, type: "unnamed", details: unnamed.slice(0, 10) });
        }

        const undersized = controls.filter((item) => item.width < 44 || item.height < 44);
        if (undersized.length) {
          failures.push({ state: state.name, viewport: viewportLabel, type: "undersized", details: undersized.slice(0, 10) });
        }

        const offCenter = controls.filter((item) => item.centerDelta !== null && Math.abs(item.centerDelta) > 2);
        if (offCenter.length) {
          failures.push({ state: state.name, viewport: viewportLabel, type: "off-center", details: offCenter.slice(0, 10) });
        }

        const ariaEscape = container.locator('[aria-label*="关闭"]:visible').first();
        const textEscape = container
          .locator("button:visible, uni-button:visible")
          .filter({ hasText: /关闭|取消|收起/ })
          .first();
        const hasEscape =
          (await ariaEscape.isVisible().catch(() => false)) ||
          (await textEscape.isVisible().catch(() => false));
        if (!hasEscape) {
          failures.push({ state: state.name, viewport: viewportLabel, type: "escape", details: "缺少可见关闭、取消或收起操作" });
        }

        if (state.dialog) {
          const role = await container.getAttribute("role");
          const label = await container.getAttribute("aria-label");
          const labelledBy = await container.getAttribute("aria-labelledby");
          if (role !== "dialog" || (!label && !labelledBy)) {
            failures.push({ state: state.name, viewport: viewportLabel, type: "dialog-name", details: { role, label, labelledBy } });
          }
          const focusInside = await container.evaluate((element) => {
            const active = document.activeElement;
            return Boolean(active && (active === element || element.contains(active)));
          });
          if (!focusInside) {
            failures.push({ state: state.name, viewport: viewportLabel, type: "dialog-focus", details: "打开后焦点未进入对话区" });
          }
        }

        if (hasEscape) {
          const escapeControl = (await ariaEscape.isVisible().catch(() => false))
            ? ariaEscape
            : textEscape;
          await escapeControl.click();
          if (!state.containerPersistsOnEscape) {
            await container.waitFor({ state: "hidden", timeout: 5_000 });
          }
        }
      });
    }
  }

  expect(
    failures.map((failure) => {
      const details = Array.isArray(failure.details)
        ? failure.details
            .map((item) => {
              const control = item as RuntimeControl;
              return `${control.name || control.element}[${control.width}x${control.height}]`;
            })
            .join(", ")
        : typeof failure.details === "string"
          ? failure.details
          : JSON.stringify(failure.details);
      return `${failure.viewport} · ${failure.state} · ${failure.type}: ${details}`;
    }),
  ).toEqual([]);
});
