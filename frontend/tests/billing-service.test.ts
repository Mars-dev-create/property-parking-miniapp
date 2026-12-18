import { beforeEach, describe, expect, it, vi } from "vitest";
import { request } from "@/api/request";
import {
  generateParkingBills,
  generatePropertyBills,
  generateShopBill,
  previewParkingBills,
  previewPropertyBills,
  recordPayment,
  voidBill,
  type GeneratePropertyBillsInput,
} from "@/services/billing";

vi.mock("@/api/request", () => ({ request: vi.fn() }));

describe("billing service", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(request).mockResolvedValue({ data: {}, meta: { request_id: "test" } });
  });

  it("previews and generates property bills directly", async () => {
    const input: GeneratePropertyBillsInput = {
      billing_period_start: "2026-01-01",
      billing_period_end: "2026-12-01",
      pricing_method: "fixed",
      fixed_amount: "1200.00",
      room_id: "room-1",
    };
    await previewPropertyBills(input);
    await generatePropertyBills(input);
    expect(request).toHaveBeenNthCalledWith(1, {
      path: "/billing/property-bills/actions/preview",
      method: "POST",
      data: input,
    });
    expect(request).toHaveBeenNthCalledWith(2, {
      path: "/billing/property-bills/actions/generate",
      method: "POST",
      data: input,
    });
  });

  it("generates shop and parking bills without issue workflow", async () => {
    const shopInput = {
      shop_id: "shop-1",
      billing_year: 2026,
      pricing_method: "fixed" as const,
      fixed_amount: "1200.00",
      due_date: "2026-12-31",
    };
    const parkingInput = {
      ledger_id: "ledger-1",
      billing_period_start: "2026-01-01",
      billing_period_end: "2026-12-31",
      fixed_amount: "1200.00",
      due_date: "2026-12-31",
    };
    await generateShopBill(shopInput);
    await previewParkingBills(parkingInput);
    await generateParkingBills(parkingInput);
    expect(request).toHaveBeenNthCalledWith(1, expect.objectContaining({
      path: "/billing/shop-bills/actions/generate",
    }));
    expect(request).toHaveBeenNthCalledWith(2, expect.objectContaining({
      path: "/billing/parking-bills/actions/preview",
    }));
  });

  it("supports payment and void actions", async () => {
    await recordPayment("bill-1", {
      version: 1,
      amount: "100.00",
      method: "cash",
      paid_at: "2026-08-11T10:00:00+08:00",
    });
    await voidBill("bill-1", { version: 2, reason: "计费错误" });
    expect(request).toHaveBeenNthCalledWith(1, expect.objectContaining({
      path: "/bills/bill-1/actions/record-payment",
    }));
    expect(request).toHaveBeenNthCalledWith(2, {
      path: "/bills/bill-1/actions/void",
      method: "POST",
      data: { version: 2, reason: "计费错误" },
    });
  });
});
