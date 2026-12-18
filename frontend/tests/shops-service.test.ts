import { beforeEach, describe, expect, it, vi } from "vitest";

import { request } from "@/api/request";
import { upload } from "@/api/upload";
import {
  bindShopSubject,
  createShop,
  deleteShop,
  getShop,
  getShopAggregate,
  listShops,
  listShopFiles,
  listShopSubjects,
  shopImageContentPath,
  unbindShopImage,
  unbindShopSubject,
  updateShop,
  updateShopSubject,
  uploadShopImage,
} from "@/services/shops";

vi.mock("@/api/request", () => ({ request: vi.fn() }));
vi.mock("@/api/upload", () => ({ upload: vi.fn() }));

describe("shops service", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(request).mockResolvedValue({ data: {}, meta: { request_id: "shops-1" } });
    vi.mocked(upload).mockResolvedValue({ data: {}, meta: { request_id: "shops-upload-1" } });
  });

  it("uses aggregate, subject reuse and governed image contracts", async () => {
    const newSubject = {
      subject_type: "individual" as const,
      individual_name: "虚构产权人",
      organization_name: null,
      credit_code: null,
      contacts: [],
      note: null,
    };

    await getShopAggregate("shop/1");
    await listShopSubjects("shop/1", true);
    await bindShopSubject("shop/1", {
      subject: newSubject,
      relation_type: "owner",
      is_primary: true,
      source: "manual",
    });
    await updateShopSubject("shop/1", "binding/1", {
      version: 1,
      relation_type: "operator",
      is_primary: false,
    });
    await unbindShopSubject("shop/1", "binding/1", {
      version: 2,
      reason: "关系登记错误",
    });
    await listShopFiles("shop/1");
    await uploadShopImage("shop/1", "/tmp/shop.png");
    await unbindShopImage("shop/1", "file-binding/1", {
      version: 1,
      reason: "图片已过期",
    });

    expect(vi.mocked(request).mock.calls.map(([options]) => options)).toEqual([
      { path: "/shops/shop%2F1/aggregate" },
      { path: "/shops/shop%2F1/subjects?include_history=true" },
      {
        path: "/shops/shop%2F1/subjects",
        method: "POST",
        data: {
          subject: newSubject,
          relation_type: "owner",
          is_primary: true,
          source: "manual",
        },
      },
      {
        path: "/shops/shop%2F1/subjects/binding%2F1",
        method: "PATCH",
        data: { version: 1, relation_type: "operator", is_primary: false },
      },
      {
        path: "/shops/shop%2F1/subjects/binding%2F1",
        method: "DELETE",
        data: { version: 2, reason: "关系登记错误" },
      },
      { path: "/shops/shop%2F1/files" },
      {
        path: "/shops/shop%2F1/files/file-binding%2F1",
        method: "DELETE",
        data: { version: 1, reason: "图片已过期" },
      },
    ]);
    expect(upload).toHaveBeenCalledWith({
      path: "/shops/shop%2F1/files",
      filePath: "/tmp/shop.png",
    });
    expect(shopImageContentPath("shop/1", "file/1")).toBe(
      "/shops/shop%2F1/files/file%2F1/content",
    );
  });

  it("encodes scoped filters without leaking undefined values", async () => {
    await listShops({
      building_id: "building/1",
      operation_status: "leased",
      business_type: "service",
      keyword: "A 101",
      cursor: "shop-next",
      page_size: 50,
    });

    expect(request).toHaveBeenCalledWith({
      path:
        "/shops?building_id=building%2F1&operation_status=leased&business_type=service&keyword=A%20101&cursor=shop-next&page_size=50",
    });
  });

  it("uses governed shop CRUD and lifecycle contracts", async () => {
    const input = {
      building_id: null,
      shop_no: "A101",
      name: "老王社区便利店",
      floor_no: 1,
      area_sqm: "88.50",
      business_type: "retail" as const,
      operation_status: "self_operated" as const,
      contact_name: "王建国",
      contact_phone: "13800138000",
      business_hours: "09:00-22:00",
      address: "1 层 A101 铺",
      remark: null,
    };

    await createShop(input);
    await getShop("shop/1");
    await updateShop("shop/1", { version: 1, area_sqm: "90.00" });
    await deleteShop("shop/1", { version: 1 });

    expect(vi.mocked(request).mock.calls.map(([options]) => options)).toEqual([
      { path: "/shops", method: "POST", data: input },
      { path: "/shops/shop%2F1" },
      {
        path: "/shops/shop%2F1",
        method: "PATCH",
        data: { version: 1, area_sqm: "90.00" },
      },
      {
        path: "/shops/shop%2F1",
        method: "DELETE",
        data: { version: 1 },
      },
    ]);
  });
});
