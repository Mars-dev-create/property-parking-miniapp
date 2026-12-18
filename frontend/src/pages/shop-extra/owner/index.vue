<script setup lang="ts">
import RoomRegisterPageShell from "@/pages/building/components/RoomRegisterPageShell.vue";
import ShopSubjectsSection from "@/pages/shop-extra/components/ShopSubjectsSection.vue";
import { OWNER_RELATION_OPTIONS, shopOwnerBindings } from "@/pages/shop/model";
import { useShopSubjectPage } from "@/pages/shop-extra/useShopSubjectPage";

const {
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
} = useShopSubjectPage({
  filterItems: shopOwnerBindings,
  loadErrorFallback: "业主信息加载失败，请稍后重试",
});
</script>

<template>
  <RoomRegisterPageShell
    :title="shopNo ? `业主信息 · ${shopNo}` : '业主信息'"
    :page-state="pageState"
    state-title="正在读取业主信息"
    :state-description="errorMessage || '加载失败'"
    state-action-label="重新加载"
    :error-message="errorMessage"
    :show-save="false"
    @back="goBack"
    @state-action="load"
  >
    <ShopSubjectsSection
      v-if="ready"
      :shop-id="shopId"
      :items="items"
      :editable="canWrite"
      title="业主信息"
      entry-label="业主信息"
      empty-hint="还没有登记业主。可以先添加业主信息，或绑定已有主体。"
      hide-heading
      :relation-options="OWNER_RELATION_OPTIONS"
      :initial-operation="action"
      :auto-edit-single="false"
      @refresh="load"
      @success="showSuccess"
    />
  </RoomRegisterPageShell>
</template>
