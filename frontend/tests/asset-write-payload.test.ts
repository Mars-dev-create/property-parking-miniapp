import { describe, expect, it, vi } from "vitest";

import type { ApiRequester } from "@/api/transport";
import { ApiAssetRepository } from "@/repositories/assets/api";
import { SHOP_BATCH_MAX, shopNoRange } from "@/pages/shop/model";

function success<T>(data: T) {
  return { data, meta: { request_id: "asset-test" } };
}

const scope = { tenantId: "tenant-1", communityId: "community-1" } as never;

const spaceDto = {
  space_id: "space-1",
  space_no: "B1-001",
  floor_label: "B1",
  zone_name: "A",
  position_order: 3,
  space_type: "normal",
  charging_enabled: false,
  mechanical_level: null,
  usage_type: "owner_use",
  // 服务层返回里这些字段是给页面展示用的，写入不接受
  occupancy_status: "occupied",
  asset_status: "active",
  version: 4,
};

describe("车位写入的版本与字段", () => {
  it("保存车位用表单带来的版本，且只提交后端接受的字段", async () => {
    const send = vi.fn().mockImplementation(async ({ path }: { path: string }) => {
      if (path.startsWith("/parking-ledgers?")) {
        return success({ items: [{ ledger_id: "ledger-1" }], next_cursor: null });
      }
      if (path.includes("/layout")) {
        return success({ items: [{ space_id: "space-1" }], next_cursor: null });
      }
      return success({ space: spaceDto, ledger: { ledger_id: "ledger-1" } });
    });
    const repository = new ApiAssetRepository(scope, send as unknown as ApiRequester);

    await repository.saveParkingSpace("space-1", {
      spaceNo: "B1-002",
      floorNo: "B1",
      zoneCode: "A",
      positionOrder: 4,
      version: 9,
    });

    const patch = send.mock.calls.find((call) => call[0]?.method === "PATCH")?.[0];
    expect(patch).toBeTruthy();
    expect(patch.data).toEqual({
      version: 9,
      space_no: "B1-002",
      floor_label: "B1",
      zone_name: "A",
      position_order: 4,
    });
    // 派生投影不能再混进写请求
    expect(patch.data).not.toHaveProperty("occupancy_status");
    expect(patch.data).not.toHaveProperty("owner_summary");
    expect(patch.data).not.toHaveProperty("note");
  });

  it("登记缴费带账单版本，第二次缴费与冲正才不会被 409 挡下", async () => {
    const send = vi
      .fn()
      .mockResolvedValueOnce(
        success({
          payment: {
            payment_id: "payment-1",
            bill_id: "bill-1",
            amount: "100.00",
            method: "cash",
            paid_at: "2026-10-06T02:00:00Z",
            source: "manual",
            status: "succeeded",
            reason: null,
          },
          bill: { bill_id: "bill-1", version: 3 },
          idempotency_replayed: false,
        }),
      )
      .mockResolvedValueOnce(
        success({
          payment: {
            payment_id: "payment-2",
            bill_id: "bill-1",
            amount: "-100.00",
            method: "cash",
            paid_at: "2026-10-06T02:05:00Z",
            source: "reversal",
            status: "succeeded",
            reason: "管理员冲正",
          },
          bill: { bill_id: "bill-1", version: 4 },
          idempotency_replayed: false,
        }),
      );
    const repository = new ApiAssetRepository(scope, send as unknown as ApiRequester);

    await repository.recordParkingPayment("bill-1", {
      version: 3,
      amountCents: 10000,
      method: "cash",
      paidAt: "2026-10-06T02:00:00Z",
      reason: "小程序人工登记",
      idempotencyKey: "key-1",
    });
    await repository.reverseParkingPayment("payment-1", "管理员冲正", "key-2", 4);

    const paymentCall = send.mock.calls[0]?.[0];
    expect(paymentCall.data.version).toBe(3);
    expect(paymentCall.data.version).not.toBe(1);
    const reverseCall = send.mock.calls[1]?.[0];
    expect(reverseCall.data.bill_version).toBe(4);
    expect(reverseCall.data.bill_version).not.toBe(1);
  });
});

describe("商铺批量创建上限", () => {
  it("输入超过 50 间时按 50 截断，与页面文案一致", () => {
    const numbers = shopNoRange({
      mode: "numeric",
      startNo: "101",
      step: "1",
      letter: "A",
      count: "100",
    });
    expect(numbers).toHaveLength(SHOP_BATCH_MAX);
    expect(numbers[0]).toBe("101");
    expect(numbers[numbers.length - 1]).toBe("150");
  });
});
