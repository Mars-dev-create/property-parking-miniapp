import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it } from "vitest";

import { useParkingLedgerSignalStore } from "@/stores/parking-ledgers";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const layout = readFileSync(resolve(root, "src/pages/parking/layout/index.vue"), "utf8");
const form = readFileSync(
  resolve(root, "src/pages/parking-extra/ledger-form/index.vue"),
  "utf8",
);

describe("车库增删改后的刷新信号", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
  });

  it("版本号递增且能携带新建车库 ID", () => {
    const store = useParkingLedgerSignalStore();
    expect(store.revision).toBe(0);
    store.markDirty("ledger-new");
    expect(store.revision).toBe(1);
    expect(store.pendingLedgerId).toBe("ledger-new");
    expect(store.takePendingLedgerId()).toBe("ledger-new");
    expect(store.pendingLedgerId).toBeNull();
  });

  it("多个页面实例各自比较版本，不互相吞掉刷新", () => {
    expect(layout).toContain("let handledLedgerRevision = 0");
    expect(layout).toContain("ledgerSignal.revision !== handledLedgerRevision");
    expect(layout).toContain("const pendingLedgerId = ledgerSignal.takePendingLedgerId()");
    expect(layout).toContain("ledgerId.value = pendingLedgerId");
    expect(layout).not.toContain("consumeDirty");
  });

  it("新建成功后返回上一页，并携带新车库 ID", () => {
    expect(form).toContain("ledgerSignal.markDirty(saved.id)");
    expect(form).toContain("getCurrentPages().length > 1");
    expect(form).toContain("uni.navigateBack()");
  });
});
