import { expect, test, type Page, type Route } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const evidenceDirectory = path.resolve(
  process.cwd(),
  "../harness/evidence/runs/PHASE-1M-D/ui",
);

const ids = {
  room: "33333333-3333-4333-8333-333333333333",
  building: "11111111-1111-4111-8111-111111111111",
  unit: "22222222-2222-4222-8222-222222222222",
  tenant: "44444444-4444-4444-8444-444444444444",
  community: "55555555-5555-4555-8555-555555555555",
  vehicle1: "66666666-6666-4666-8666-666666666661",
  vehicle2: "66666666-6666-4666-8666-666666666662",
  vehicle3: "66666666-6666-4666-8666-666666666663",
  binding1: "77777777-7777-4777-8777-777777777771",
  binding2: "77777777-7777-4777-8777-777777777772",
  binding3: "77777777-7777-4777-8777-777777777773",
};

type PlateColor = "blue" | "yellow" | "green" | "white" | "black" | "other";
type VehicleType = "small_car" | "large_car" | "motorcycle" | "other";
type RelationType = "resident" | "tenant" | "visitor" | "other";

type Vehicle = {
  vehicle_id: string;
  tenant_id: string;
  display_plate_number: string;
  full_plate_number: string | null;
  plate_color: PlateColor;
  vehicle_type: VehicleType;
  brand: string | null;
  status: "active";
  version: number;
};

type Binding = {
  binding_id: string;
  room_id: string;
  vehicle: Vehicle;
  relation_type: RelationType;
  source: "manual";
  status: "active";
  started_at: string;
  ended_at: null;
  version: number;
  idempotency_replayed: boolean;
};

function evidencePath(fileName: string): string {
  fs.mkdirSync(evidenceDirectory, { recursive: true });
  return path.join(evidenceDirectory, fileName);
}

async function saveEvidence(page: Page, fileName: string, fullPage = true) {
  if (fullPage) {
    await page.evaluate(() => window.scrollTo(0, 0));
  }
  await page.screenshot({
    path: evidencePath(fileName),
    fullPage,
    animations: "disabled",
  });
}

async function waitForToastToClose(page: Page) {
  const toast = page.locator(".uni-toast");
  if (await toast.count()) {
    await expect(toast).toBeHidden({ timeout: 5_000 });
  }
}

async function expectNoHorizontalOverflow(page: Page) {
  await expect
    .poll(() =>
      page.evaluate(
        () => document.documentElement.scrollWidth <= document.documentElement.clientWidth,
      ),
    )
    .toBe(true);
}

function success(data: unknown, requestId: string) {
  return JSON.stringify({ data, meta: { request_id: requestId } });
}

function apiError(status: number, code: string, message: string, requestId: string) {
  return {
    status,
    contentType: "application/json",
    body: JSON.stringify({
      error: { code, message, request_id: requestId, details: {} },
    }),
  };
}

function vehicle(
  vehicleId: string,
  displayPlate: string,
  fullPlate: string,
  options: Partial<Pick<Vehicle, "plate_color" | "vehicle_type" | "brand">> = {},
): Vehicle {
  return {
    vehicle_id: vehicleId,
    tenant_id: ids.tenant,
    display_plate_number: displayPlate,
    full_plate_number: fullPlate,
    plate_color: options.plate_color ?? "blue",
    vehicle_type: options.vehicle_type ?? "small_car",
    brand: options.brand ?? "测试车辆",
    status: "active",
    version: 1,
  };
}

function binding(
  bindingId: string,
  item: Vehicle,
  relationType: RelationType,
): Binding {
  return {
    binding_id: bindingId,
    room_id: ids.room,
    vehicle: item,
    relation_type: relationType,
    source: "manual",
    status: "active",
    started_at: "2026-08-11T02:00:00Z",
    ended_at: null,
    version: 1,
    idempotency_replayed: false,
  };
}

function maskedBindings(items: Binding[]): Binding[] {
  return items.map((item) => ({
    ...item,
    vehicle: { ...item.vehicle, full_plate_number: null },
  }));
}

function roomDetail(status: "active" | "inactive" = "active") {
  return {
    room_id: ids.room,
    tenant_id: ids.tenant,
    community_id: ids.community,
    building_id: ids.building,
    building_name: "迎宾 1号楼",
    unit_id: ids.unit,
    unit_no: 1,
    unit_name: "1单元",
    floor_no: 2,
    room_no: "01A",
    display_name: "2-01A",
    status,
    version: 3,
    area_sqm: "98.50",
    living_status: "long_stay",
    room_tags: ["重点关注"],
    usage_purpose: "self_use",
  };
}

async function enableDevelopmentPreview(page: Page) {
  await page.goto("/#/pages/auth/login/index");
  await page.getByText("进入功能预览", { exact: true }).click();
  await expect(page.getByTestId("community-workbench")).toBeVisible();
}

async function openRoom(page: Page) {
  await page.evaluate((roomId) => {
    window.location.hash = `#/pages/building-extra/room/index?room_id=${roomId}`;
  }, ids.room);
  await page.waitForURL(new RegExp(`pages/building-extra/room/index\\?room_id=${ids.room}`));
  await expect(page.getByText("户号车辆", { exact: true })).toBeVisible();
}

async function routeBase(page: Page, status: "active" | "inactive" = "active") {
  await page.route(/\/api\/v1\/buildings(?:\?.*)?$/, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: success({ items: [], total: 0 }, "ui-vehicle-buildings"),
    });
  });
  await page.route(`**/api/v1/rooms/${ids.room}`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: success(roomDetail(status), "ui-vehicle-room"),
    });
  });
  await page.route(`**/api/v1/rooms/${ids.room}/people`, async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: success({ room_id: ids.room, items: [], total: 0 }, "ui-vehicle-people-empty"),
    });
  });
}

async function reopenRoomWithFreshApp(page: Page) {
  await enableDevelopmentPreview(page);
  await openRoom(page);
}

test.describe("Phase 1M-D 户号车辆 UI 验收", () => {
  test("新建、显式完整车牌、冲突、复用和解除形成闭环", async ({ page }) => {
    const vehicles: Binding[] = [
      binding(
        ids.binding1,
        vehicle(ids.vehicle1, "测A***01", "测A00001", { brand: "测试牌照 一号车" }),
        "resident",
      ),
    ];

    await routeBase(page);
    await page.route("**/api/v1/vehicles/actions/search", async (route) => {
      const url = new URL(route.request().url());
      expect(route.request().method()).toBe("POST");
      expect(url.search).toBe("");
      const payload = route.request().postDataJSON();
      expect(payload).toMatchObject({ page_size: 20 });
      expect(payload).not.toHaveProperty("page");
      if (payload.plate_number !== undefined) {
        expect(payload.plate_number).toBe("测C00003");
      }
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: success(
          {
            items: [
              {
                vehicle: {
                  ...vehicle(ids.vehicle3, "测C***03", "测C00003", {
                    plate_color: "green",
                    brand: "测试复用车辆",
                  }),
                  full_plate_number: null,
                },
                room_labels: ["迎宾 1号楼 1单元 3-03"],
              },
            ],
            next_cursor: null,
            has_more: false,
          },
          "ui-vehicle-search",
        ),
      });
    });
    await page.route(`**/api/v1/rooms/${ids.room}/vehicles*`, async (route) => {
      const request = route.request();
      const url = new URL(request.url());
      if (request.method() === "POST") {
        const payload = request.postDataJSON();
        if (payload.vehicle) {
          if (payload.vehicle.plate_number === "测A00001") {
            await route.fulfill(
              apiError(
                409,
                "DUPLICATE_RESOURCE",
                "车牌已存在且不能在当前作用域直接复用",
                "ui-vehicle-duplicate",
              ),
            );
            return;
          }
          expect(payload).toEqual({
            vehicle: {
              plate_number: "粤B12345",
              plate_color: "blue",
              vehicle_type: "small_car",
              brand: "比亚迪 海豚",
            },
            relation_type: "resident",
            source: "manual",
          });
          const createdBinding = binding(
            ids.binding2,
            vehicle(ids.vehicle2, "粤B***45", "粤B12345", { brand: "比亚迪 海豚" }),
            "resident",
          );
          vehicles.push(createdBinding);
          await route.fulfill({
            status: 201,
            contentType: "application/json",
            body: success(createdBinding, "ui-vehicle-create"),
          });
          return;
        }
        expect(payload).toEqual({
          vehicle_id: ids.vehicle3,
          relation_type: "resident",
          source: "manual",
        });
        const existingBinding = binding(
          ids.binding3,
          vehicle(ids.vehicle3, "测C***03", "测C00003", {
            plate_color: "green",
            brand: "测试复用车辆",
          }),
          "resident",
        );
        vehicles.push(existingBinding);
        await route.fulfill({
          status: 201,
          contentType: "application/json",
          body: success(existingBinding, "ui-vehicle-bind-existing"),
        });
        return;
      }
      const includeSensitive = url.searchParams.get("include_sensitive") === "true";
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: success(
          {
            room_id: ids.room,
            items: includeSensitive ? vehicles : maskedBindings(vehicles),
            total: vehicles.length,
          },
          includeSensitive ? "ui-vehicle-sensitive" : "ui-vehicle-list",
        ),
      });
    });
    await page.route(`**/api/v1/rooms/${ids.room}/vehicles/*`, async (route) => {
      const bindingId = new URL(route.request().url()).pathname.split("/").pop();
      const target = vehicles.find((item) => item.binding_id === bindingId);
      expect(target).toBeTruthy();
      expect(route.request().method()).toBe("DELETE");
      expect(route.request().postDataJSON()).toEqual({
        version: target!.version,
        reason: "车辆已经迁出当前户号",
      });
      vehicles.splice(vehicles.indexOf(target!), 1);
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: success(
          {
            binding_id: target!.binding_id,
            room_id: ids.room,
            vehicle_id: target!.vehicle.vehicle_id,
            status: "inactive",
            ended_at: "2026-08-11T03:00:00Z",
            version: target!.version + 1,
            idempotency_replayed: false,
          },
          "ui-vehicle-unbind",
        ),
      });
    });

    await page.setViewportSize({ width: 390, height: 844 });
    await enableDevelopmentPreview(page);
    await openRoom(page);
    await expect(page.getByText("测A***01", { exact: true })).toBeVisible();
    await saveEvidence(page, "01-vehicles-default-masked-mobile-390.png");

    await page.getByTestId("create-vehicle").click();
    await page.getByTestId("vehicle-plate-field").locator("input").fill("粤b·12 345");
    await page.getByTestId("vehicle-brand-field").locator("input").fill(" 比亚迪   海豚 ");
    await saveEvidence(page, "02-create-vehicle-form-mobile-390.png");
    await page.getByTestId("submit-vehicle-operation").click();
    await expect(page.getByText("粤B***45", { exact: true })).toBeVisible();
    await expect(page.locator(".uni-toast")).toBeVisible();
    await saveEvidence(page, "03-create-vehicle-success-mobile-390.png");
    await waitForToastToClose(page);

    await page.getByTestId(`sensitive-vehicle-${ids.vehicle1}`).click();
    await expect(page.getByText("正在查看敏感资料", { exact: true })).toBeVisible();
    await expect(page.getByTestId("full-vehicle-plate")).toContainText("测A00001");
    await saveEvidence(page, "04-sensitive-vehicle-explicit-mobile-390.png");
    await page.locator(".operation-panel").getByText("关闭", { exact: true }).click();

    await page.getByTestId("create-vehicle").click();
    await page.getByTestId("vehicle-plate-field").locator("input").fill("测A00001");
    await page.getByTestId("submit-vehicle-operation").click();
    await expect(
      page.getByText("车牌已存在且不能在当前作用域直接复用", { exact: true }),
    ).toBeVisible();
    await saveEvidence(page, "05-vehicle-duplicate-conflict-mobile-390.png");
    await page.locator(".operation-panel").getByText("关闭", { exact: true }).click();

    await page.getByTestId("bind-existing-vehicle").click();
    const vehicleSearch = page.getByTestId("existing-vehicle-search");
    await vehicleSearch.locator("input").fill("测C00003");
    await vehicleSearch.getByText("搜索", { exact: true }).click();
    await expect(vehicleSearch.getByText("测C***03", { exact: true }).first()).toBeVisible();
    await vehicleSearch
      .getByRole("button")
      .filter({ hasText: "测C***03" })
      .click({ force: true });
    await expect(page.getByText("已选择车辆", { exact: true })).toBeVisible();
    await page.getByTestId("submit-vehicle-operation").click();
    await expect(page.getByText("测C***03", { exact: true })).toBeVisible();
    await saveEvidence(page, "06-bind-existing-vehicle-mobile-390.png");
    await waitForToastToClose(page);

    await page.getByTestId(`unbind-vehicle-${ids.vehicle3}`).click();
    await page
      .getByTestId("unbind-vehicle-reason-field")
      .locator("input")
      .fill("车辆已经迁出当前户号");
    await page.getByTestId("submit-vehicle-operation").click();
    await page.getByText("确认", { exact: true }).last().click();
    await expect(page.getByText("测C***03", { exact: true })).toHaveCount(0);
    await saveEvidence(page, "07-unbind-vehicle-success-mobile-390.png");
    await waitForToastToClose(page);

    await page.setViewportSize({ width: 320, height: 720 });
    await expectNoHorizontalOverflow(page);
    await saveEvidence(page, "08-vehicles-small-mobile-320.png");

    await page.setViewportSize({ width: 375, height: 812 });
    await expectNoHorizontalOverflow(page);
    await saveEvidence(page, "09-vehicles-standard-mobile-375.png");

    await page.setViewportSize({ width: 768, height: 1024 });
    await expectNoHorizontalOverflow(page);

    await page.setViewportSize({ width: 844, height: 390 });
    await expectNoHorizontalOverflow(page);
    await page.addStyleTag({ content: ".uni-page-head { display: none !important; }" });
    await page.locator(".vehicles-section").screenshot({
      path: evidencePath("10-vehicles-landscape-844x390.png"),
      animations: "disabled",
    });
  });

  test("车辆区覆盖 loading、empty、error 与 403", async ({ page }) => {
    await routeBase(page);
    let responseMode: "loading" | "empty" | "error" | "forbidden" = "loading";
    let releaseLoading: (() => void) | null = null;
    await page.route(`**/api/v1/rooms/${ids.room}/vehicles*`, async (route: Route) => {
      if (responseMode === "loading") {
        await new Promise<void>((resolve) => {
          releaseLoading = resolve;
        });
      }
      if (responseMode === "error") {
        await route.fulfill(
          apiError(500, "INTERNAL_ERROR", "车辆关系服务暂时不可用", "ui-vehicles-error"),
        );
        return;
      }
      if (responseMode === "forbidden") {
        await route.fulfill(
          apiError(403, "PERMISSION_DENIED", "当前角色没有车辆查看权限", "ui-vehicles-403"),
        );
        return;
      }
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: success({ room_id: ids.room, items: [], total: 0 }, "ui-vehicles-empty"),
      });
    });

    await page.setViewportSize({ width: 390, height: 844 });
    await enableDevelopmentPreview(page);
    await openRoom(page);
    await expect(page.getByText("正在加载户号车辆", { exact: true })).toBeVisible();
    await saveEvidence(page, "11-vehicles-loading-mobile-390.png");

    responseMode = "empty";
    releaseLoading?.();
    await expect(page.getByText("尚未登记户号车辆", { exact: true })).toBeVisible();
    await saveEvidence(page, "12-vehicles-empty-mobile-390.png");

    responseMode = "error";
    await reopenRoomWithFreshApp(page);
    await expect(page.getByText("户号车辆加载失败", { exact: true })).toBeVisible();
    await saveEvidence(page, "13-vehicles-error-mobile-390.png");

    responseMode = "forbidden";
    await page.getByLabel("户号车辆").getByText("重新加载", { exact: true }).click();
    await expect(page.getByText("无权查看户号车辆", { exact: true })).toBeVisible();
    await saveEvidence(page, "14-vehicles-no-permission-mobile-390.png");
  });

  test("停用户号保持车辆只读", async ({ page }) => {
    const readonlyVehicle = binding(
      ids.binding1,
      vehicle(ids.vehicle1, "测A***01", "测A00001"),
      "resident",
    );
    await routeBase(page, "inactive");
    await page.route(`**/api/v1/rooms/${ids.room}/vehicles*`, async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: success(
          { room_id: ids.room, items: maskedBindings([readonlyVehicle]), total: 1 },
          "ui-vehicles-readonly",
        ),
      });
    });

    await page.setViewportSize({ width: 390, height: 844 });
    await enableDevelopmentPreview(page);
    await openRoom(page);
    await expect(page.getByText("车辆关系只读", { exact: true })).toBeVisible();
    await expect(page.getByTestId("create-vehicle")).toHaveCount(0);
    await expect(page.getByTestId(`sensitive-vehicle-${ids.vehicle1}`)).toHaveCount(0);
    await expect(page.getByTestId(`unbind-vehicle-${ids.vehicle1}`)).toHaveCount(0);
    await saveEvidence(page, "15-vehicles-readonly-mobile-390.png");
  });
});
