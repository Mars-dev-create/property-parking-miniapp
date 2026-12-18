import { ref } from "vue";
import { defineStore } from "pinia";

/**
 * 车库增删改之后，车位页必须强制重载。
 *
 * 用递增版本而不是一次性 dirty 标记：车位 Tab 和被 redirect 打开的车位页
 * 各自持有已处理版本，任何一边消费都不会让另一边错过刷新。
 */
export const useParkingLedgerSignalStore = defineStore("parking-ledgers", () => {
  const revision = ref(0);
  const pendingLedgerId = ref<string | null>(null);

  function markDirty(ledgerId?: string) {
    revision.value += 1;
    if (ledgerId) pendingLedgerId.value = ledgerId;
  }

  function takePendingLedgerId(): string | null {
    const value = pendingLedgerId.value;
    pendingLedgerId.value = null;
    return value;
  }

  return { revision, pendingLedgerId, markDirty, takePendingLedgerId };
});
