import { describe, expect, it } from "vitest";

import { parkingLedgerFormTitle } from "@/pages/parking-extra/ledger-form/title";

describe("parking ledger form title", () => {
  it("uses 新增车库 when creating", () => {
    expect(parkingLedgerFormTitle("create")).toBe("新增车库");
  });

  it("keeps 编辑车库 when editing", () => {
    expect(parkingLedgerFormTitle("edit")).toBe("编辑车库");
  });
});
