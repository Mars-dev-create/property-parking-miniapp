import { computed, ref } from "vue";
import { defineStore } from "pinia";

import { ApiClientError } from "@/api/response";
import { listParkingLedgers, type ParkingLedgerListItem } from "@/services/parking";

export type ParkingPageStatus = "loading" | "ready" | "empty" | "error" | "no-permission";

export const useParkingStore = defineStore("parking", () => {
  const status = ref<ParkingPageStatus>("loading");
  const items = ref<ParkingLedgerListItem[]>([]);
  const nextCursor = ref<string | null>(null);
  const hasMore = ref(false);
  const loadingMore = ref(false);
  const errorMessage = ref("");
  const loadedCount = computed(() => items.value.length);

  async function load() {
    status.value = "loading";
    items.value = [];
    nextCursor.value = null;
    hasMore.value = false;
    errorMessage.value = "";
    try {
      const result = await listParkingLedgers();
      items.value = result.items;
      nextCursor.value = result.next_cursor;
      hasMore.value = result.has_more;
      status.value = result.items.length ? "ready" : "empty";
    } catch (error) {
      const denied = error instanceof ApiClientError && error.statusCode === 403;
      status.value = denied ? "no-permission" : "error";
      errorMessage.value =
        error instanceof ApiClientError ? error.message : "车库加载失败，请稍后重试";
    }
  }

  async function loadMore() {
    if (loadingMore.value || !hasMore.value || status.value !== "ready") return;
    loadingMore.value = true;
    errorMessage.value = "";
    try {
      const result = await listParkingLedgers(nextCursor.value || undefined);
      const merged = [...items.value, ...result.items].slice(0, 200);
      items.value = merged;
      nextCursor.value = result.next_cursor;
      hasMore.value = result.has_more && merged.length < 200;
    } catch (error) {
      errorMessage.value =
        error instanceof ApiClientError ? error.message : "更多车库加载失败";
    } finally {
      loadingMore.value = false;
    }
  }

  function setPreview(previewItems: ParkingLedgerListItem[]) {
    status.value = previewItems.length ? "ready" : "empty";
    items.value = previewItems.map((item) => ({ ...item }));
    nextCursor.value = null;
    hasMore.value = false;
    loadingMore.value = false;
    errorMessage.value = "";
  }

  function upsert(item: ParkingLedgerListItem) {
    const index = items.value.findIndex((existing) => existing.ledger_id === item.ledger_id);
    if (index === -1) items.value.unshift(item);
    else items.value[index] = item;
    status.value = "ready";
  }

  function remove(ledgerId: string) {
    items.value = items.value.filter((item) => item.ledger_id !== ledgerId);
    status.value = items.value.length ? "ready" : "empty";
  }

  function reset() {
    status.value = "loading";
    items.value = [];
    nextCursor.value = null;
    hasMore.value = false;
    loadingMore.value = false;
    errorMessage.value = "";
  }

  return {
    status,
    items,
    loadedCount,
    hasMore,
    loadingMore,
    errorMessage,
    load,
    loadMore,
    setPreview,
    upsert,
    remove,
    reset,
  };
});
