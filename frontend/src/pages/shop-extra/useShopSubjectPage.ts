import { onLoad, onShow } from "@dcloudio/uni-app";
import { computed, ref } from "vue";

import { ApiClientError } from "@/api/response";
import { useProtectedPage } from "@/composables/useProtectedPage";
import {
  getShop,
  listShopSubjects,
  type ShopDetail,
  type ShopSubjectBindingData,
} from "@/services/shops";
import { useScopeStore } from "@/stores/scope";

export type ShopSubjectPageAction = "create" | "bind" | null;

export function useShopSubjectPage(options: {
  filterItems: (items: readonly ShopSubjectBindingData[]) => ShopSubjectBindingData[];
  loadErrorFallback: string;
}) {
  useProtectedPage();

  const scopeStore = useScopeStore();
  const shopId = ref("");
  const requestedAction = ref<ShopSubjectPageAction>(null);
  const shop = ref<ShopDetail | null>(null);
  const items = ref<ShopSubjectBindingData[]>([]);
  const loading = ref(true);
  const ready = ref(false);
  const errorMessage = ref("");

  const canWrite = computed(() => scopeStore.hasPermission("shop.write"));
  const action = computed<ShopSubjectPageAction>(() =>
    canWrite.value ? requestedAction.value : null,
  );
  const shopNo = computed(() => shop.value?.shop_no ?? "");
  const pageState = computed(() => {
    if (loading.value && !ready.value) return "loading" as const;
    if (errorMessage.value && !shop.value) return "error" as const;
    return null;
  });

  function errorText(error: unknown, fallback: string): string {
    return error instanceof ApiClientError ? error.message : fallback;
  }

  function goBack() {
    uni.navigateBack();
  }

  function showSuccess(message: string) {
    uni.showToast({ title: message, icon: "success" });
  }

  async function load() {
    if (!shopId.value) return;
    if (!ready.value) loading.value = true;
    errorMessage.value = "";
    try {
      const [nextShop, subjects] = await Promise.all([
        getShop(shopId.value),
        listShopSubjects(shopId.value),
      ]);
      shop.value = nextShop;
      items.value = options.filterItems(subjects.items);
      ready.value = true;
    } catch (error) {
      shop.value = null;
      items.value = [];
      errorMessage.value = errorText(error, options.loadErrorFallback);
    } finally {
      loading.value = false;
    }
  }

  onLoad((query) => {
    shopId.value = typeof query?.shop_id === "string" ? query.shop_id : "";
    requestedAction.value =
      query?.action === "create" || query?.action === "bind" ? query.action : null;
    if (!shopId.value) {
      loading.value = false;
      errorMessage.value = "缺少商铺编号";
    }
  });

  onShow(() => {
    void load();
  });

  return {
    shopId,
    action,
    items,
    canWrite,
    shopNo,
    pageState,
    errorMessage,
    ready,
    goBack,
    load,
    showSuccess,
  };
}
