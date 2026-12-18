import { ref } from "vue";
import { defineStore } from "pinia";

import { ApiClientError } from "@/api/response";
import {
  listShops,
  type ShopFilters,
  type ShopListItem,
  type ShopListSummary,
} from "@/services/shops";

const EMPTY_SUMMARY: ShopListSummary = {
  total: 0,
  vacant: 0,
  leased: 0,
  self_operated: 0,
  renovating: 0,
  unverified: 0,
  arrears: 0,
};

function summarize(items: readonly ShopListItem[]): ShopListSummary {
  return items.reduce(
    (summary, item) => {
      summary.total += 1;
      if (item.operation_status === "vacant") summary.vacant += 1;
      else if (item.operation_status === "leased") summary.leased += 1;
      else if (item.operation_status === "self_operated") summary.self_operated += 1;
      else if (item.operation_status === "renovating") summary.renovating += 1;
      else if (item.operation_status === "unverified") summary.unverified += 1;
      if (item.has_arrears) summary.arrears += 1;
      return summary;
    },
    { ...EMPTY_SUMMARY },
  );
}

export type ShopPageStatus = "loading" | "ready" | "empty" | "error" | "no-permission";

export const useShopsStore = defineStore("shops", () => {
  const status = ref<ShopPageStatus>("loading");
  const items = ref<ShopListItem[]>([]);
  const summary = ref<ShopListSummary>({ ...EMPTY_SUMMARY });
  const nextCursor = ref<string | null>(null);
  const hasMore = ref(false);
  const pageSize = 20;
  const loadingMore = ref(false);
  const errorMessage = ref("");
  const activeFilters = ref<ShopFilters>({});

  async function load(filters: ShopFilters = activeFilters.value) {
    status.value = "loading";
    items.value = [];
    summary.value = { ...EMPTY_SUMMARY };
    nextCursor.value = null;
    hasMore.value = false;
    errorMessage.value = "";
    activeFilters.value = { ...filters };
    try {
      const result = await listShops({
        ...activeFilters.value,
        page_size: pageSize,
      });
      items.value = result.items;
      summary.value = result.summary ?? summarize(result.items);
      nextCursor.value = result.next_cursor;
      hasMore.value = result.has_more;
      status.value = result.items.length ? "ready" : "empty";
    } catch (error) {
      const denied = error instanceof ApiClientError && error.statusCode === 403;
      status.value = denied ? "no-permission" : "error";
      errorMessage.value =
        error instanceof ApiClientError ? error.message : "商铺资料加载失败，请稍后重试";
    }
  }

  async function loadMore() {
    if (loadingMore.value || !hasMore.value || status.value !== "ready") return;
    loadingMore.value = true;
    errorMessage.value = "";
    try {
      const result = await listShops({
        ...activeFilters.value,
        ...(nextCursor.value ? { cursor: nextCursor.value } : {}),
        page_size: pageSize,
      });
      const merged = [...items.value, ...result.items].slice(0, 200);
      items.value = merged;
      summary.value = result.summary ?? summary.value;
      nextCursor.value = result.next_cursor;
      hasMore.value = result.has_more && merged.length < 200;
    } catch (error) {
      errorMessage.value =
        error instanceof ApiClientError ? error.message : "更多商铺加载失败";
    } finally {
      loadingMore.value = false;
    }
  }

  function setPreview(previewItems: ShopListItem[]) {
    status.value = previewItems.length ? "ready" : "empty";
    items.value = previewItems.map((item) => ({ ...item }));
    summary.value = summarize(previewItems);
    nextCursor.value = null;
    hasMore.value = false;
    loadingMore.value = false;
    errorMessage.value = "";
  }

  function reset() {
    status.value = "loading";
    items.value = [];
    summary.value = { ...EMPTY_SUMMARY };
    nextCursor.value = null;
    hasMore.value = false;
    loadingMore.value = false;
    errorMessage.value = "";
    activeFilters.value = {};
  }

  return {
    status,
    items,
    summary,
    loadingMore,
    errorMessage,
    hasMore,
    load,
    loadMore,
    setPreview,
    reset,
  };
});
