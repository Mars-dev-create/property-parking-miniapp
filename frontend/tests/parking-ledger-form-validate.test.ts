import { describe, expect, it } from "vitest";

import { validateParkingLedgerDraft } from "@/pages/parking-extra/ledger-form/validate";
import ledgerForm from "@/pages/parking-extra/ledger-form/index.vue?raw";

const namedDraft = {
  ledgerName: "地上",
  floors: [] as const,
};

const completeDraft = {
  ledgerName: "地下停车场",
  floors: [{ floorNo: "B1", zones: [{ zoneCode: "A", count: 20 }] }],
};

describe("parking ledger form validation", () => {
  it("allows renaming an existing ledger when floors were not loaded", () => {
    expect(validateParkingLedgerDraft(namedDraft, "edit")).toBeNull();
  });

  it("still requires a name when editing", () => {
    expect(validateParkingLedgerDraft({ ledgerName: "  ", floors: [] }, "edit")).toBe(
      "请填写车库名称",
    );
  });

  it("still requires floors when creating a ledger", () => {
    expect(validateParkingLedgerDraft(namedDraft, "create")).toBe("至少保留一个有效楼层");
    expect(validateParkingLedgerDraft(completeDraft, "create")).toBeNull();
  });

  it("服务端判定（同小区楼层/区域已设置）走弹窗，不只是顶部 inline 提示", () => {
    // 顶部的 inline 提示在长表单里常常已经滚出视野，冲突必须弹出来才看得到
    expect(ledgerForm).toContain("showOperationError");
    const saveBlock = ledgerForm.slice(ledgerForm.indexOf("async function save()"));
    expect(saveBlock).toMatch(/catch \(error\)[\s\S]*?showOperationError\(message\)/);
  });
});
